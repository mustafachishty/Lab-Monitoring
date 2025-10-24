import mysql.connector
import psutil
import getmac
import threading
import time
import datetime
import sys
import os
import atexit

# --- Global Configuration ---

# !! CONFIGURE YOUR MYSQL CONNECTION HERE !!
# (Default XAMPP user is 'root' with no password)
DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': '',  # Enter your XAMPP MySQL password if you have one
    'database': 'lab_monitor'
}

# Global variables to track the current session
current_session_id = None
current_system_id = None
session_start_time = None
# Start CPU score at 30, as requested
cumulative_cpu_score = 30
# Lock for thread-safe database/score updates
update_lock = threading.Lock()

# --- Database Functions ---

def db_connect():
    """Establishes a connection to the MySQL database."""
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        return conn
    except mysql.connector.Error as err:
        print(f"Error connecting to MySQL: {err}")
        # This is a critical error, so we exit if we can't connect.
        sys.exit(f"Could not connect to database. Is XAMPP MySQL running?")

def get_or_register_system():
    """
    Gets the system's MAC address and registers it in the database
    if it's not already there. Returns the system's primary key (id).
    """
    mac = getmac.get_mac_address()
    if not mac:
        print("Error: Could not find MAC address.")
        sys.exit("MAC address not found.")

    print(f"System MAC Address: {mac}")
    
    conn = db_connect()
    cursor = conn.cursor()
    
    try:
        # Check if MAC already exists
        cursor.execute("SELECT id FROM systems WHERE mac_address = %s", (mac,))
        result = cursor.fetchone()
        
        if result:
            system_id = result[0]
            print(f"System found in database. ID: {system_id}")
        else:
            # Register new system
            cursor.execute("INSERT INTO systems (mac_address) VALUES (%s)", (mac,))
            conn.commit()
            system_id = cursor.lastrowid
            print(f"New system registered. ID: {system_id}")
            
        return system_id
        
    except mysql.connector.Error as err:
        print(f"Database error in get_or_register_system: {err}")
        return None
    finally:
        cursor.close()
        conn.close()

def start_session_log(system_id):
    """
    Logs the start of a new session in the 'sessions' table.
    Returns the new session_id and the start time.
    """
    global cumulative_cpu_score
    start_time = datetime.datetime.now()
    
    conn = db_connect()
    cursor = conn.cursor()
    
    try:
        sql = "INSERT INTO sessions (system_id, start_time, cpu_usage_score) VALUES (%s, %s, %s)"
        # We insert the baseline score of 30
        values = (system_id, start_time, cumulative_cpu_score)
        
        cursor.execute(sql, values)
        conn.commit()
        
        session_id = cursor.lastrowid
        print(f"Session started. Session ID: {session_id} at {start_time}")
        return session_id, start_time
        
    except mysql.connector.Error as err:
        print(f"Database error in start_session_log: {err}")
        return None, None
    finally:
        cursor.close()
        conn.close()

def end_session_log():
    """
    Updates the session log on shutdown with end time, duration,
    and the final CPU usage score.
    """
    global current_session_id, session_start_time, cumulative_cpu_score
    
    if not current_session_id or not session_start_time:
        print("No session to end.")
        return

    # Acquire lock to prevent race conditions during shutdown
    with update_lock:
        end_time = datetime.datetime.now()
        duration = end_time - session_start_time
        duration_hours = duration.total_seconds() / 3600.0
        
        print("\n---")
        print("Shutdown detected. Finalizing session...")
        print(f"  Session ID: {current_session_id}")
        print(f"  End Time: {end_time}")
        print(f"  Total Duration (Hours): {duration_hours:.2f}")
        print(f"  Final CPU Score: {cumulative_cpu_score}")
        print("---")

        conn = db_connect()
        cursor = conn.cursor()
        
        try:
            sql = """
            UPDATE sessions 
            SET end_time = %s, total_duration_hours = %s, cpu_usage_score = %s
            WHERE session_id = %s
            """
            values = (end_time, duration_hours, cumulative_cpu_score, current_session_id)
            
            cursor.execute(sql, values)
            conn.commit()
            print("Session log finalized successfully.")
            
        except mysql.connector.Error as err:
            print(f"Database error in end_session_log: {err}")
            # If DB update fails, log to a local file as a backup
            log_backup_on_failure(end_time, duration_hours)
        finally:
            cursor.close()
            conn.close()

