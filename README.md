# Lab-Monitoring

Lab PC Monitoring Script
This project is a client-server monitoring solution designed for a computer lab environment. A Python script (monitor.py) acts as the client, running on each lab PC. It records its usage, tracks "on" and "off" times, and monitors a cumulative CPU score. All data is sent to a central MySQL database (server) hosted via XAMPP.

The script is designed to be compiled into a standalone .exe file using PyInstaller and deployed to run automatically on system startup via Windows Task Scheduler.

Features
PC Identification: Uniquely identifies each lab PC by its MAC address.

Session Logging: Creates a new session in the database every time the PC starts.

Uptime Tracking: Records the exact start time and end time (on shutdown) for each session.

CPU Usage Scoring: Runs a background thread that tracks a cumulative "CPU score" (starting at 30 and increasing with usage), similar to a fuel gauge.

Centralized Database: All data from all lab PCs is stored in a single MySQL database, making reporting easy.

Resilient Shutdown Handling: Uses atexit and pywin32 to reliably capture system shutdown or logoff events, ensuring the final session data (end time, duration, CPU score) is saved.

Backup Logging: If the database is unreachable on shutdown, the script saves a backup log to C:\ProgramData\SystemMonitoring\monitor_backup_log.txt.

Requirements
Server
XAMPP: With Apache and MySQL services running.

phpMyAdmin (or any MySQL client) to set up the database.

Client (Development Machine for Building)
Python 3.x

Python Libraries:

mysql-connector-python: To connect to the MySQL database.

psutil: To get CPU usage.

getmac: To get the PC's MAC address.

pywin32: For robust Windows shutdown detection.

pyinstaller: To package the script into an .exe.

Installation & Deployment
Follow these steps to set up the entire system.

Step 1: Set Up the Database (Server)
Start your XAMPP control panel and run the Apache and MySQL services.

Open your browser and navigate to http://localhost/phpmyadmin.

Click the SQL tab.

Copy and paste the entire SQL code below and click Go to create the lab_monitor database and its tables.

SQL

-- Create the database
CREATE DATABASE IF NOT EXISTS lab_monitor;

-- Use the new database
USE lab_monitor;

-- Table 1: Stores the static information about each PC
CREATE TABLE IF NOT EXISTS systems (
    id INT AUTO_INCREMENT PRIMARY KEY,
    mac_address VARCHAR(20) NOT NULL UNIQUE
) ENGINE=InnoDB;

-- Table 2: Stores each monitoring session
CREATE TABLE IF NOT EXISTS sessions (
    session_id INT AUTO_INCREMENT PRIMARY KEY,
    system_id INT NOT NULL,
    start_time DATETIME NOT NULL,
    end_time DATETIME NULL,
    total_duration_hours DECIMAL(10, 2) NULL,
    cpu_usage_score BIGINT DEFAULT 30,
    FOREIGN KEY (system_id) REFERENCES systems(id)
) ENGINE=InnoDB;
Step 2: Configure the Python Client (monitor.py)
Open the monitor.py script and edit the DB_CONFIG dictionary at the top of the file with your MySQL server details.

Important: If your XAMPP server is on a different PC from the clients, you must change host: 'localhost' to the server's network IP address (e.g., host: '192.168.1.10').

Python

# --- Global Configuration ---

# !! CONFIGURE YOUR MYSQL CONNECTION HERE !!
# (Default XAMPP user is 'root' with no password)
DB_CONFIG = {
    'host': 'localhost',      # IP address of your XAMPP server
    'user': 'root',           # Your MySQL username
    'password': '',            # Your MySQL password
    'database': 'lab_monitor'
}
Step 3: Install Python Dependencies
On your development machine (where you will build the .exe), open a command prompt (cmd) and install the required libraries:

Bash

pip install mysql-connector-python psutil getmac pywin32 pyinstaller
Step 4: Build the Executable (.exe)
Open your command prompt (cmd).

Navigate to the directory where your monitor.py file is saved.

Run the following PyInstaller command:

Bash

pyinstaller --onefile --noconsole monitor.py
--onefile: Bundles everything into a single .exe file.

--noconsole: (Recommended for final version) Hides the black command window when the script runs. (You can omit this flag for testing).

PyInstaller will create a dist folder. Inside, you will find your monitor.exe file. This is the program you will deploy.

Step 5: Deploy to Lab PCs
On each lab PC, you need to set up the .exe to run on startup.

Copy the monitor.exe file to a stable location on the lab PC (e.g., create a folder C:\ProgramData\SystemMonitoring\ and place it inside).

Open the Start Menu and type "Task Scheduler", then press Enter.

In the Actions pane on the right, click "Create Basic Task...".

Name: Give it a name (e.g., "System Monitor").

Trigger: Select "When the computer starts".

Action: Select "Start a program".

Program/script: Click "Browse..." and select your monitor.exe file from its location (e.g., C:\ProgramData\SystemMonitoring\monitor.exe).

Click "Next" and then "Finish".

Final (CRITICAL) Step for Admin Rights:

In the main Task Scheduler window, find the task you just created in the list (click "Task Scheduler Library" if you don't see it).

Right-click the task and select "Properties".

On the "General" tab, check the box that says "Run with highest privileges". This gives it the administrator access it needs to run silently and monitor the system.

Click OK.

The setup is now complete. The script will automatically run every time the PC is turned on.

How It Works: Code Logic
Startup: When the .exe is launched by Task Scheduler, the main() function executes.

Identification: get_or_register_system() gets the PC's MAC address. It queries the systems table. If the MAC is not found, it inserts it as a new system. It returns the PC's system_id.

Session Start: start_session_log() is called. It inserts a new row into the sessions table with the system_id and the current start_time. The cpu_usage_score is set to its initial value of 30.

CPU Monitoring: A background thread is started that runs the cpu_monitor_worker() function. This function runs in an infinite loop, sampling the CPU usage every 10 seconds (psutil.cpu_percent(interval=10)) and adding the result to the cumulative_cpu_score variable.

Shutdown: The main script registers end_session_log() using atexit. When the user shuts down or logs off, this function is triggered. It calculates the total duration and updates the session row in the database with the end_time, total_duration_hours, and the final cumulative_cpu_score.

License
This project is open-source and can be modified as needed.
