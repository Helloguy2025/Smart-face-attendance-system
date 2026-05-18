import subprocess
import sys
from pathlib import Path
from tkinter import messagebox

# pyrefly: ignore [missing-import]
import customtkinter as ctk

from paths import ensure_exports_dir
from security import check_is_locked, is_pin_setup, setup_new_pin, verify_pin

PROJECT_DIR = Path(__file__).resolve().parent

# Set customtkinter appearance and theme
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")


class CTkPasswordDialog(ctk.CTkToplevel):
    def __init__(self, master=None, title="Enter PIN", text="Admin PIN:", **kwargs):
        super().__init__(master, **kwargs)
        self.title(title)
        self.geometry("300x160")
        self.resizable(False, False)
        
        # Make it modal
        self.transient(self.master)
        self.grab_set()
        
        self.pin = None
        
        ctk.CTkLabel(self, text=text, font=ctk.CTkFont(size=14)).pack(pady=(20, 10))
        self.entry = ctk.CTkEntry(self, show="*", width=200)
        self.entry.pack(pady=(0, 20))
        self.entry.bind("<Return>", lambda e: self._on_submit())
        self.entry.focus()
        
        ctk.CTkButton(self, text="Submit", command=self._on_submit).pack()
        
    def _on_submit(self):
        self.pin = self.entry.get()
        self.destroy()
        
    def get_input(self):
        self.wait_window()
        return self.pin


class LoginScreen(ctk.CTkFrame):
    def __init__(self, master, on_success):
        super().__init__(master)
        self.master = master
        self.on_success = on_success
        self._build_ui()

    def _build_ui(self):
        self.pack(fill=ctk.BOTH, expand=True, padx=40, pady=40)
        
        ctk.CTkLabel(
            self, text="Face Attendance System", font=ctk.CTkFont(size=24, weight="bold")
        ).pack(pady=(20, 10))
        
        ctk.CTkLabel(
            self, text="Admin Authentication Required", text_color="gray", font=ctk.CTkFont(size=14)
        ).pack(pady=(0, 30))
        
        self.login_btn = ctk.CTkButton(
            self, text="Login / Setup PIN", command=self.perform_login, height=40, font=ctk.CTkFont(size=15)
        )
        self.login_btn.pack(pady=20)
            
    def perform_login(self):
        if check_is_locked():
            messagebox.showerror("Error", "System is locked due to too many failed attempts.")
            return

        if not is_pin_setup():
            d1 = CTkPasswordDialog(master=self.winfo_toplevel(), title="Set Admin PIN", text="Create 4-digit admin PIN:")
            pin1 = d1.get_input()
            if not pin1: return
            
            d2 = CTkPasswordDialog(master=self.winfo_toplevel(), title="Confirm PIN", text="Re-enter PIN:")
            pin2 = d2.get_input()
            if pin1 != pin2 or len(pin1) != 4 or not pin1.isdigit():
                messagebox.showerror("Error", "PINs must match and be exactly 4 digits.")
                return
            if setup_new_pin(pin1):
                self.on_success()
        else:
            d = CTkPasswordDialog(master=self.winfo_toplevel(), title="Admin PIN", text="Enter admin PIN:")
            pin = d.get_input()
            if not pin: return
            
            if verify_pin(pin):
                self.on_success()
            else:
                messagebox.showerror("Access Denied", "Authentication failed.")


class MainMenuScreen(ctk.CTkFrame):
    def __init__(self, master):
        super().__init__(master)
        self.master = master
        self._build_ui()

    def _build_ui(self):
        self.pack(fill=ctk.BOTH, expand=True, padx=20, pady=20)

        ctk.CTkLabel(
            self, text="Main Menu", font=ctk.CTkFont(size=24, weight="bold")
        ).pack(anchor="w", pady=(0, 6), padx=10)
        
        ctk.CTkLabel(
            self, text="Choose an action to perform:", text_color="gray"
        ).pack(anchor="w", pady=(0, 20), padx=10)

        buttons = [
            ("1) Enroll Student (Image + Details)", self.launch_enrollment),
            ("2) Start Attendance Scanner", self.launch_scanner),
            ("3) Export Attendance History CSV", self.export_csv),
            ("Exit", self.master.destroy)
        ]

        for text, command in buttons:
            btn = ctk.CTkButton(
                self, text=text, command=command, width=300, height=40, anchor="w",
                fg_color="#333333" if text == "Exit" else None,
                hover_color="#444444" if text == "Exit" else None
            )
            btn.pack(pady=8, padx=10, fill=ctk.X)

    def _run_script(self, script_name: str, skip_auth: bool = True) -> None:
        script_path = PROJECT_DIR / script_name
        if not script_path.exists():
            messagebox.showerror("Missing File", f"Could not find: {script_name}")
            return
        
        cmd = [sys.executable, str(script_path)]
        if skip_auth:
            cmd.append("--skip-auth")
            
        try:
            subprocess.Popen(cmd, cwd=str(PROJECT_DIR))
        except Exception as exc:
            messagebox.showerror("Launch Error", str(exc))

    def launch_enrollment(self) -> None:
        self._run_script("enroll_student_gui.py")

    def launch_scanner(self) -> None:
        self._run_script("attendance_scanner.py")

    def export_csv(self) -> None:
        script_path = PROJECT_DIR / "export_attendance_csv.py"
        if not script_path.exists():
            messagebox.showerror("Missing File", "Could not find export_attendance_csv.py")
            return
        try:
            result = subprocess.run(
                [sys.executable, str(script_path), "--skip-auth"],
                cwd=str(PROJECT_DIR),
                capture_output=True,
                text=True,
                check=False,
            )
            if result.returncode == 0:
                export_path = ensure_exports_dir() / "attendance_export.csv"
                messagebox.showinfo("Export Complete", f"Created:\n{export_path}")
            else:
                messagebox.showerror(
                    "Export Error",
                    result.stderr.strip() or result.stdout.strip() or "Unknown error",
                )
        except Exception as exc:
            messagebox.showerror("Export Error", str(exc))


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Face Attendance System")
        self.geometry("500x400")
        self.resizable(False, False)
        
        self.current_screen = None
        self.show_login_screen()

    def show_login_screen(self):
        if self.current_screen:
            self.current_screen.destroy()
        self.current_screen = LoginScreen(self, on_success=self.show_main_menu)

    def show_main_menu(self):
        if self.current_screen:
            self.current_screen.destroy()
        self.geometry("500x450")
        self.current_screen = MainMenuScreen(self)


def main() -> None:
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