def log_backup_on_failure(end_time, duration_hours):
    """Fallback to log to a file if the database update fails on shutdown."""
    try:
        # Create folder in C:\ProgramData as you suggested
        log_dir = r"C:\ProgramData\SystemMonitoring"
        if not os.path.exists(log_dir):
            os.makedirs(log_dir)
            
        log_file = os.path.join(log_dir, "monitor_backup_log.txt")
        
        with open(log_file, "a") as f:
            f.write("--- DATABASE UPDATE FAILED ON SHUTDOWN ---\n")
            f.write(f"Session ID (from script): {current_session_id}\n")
            f.write(f"System ID (from script): {current_system_id}\n")
            f.write(f"Start Time: {session_start_time}\n")
            f.write(f"End Time: {end_time}\n")
            f.write(f"Duration (Hours): {duration_hours:.2f}\n")
            f.write(f"Final CPU Score: {cumulative_cpu_score}\n")
            f.write("-------------------------------------------\n\n")
        print(f"CRITICAL: DB update failed. Saved backup log to {log_file}")
    except Exception as e:
        print(f"CRITICAL: Could not even write to backup log: {e}")

# --- Monitoring Thread ---

def cpu_monitor_worker():
    """
    A worker thread that runs in the background, sampling CPU usage
    and adding it to the cumulative score.
    """
    global cumulative_cpu_score
    print("CPU monitoring thread started...")
    
    while True:
        try:
            # Get CPU usage. The interval is the sample time.
            # We sample every 10 seconds.
            cpu_percent = psutil.cpu_percent(interval=10)
            
            # Add the raw percentage to the score
            # High usage = faster score increase (like fuel)
            with update_lock:
                cumulative_cpu_score += int(cpu_percent)
                # print(f"CPU: {cpu_percent}% | New Score: {cumulative_cpu_score}") # Uncomment for debugging
                
        except psutil.NoSuchProcess:
            # Process was terminated, exit thread
            break
        except Exception as e:
            print(f"Error in CPU monitor thread: {e}")
            # Don't crash the thread, just wait and try again
            time.sleep(10)

# --- Main Execution ---

def main():
    global current_system_id, current_session_id, session_start_time
    
    print("Starting Lab PC Monitor...")
    
    # Register this function to run on script exit/shutdown
    atexit.register(end_session_log)
    
    # 1. Get PC ID (from MAC)
    current_system_id = get_or_register_system()
    if not current_system_id:
        sys.exit("Failed to get system ID. Exiting.")

    # 2. Start a new session log
    current_session_id, session_start_time = start_session_log(current_system_id)
    if not current_session_id:
        sys.exit("Failed to start session. Exiting.")

    # 3. Start the CPU monitoring thread
    monitor_thread = threading.Thread(target=cpu_monitor_worker, daemon=True)
    monitor_thread.start()

    # 4. Keep the main script alive
    print("Monitoring active. Press Ctrl+C or shut down to stop.")
    try:
        while True:
            # The main thread just needs to sleep and wait for shutdown.
            # The work is done by the CPU thread and the atexit handler.
            time.sleep(3600)  # Sleep for 1 hour
    except KeyboardInterrupt:
        # This catches Ctrl+C
        print("Manual exit detected (Ctrl+C).")
        # The atexit handler will automatically call end_session_log()


if __name__ == "__main__":
    # This logic handles the Windows Shutdown/Logoff event.
    # It's a bit more robust for services.
    try:
        import win32api
        import win32con

        def shutdown_handler(ctrl_type):
            if ctrl_type in (win32con.CTRL_SHUTDOWN_EVENT, win32con.CTRL_LOGOFF_EVENT):
                print(f"Windows Event received: {ctrl_type}. Triggering shutdown log...")
                # The atexit handler is more reliable, but we call this just in case.
                # atexit should handle this automatically.
                # We add a small delay to ensure the log function has time.
                time.sleep(1)
                return True # We handled it
            return False # Pass other signals along

        win32api.SetConsoleCtrlHandler(shutdown_handler, True)
    
    except ImportError:
        print("pywin32 not found. Will rely on standard 'atexit' for shutdown.")
        print("This is less reliable for system shutdowns.")
    
    main()