import argparse
import csv
import calendar
from datetime import datetime, timedelta
from pathlib import Path

import cv2
import face_recognition
import numpy as np

from db import blob_to_encoding, get_connection, init_db
from paths import ensure_exports_dir
from security import audit_log, verify_or_setup_pin_cli


def load_students():
    conn = get_connection()
    init_db(conn)
    rows = conn.execute(
        """
        SELECT id, name, COALESCE(student_id, ''), COALESCE(department, ''),
               COALESCE(year, ''), COALESCE(section_name, ''), COALESCE(phone, ''),
               COALESCE(email, ''), encoding
        FROM users
        """
    ).fetchall()
    conn.close()
    if not rows:
        return [], np.empty((0, 128), dtype=np.float32)

    students = [
        {
            "user_id": row[0],
            "name": row[1],
            "student_id": row[2],
            "department": row[3],
            "year": row[4],
            "section_name": row[5],
            "phone": row[6],
            "email": row[7],
        }
        for row in rows
    ]
    encodings = np.array([blob_to_encoding(row[8]) for row in rows], dtype=np.float32)
    return students, encodings


def _month_headers(year: int, month: int) -> list[str]:
    total_days = calendar.monthrange(year, month)[1]
    return ["SrNo", "Name", "StudentID"] + [str(d) for d in range(1, total_days + 1)]


def ensure_monthly_sheet(csv_path: Path, students: list[dict], year: int, month: int) -> None:
    headers = _month_headers(year, month)
    day_headers = headers[3:]

    existing_rows: list[dict] = []
    if csv_path.exists():
        with csv_path.open("r", newline="", encoding="utf-8") as f:
            existing_rows = list(csv.DictReader(f))

    row_by_student = {row.get("StudentID", ""): row for row in existing_rows}
    merged_rows: list[dict] = []
    for i, student in enumerate(students, start=1):
        sid = student["student_id"]
        row = row_by_student.get(sid, {})
        merged = {"SrNo": str(i), "Name": student["name"], "StudentID": sid}
        for day in day_headers:
            value = row.get(day, "A")
            merged[day] = "P" if value == "P" else "A"
        merged_rows.append(merged)

    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        writer.writeheader()
        writer.writerows(merged_rows)


def mark_present(csv_path: Path, student_id: str, now: datetime) -> None:
    day_col = str(now.day)
    with csv_path.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        headers = reader.fieldnames or []
        rows = list(reader)

    changed = False
    for row in rows:
        if row.get("StudentID", "") == student_id:
            if row.get(day_col, "A") != "P":
                row[day_col] = "P"
                changed = True
            break

    if changed:
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=headers)
            writer.writeheader()
            writer.writerows(rows)


def log_db_attendance(user_id: int, now: datetime) -> None:
    conn = get_connection()
    conn.execute(
        "INSERT INTO attendance (user_id, timestamp) VALUES (?, ?)",
        (user_id, now.isoformat(timespec="seconds")),
    )
    conn.commit()
    conn.close()


