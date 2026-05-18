import argparse
import sqlite3
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk
import face_recognition

from db import encoding_to_blob, get_connection, init_db
from security import audit_log, verify_or_setup_pin_gui

# Set customtkinter appearance and theme
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")


class EnrollmentApp:
    def __init__(self, root: ctk.CTk) -> None:
        self.root = root
        self.root.title("Student Enrollment")
        self.root.geometry("600x550")
        self.image_path: Path | None = None

        self.fields: dict[str, ctk.StringVar] = {
            "name": ctk.StringVar(),
            "student_id": ctk.StringVar(),
            "department": ctk.StringVar(),
            "year": ctk.StringVar(),
            "section_name": ctk.StringVar(),
            "phone": ctk.StringVar(),
            "email": ctk.StringVar(),
        }
        self._build_ui()

    def _build_ui(self) -> None:
        frame = ctk.CTkFrame(self.root)
        frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)

        ctk.CTkLabel(
            frame, text="Register Student", font=ctk.CTkFont(size=20, weight="bold")
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(10, 20), padx=10)

        labels = [
            ("Name*", "name"),
            ("Student ID*", "student_id"),
            ("Department", "department"),
            ("Year", "year"),
            ("Section", "section_name"),
            ("Phone", "phone"),
            ("Email", "email"),
        ]
        
        for idx, (title, key) in enumerate(labels, start=1):
            ctk.CTkLabel(frame, text=title).grid(row=idx, column=0, sticky="w", pady=5, padx=10)
            entry = ctk.CTkEntry(frame, textvariable=self.fields[key], width=300)
            entry.grid(row=idx, column=1, sticky="ew", pady=5, padx=10)

        self.image_btn = ctk.CTkButton(frame, text="Choose Face Image", command=self.choose_image)
        self.image_btn.grid(row=8, column=0, pady=20, padx=10, sticky="w")
        
        self.image_label = ctk.CTkLabel(frame, text="No image selected", text_color="gray")
        self.image_label.grid(row=8, column=1, sticky="w", padx=10)

        btn_frame = ctk.CTkFrame(frame, fg_color="transparent")
        btn_frame.grid(row=9, column=0, columnspan=2, sticky="w", padx=10, pady=10)
        
        ctk.CTkButton(btn_frame, text="Save Student", command=self.save_student).pack(side=tk.LEFT, padx=(0, 10))
        ctk.CTkButton(btn_frame, text="Clear Form", fg_color="transparent", border_width=1, command=self.clear_form).pack(side=tk.LEFT)

        note = (
            "Image rules: use one clear front-face photo.\n"
            "If image has zero or multiple faces, registration is rejected."
        )
        ctk.CTkLabel(frame, text=note, text_color="gray", justify=tk.LEFT).grid(
            row=10, column=0, columnspan=2, sticky="w", pady=(10, 0), padx=10
        )

        frame.columnconfigure(1, weight=1)

    def choose_image(self) -> None:
        selected = filedialog.askopenfilename(
            title="Select Student Image",
            filetypes=[
                ("Image files", "*.jpg *.jpeg *.png *.bmp *.webp"),
                ("All files", "*.*"),
            ],
        )
        if not selected:
            return
        self.image_path = Path(selected)
        self.image_label.configure(text=self.image_path.name)

    def _extract_encoding(self, image_path: Path):
        image = face_recognition.load_image_file(str(image_path))
        locations = face_recognition.face_locations(image, model="hog")
        encodings = face_recognition.face_encodings(image, locations)
        if len(encodings) == 0:
            raise ValueError("No face detected in selected image.")
        if len(encodings) > 1:
            raise ValueError("Multiple faces detected. Use single-student image.")
        return encodings[0]

    def save_student(self) -> None:
        name = self.fields["name"].get().strip()
        student_id = self.fields["student_id"].get().strip()
        if not name or not student_id:
            messagebox.showerror("Missing Data", "Name and Student ID are required.")
            return
        if not self.image_path:
            messagebox.showerror("Missing Image", "Please choose a student image.")
            return

        try:
            encoding = self._extract_encoding(self.image_path)
            conn = get_connection()
            init_db(conn)
            conn.execute(
                """
                INSERT INTO users (
                    name, student_id, department, year, section_name, phone, email, encoding
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    name,
                    student_id,
                    self.fields["department"].get().strip(),
                    self.fields["year"].get().strip(),
                    self.fields["section_name"].get().strip(),
                    self.fields["phone"].get().strip(),
                    self.fields["email"].get().strip(),
                    encoding_to_blob(encoding),
                ),
            )
            conn.commit()
            conn.close()
        except sqlite3.IntegrityError:
            audit_log("enroll_student", "failed", f"Duplicate student_id={student_id}")
            messagebox.showerror(
                "Duplicate Entry",
                "Student ID already exists. Use a unique student ID.",
            )
            return
        except Exception as exc:
            audit_log("enroll_student", "failed", str(exc))
            messagebox.showerror("Registration Error", str(exc))
            return

        audit_log("enroll_student", "success", f"{name} ({student_id})")
        messagebox.showinfo(
            "Success", f"Student registered:\n{name} ({student_id})"
        )
        self.clear_form()

    def clear_form(self) -> None:
        for var in self.fields.values():
            var.set("")
        self.image_path = None
        self.image_label.configure(text="No image selected")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-auth", action="store_true", help="Skip PIN authentication")
    args = parser.parse_args()

    root = ctk.CTk()
    if not args.skip_auth and not verify_or_setup_pin_gui(root, "open enrollment form"):
        messagebox.showerror("Access Denied", "Admin PIN verification failed.")
        root.destroy()
        return
    
    app = EnrollmentApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
