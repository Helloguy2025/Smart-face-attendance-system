# Face Attendance System

A modern, minimal, dark-themed Face Attendance System built with Python, OpenCV, and CustomTkinter.

## Features

- **Modern GUI**: Built with `customtkinter` for a sleek, dark-themed user interface.
- **Single Sign-On**: Enter your Admin PIN once at startup and access all tools without repeated prompts.
- **Student Enrollment**: Easily register new students by capturing their face and details.
- **Live Attendance Scanner**: Uses your webcam and `face_recognition` to mark students present in real-time.
- **CSV Export**: Export attendance history into organized CSV sheets for easy tracking.
- **Secure**: Uses hashed PINs with salts and brute-force protection to secure the system.

## Setup & Installation

1. **Clone the repository:**
   ```bash
   git clone https://github.com/yourusername/face-attendance.git
   cd face-attendance
   ```

2. **Create a virtual environment (Recommended):**
   ```bash
   python -m venv .venv
   # Windows
   .venv\Scripts\activate
   # Linux/Mac
   source .venv/bin/activate
   ```

3. **Install Dependencies:**
   ```bash
   pip install -r requirements.txt
   ```
   *Note: `face_recognition` requires `dlib`, which may require CMake and a C++ compiler installed on your system.*

## Usage

Start the main application:
```bash
python main.py
```
- **First Run**: You will be prompted to set up a 4-digit Admin PIN.
- **Subsequent Runs**: Enter your PIN to log in to the Main Menu.

From the Main Menu, you can:
1. **Enroll Student**: Add a student's photo and details to the database.
2. **Start Scanner**: Opens the webcam to recognize faces and mark attendance.
3. **Export CSV**: Generates a monthly attendance report in the `exports/` folder.

## Project Structure
- `main.py`: The entry point and main menu GUI.
- `enroll_student_gui.py`: The GUI for registering new students.
- `attendance_scanner.py`: The OpenCV webcam scanner logic.
- `export_attendance_csv.py`: Script to generate CSV reports.
- `security.py`: Handles PIN hashing, verification, and rate limiting.
- `db.py`: SQLite database initialization and helpers.

## Security Warning
Do not commit `.security.json` or `attendance.db` to version control. They are ignored in the provided `.gitignore`.

## License
MIT License
