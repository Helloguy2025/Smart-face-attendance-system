import csv
from pathlib import Path

from db import get_connection, init_db
from paths import ensure_exports_dir
from security import verify_or_setup_pin_cli


def export_csv(output_file: Path) -> None:
    conn = get_connection()
    init_db(conn)
    rows = conn.execute(
        """
        SELECT a.id, u.name, a.user_id, a.timestamp
        FROM attendance a
        JOIN users u ON u.id = a.user_id
        ORDER BY a.timestamp DESC
        """
    ).fetchall()
    conn.close()

    with output_file.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["attendance_id", "name", "user_id", "timestamp"])
        writer.writerows(rows)

    print(f"Exported {len(rows)} records to {output_file}")


if __name__ == "__main__":
    import sys
    skip_auth = "--skip-auth" in sys.argv
    if not skip_auth and not verify_or_setup_pin_cli("export attendance history"):
        raise SystemExit(1)
    exports_dir = ensure_exports_dir()
    export_csv(exports_dir / "attendance_export.csv")
