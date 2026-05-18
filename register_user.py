import argparse
import sqlite3
from pathlib import Path
from typing import List

import cv2
import face_recognition
import numpy as np

from db import encoding_to_blob, get_connection, init_db


def capture_user_encodings(
    name: str,
    target_samples: int = 10,
    frame_resize: float = 0.5,
) -> List[np.ndarray]:
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        raise RuntimeError("Could not open webcam.")

    encodings: List[np.ndarray] = []
    print(f"Registering '{name}'. Press 'q' to stop early.")

    while len(encodings) < target_samples:
        ok, frame = cap.read()
        if not ok:
            continue

        small = cv2.resize(frame, (0, 0), fx=frame_resize, fy=frame_resize)
        rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)

        locations = face_recognition.face_locations(rgb, model="hog")
        face_encs = face_recognition.face_encodings(rgb, locations)

        if len(face_encs) == 1:
            encodings.append(face_encs[0])
            cv2.putText(
                frame,
                f"Captured {len(encodings)}/{target_samples}",
                (15, 35),
                cv2.FONT_HERSHEY_SIMPLEX,
                1,
                (0, 255, 0),
                2,
            )
        elif len(face_encs) > 1:
            cv2.putText(
                frame,
                "Multiple faces detected. Keep one face in frame.",
                (15, 35),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 0, 255),
                2,
            )

        cv2.imshow("User Registration", frame)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()
    return encodings


def save_user(name: str, encodings: List[np.ndarray]) -> None:
    if not encodings:
        raise ValueError("No encodings captured; user not saved.")

    mean_encoding = np.mean(np.stack(encodings), axis=0)

    conn = get_connection()
    init_db(conn)
    try:
        conn.execute(
            "INSERT INTO users (name, encoding) VALUES (?, ?)",
            (name, encoding_to_blob(mean_encoding)),
        )
        conn.commit()
        print(f"User '{name}' saved successfully.")
    except sqlite3.IntegrityError:
        print(f"User '{name}' already exists. Use a different name.")
    finally:
        conn.close()


def encoding_from_image(image_path: Path) -> np.ndarray:
    image = face_recognition.load_image_file(str(image_path))
    locations = face_recognition.face_locations(image, model="hog")
    face_encs = face_recognition.face_encodings(image, locations)

    if len(face_encs) == 0:
        raise ValueError("No face found in image.")
    if len(face_encs) > 1:
        raise ValueError("Multiple faces found in image. Provide a single-student image.")
    return face_encs[0]


def save_user_with_student_id(name: str, student_id: str, encoding: np.ndarray) -> None:
    conn = get_connection()
    init_db(conn)
    try:
        conn.execute(
            "INSERT INTO users (name, student_id, encoding) VALUES (?, ?, ?)",
            (name, student_id, encoding_to_blob(encoding)),
        )
        conn.commit()
        print(f"Student saved: {name} ({student_id})")
    except sqlite3.IntegrityError:
        print("Name or student ID already exists. Use a unique value.")
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Register a new user by face.")
    parser.add_argument("--name", required=True, help="Student name")
    parser.add_argument("--student-id", help="Student ID (roll number)")
    parser.add_argument("--image", help="Path to student image file")
    parser.add_argument(
        "--samples", type=int, default=10, help="Number of face samples to capture"
    )
    args = parser.parse_args()

    if args.image:
        if not args.student_id:
            raise ValueError("--student-id is required when using --image")
        encoding = encoding_from_image(Path(args.image))
        save_user_with_student_id(args.name, args.student_id, encoding)
        return

    encodings = capture_user_encodings(args.name, target_samples=args.samples)
    if args.student_id:
        mean_encoding = np.mean(np.stack(encodings), axis=0)
        save_user_with_student_id(args.name, args.student_id, mean_encoding)
    else:
        save_user(args.name, encodings)


if __name__ == "__main__":
    main()
