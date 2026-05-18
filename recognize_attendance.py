import argparse
import csv
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Tuple

import cv2
import face_recognition
import numpy as np

from db import blob_to_encoding, get_connection, init_db


def load_known_faces() -> Tuple[List[int], List[str], List[str], np.ndarray]:
    conn = get_connection()
    init_db(conn)
    rows = conn.execute(
        "SELECT id, name, COALESCE(student_id, ''), encoding FROM users"
    ).fetchall()
    conn.close()

    if not rows:
        return [], [], [], np.empty((0, 128), dtype=np.float32)

    user_ids = [row[0] for row in rows]
    names = [row[1] for row in rows]
    student_ids = [row[2] for row in rows]
    encodings = np.array([blob_to_encoding(row[3]) for row in rows], dtype=np.float32)
    return user_ids, names, student_ids, encodings


def mark_attendance(user_id: int) -> None:
    conn = get_connection()
    now = datetime.now().isoformat(timespec="seconds")
    conn.execute("INSERT INTO attendance (user_id, timestamp) VALUES (?, ?)", (user_id, now))
    conn.commit()
    conn.close()


def ensure_daily_csv(csv_path: Path, students: List[Tuple[str, str]], day: str) -> None:
    if csv_path.exists():
        return
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["name", "id", "date", "status", "time"])
        for name, student_id in students:
            writer.writerow([name, student_id, day, "Absent", ""])


def mark_present_in_csv(csv_path: Path, student_id: str, now: datetime) -> None:
    if not student_id:
        return
    with csv_path.open("r", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
        headers = ["name", "id", "date", "status", "time"]
    changed = False
    for row in rows:
        if row.get("id", "") == student_id and row.get("date", "") == now.date().isoformat():
            if row.get("status", "Absent") != "Present":
                row["status"] = "Present"
                row["time"] = now.strftime("%H:%M:%S")
                changed = True
            break
    if changed:
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=headers)
            writer.writeheader()
            writer.writerows(rows)


def run_recognition(
    threshold: float = 0.5,
    process_every_nth_frame: int = 3,
    cooldown_minutes: int = 5,
    csv_file: str = "attendance_today.csv",
) -> None:
    user_ids, names, student_ids, known_encodings = load_known_faces()
    if known_encodings.shape[0] == 0:
        print("No users found. Register at least one user first.")
        return

    day = datetime.now().date().isoformat()
    csv_path = Path(csv_file)
    ensure_daily_csv(csv_path, list(zip(names, student_ids)), day)

    print(f"Loaded {len(user_ids)} user encodings.")
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        raise RuntimeError("Could not open webcam.")

    frame_count = 0
    last_seen: Dict[int, datetime] = {}
    cooldown = timedelta(minutes=cooldown_minutes)

    while True:
        ok, frame = cap.read()
        if not ok:
            continue

        frame_count += 1
        if frame_count % process_every_nth_frame != 0:
            cv2.imshow("Face Attendance", frame)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
            continue

        small = cv2.resize(frame, (0, 0), fx=0.25, fy=0.25)
        rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)

        locations = face_recognition.face_locations(rgb, model="hog")
        face_encodings = face_recognition.face_encodings(rgb, locations)

        for (top, right, bottom, left), face_encoding in zip(locations, face_encodings):
            distances = np.linalg.norm(known_encodings - face_encoding, axis=1)
            best_idx = int(np.argmin(distances))
            best_distance = float(distances[best_idx])

            label = "Unknown"
            color = (0, 0, 255)

            if best_distance <= threshold:
                user_id = user_ids[best_idx]
                name = names[best_idx]
                student_id = student_ids[best_idx]
                label = f"{name} [{student_id}] ({best_distance:.2f})"
                color = (0, 255, 0)

                now = datetime.now()
                if user_id not in last_seen or (now - last_seen[user_id]) > cooldown:
                    mark_attendance(user_id)
                    mark_present_in_csv(csv_path, student_id, now)
                    last_seen[user_id] = now
                    print(
                        f"Attendance marked for {name} ({student_id}) at {now.strftime('%H:%M:%S')}"
                    )

            top, right, bottom, left = [v * 4 for v in (top, right, bottom, left)]
            cv2.rectangle(frame, (left, top), (right, bottom), color, 2)
            cv2.putText(
                frame,
                label,
                (left, max(0, top - 10)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                color,
                2,
            )

        cv2.imshow("Face Attendance", frame)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run real-time face attendance.")
    parser.add_argument("--threshold", type=float, default=0.5, help="Match threshold")
    parser.add_argument(
        "--skip", type=int, default=3, help="Process every Nth frame for performance"
    )
    parser.add_argument(
        "--cooldown", type=int, default=5, help="Minutes before re-marking attendance"
    )
    parser.add_argument(
        "--csv",
        default="attendance_today.csv",
        help="Daily CSV file path for present/absent marking",
    )
    args = parser.parse_args()

    run_recognition(
        threshold=args.threshold,
        process_every_nth_frame=max(1, args.skip),
        cooldown_minutes=max(0, args.cooldown),
        csv_file=args.csv,
    )


if __name__ == "__main__":
    main()