def run_scanner(
    threshold: float,
    skip: int,
    cooldown_minutes: int,
    csv_path: Path,
    process_scale: float,
    camera_width: int,
    camera_height: int,
    label_seconds: float,
) -> None:
    students, known_encodings = load_students()
    if known_encodings.shape[0] == 0:
        print("No students found. First register students in enroll_student_gui.py")
        return

    now_for_sheet = datetime.now()
    ensure_monthly_sheet(csv_path, students, now_for_sheet.year, now_for_sheet.month)
    print(f"Loaded {len(students)} students. Scanning started. Press 'q' to stop.")
    audit_log("scanner", "success", "Scanner started")

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        raise RuntimeError("Could not open webcam.")
    # Keep camera workload lower for smoother preview FPS.
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, camera_width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, camera_height)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

    frame_count = 0
    cooldown = timedelta(minutes=cooldown_minutes)
    last_seen: dict[int, datetime] = {}
    # Keep latest matched labels visible for a short time.
    active_labels: dict[int, dict] = {}

    while True:
        ok, frame = cap.read()
        if not ok:
            continue

        frame_count += 1
        now = datetime.now()
        active_labels = {
            user_id: info
            for user_id, info in active_labels.items()
            if info["expires_at"] > now
        }

        if frame_count % skip == 0:
            small = cv2.resize(frame, (0, 0), fx=process_scale, fy=process_scale)
            rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
            locations = face_recognition.face_locations(rgb, model="hog")
            encodings = face_recognition.face_encodings(rgb, locations)

            for (top, right, bottom, left), face_encoding in zip(locations, encodings):
                distances = np.linalg.norm(known_encodings - face_encoding, axis=1)
                best_idx = int(np.argmin(distances))
                best_distance = float(distances[best_idx])

                label = "Unknown"
                color = (0, 0, 255)

                if best_distance <= threshold:
                    student = students[best_idx]
                    user_id = student["user_id"]
                    label = f"{student['name']} ({student['student_id']})"
                    color = (0, 255, 0)

                    if user_id not in last_seen or (now - last_seen[user_id]) > cooldown:
                        log_db_attendance(user_id, now)
                        mark_present(csv_path, student["student_id"], now)
                        last_seen[user_id] = now
                        audit_log(
                            "mark_attendance", "success", f"{student['student_id']} day={now.day}"
                        )
                        print(
                            f"Marked Present: {student['name']} ({student['student_id']}) day {now.day}"
                        )

                    inv_scale = 1.0 / process_scale
                    top, right, bottom, left = [
                        int(v * inv_scale) for v in (top, right, bottom, left)
                    ]
                    active_labels[user_id] = {
                        "box": (top, right, bottom, left),
                        "label": label,
                        "color": color,
                        "expires_at": now + timedelta(seconds=label_seconds),
                    }

        for info in active_labels.values():
            top, right, bottom, left = info["box"]
            cv2.rectangle(frame, (left, top), (right, bottom), info["color"], 2)
            cv2.putText(
                frame,
                info["label"],
                (left, max(0, top - 10)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                info["color"],
                2,
            )

        cv2.imshow("Attendance Scanner", frame)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()


def main() -> None:
    parser = argparse.ArgumentParser(description="Separate attendance scanning app.")
    parser.add_argument("--skip-auth", action="store_true", help="Skip PIN verification")
    parser.add_argument("--threshold", type=float, default=0.5)
    parser.add_argument("--skip", type=int, default=5)
    parser.add_argument("--cooldown", type=int, default=5)
    parser.add_argument(
        "--process-scale",
        type=float,
        default=0.2,
        help="Face processing scale (lower = faster, less accurate).",
    )
    parser.add_argument("--camera-width", type=int, default=640)
    parser.add_argument("--camera-height", type=int, default=480)
    parser.add_argument(
        "--label-seconds",
        type=float,
        default=3.0,
        help="How long matched name/roll is shown on screen.",
    )
    parser.add_argument(
        "--csv",
        default="",
    )
    args = parser.parse_args()
    
    if not args.skip_auth and not verify_or_setup_pin_cli("start scanner"):
        return

    exports_dir = ensure_exports_dir()
    csv_path = (
        Path(args.csv)
        if args.csv
        else exports_dir / f"attendance_{datetime.now().strftime('%Y_%m')}.csv"
    )

    run_scanner(
        threshold=args.threshold,
        skip=max(1, args.skip),
        cooldown_minutes=max(0, args.cooldown),
        csv_path=csv_path,
        process_scale=min(1.0, max(0.1, args.process_scale)),
        camera_width=max(320, args.camera_width),
        camera_height=max(240, args.camera_height),
        label_seconds=max(0.5, args.label_seconds),
    )


if __name__ == "__main__":
    main()
