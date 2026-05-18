import getpass
import hashlib
import json
import secrets
import time
from pathlib import Path
from tkinter import simpledialog

from db import get_connection, init_db


SECURITY_FILE = Path(".security.json")
MAX_FAILED_ATTEMPTS = 5
LOCK_MINUTES = 10


def _hash_pin(pin: str, salt: str) -> str:
    data = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt.encode("utf-8"), 120000)
    return data.hex()


def _load_security() -> dict:
    if not SECURITY_FILE.exists():
        return {}
    return json.loads(SECURITY_FILE.read_text(encoding="utf-8"))


def _save_security(data: dict) -> None:
    SECURITY_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _is_locked(data: dict) -> bool:
    return time.time() < float(data.get("locked_until", 0))


def _record_failure(data: dict) -> None:
    failed = int(data.get("failed_attempts", 0)) + 1
    data["failed_attempts"] = failed
    if failed >= MAX_FAILED_ATTEMPTS:
        data["locked_until"] = time.time() + (LOCK_MINUTES * 60)
    _save_security(data)


def _record_success(data: dict) -> None:
    data["failed_attempts"] = 0
    data["locked_until"] = 0
    _save_security(data)


def audit_log(action: str, status: str, details: str = "") -> None:
    conn = get_connection()
    init_db(conn)
    conn.execute(
        """
        INSERT INTO audit_logs (action, status, details, timestamp)
        VALUES (?, ?, ?, datetime('now'))
        """,
        (action, status, details),
    )
    conn.commit()
    conn.close()


def verify_or_setup_pin_gui(parent, action_name: str = "access") -> bool:
    data = _load_security()
    if _is_locked(data):
        audit_log("auth", "blocked", f"Locked while trying {action_name}")
        return False

    if "pin_hash" not in data:
        pin1 = simpledialog.askstring("Set Admin PIN", "Create 4-digit admin PIN:", show="*", parent=parent)
        if not pin1:
            return False
        pin2 = simpledialog.askstring("Confirm PIN", "Re-enter PIN:", show="*", parent=parent)
        if pin1 != pin2 or not pin1.isdigit() or len(pin1) != 4:
            audit_log("auth", "failed", "Invalid PIN setup attempt")
            return False
        salt = secrets.token_hex(16)
        data["salt"] = salt
        data["pin_hash"] = _hash_pin(pin1, salt)
        data["failed_attempts"] = 0
        data["locked_until"] = 0
        _save_security(data)
        audit_log("auth", "success", "PIN initialized")
        return True

    pin = simpledialog.askstring("Admin PIN", f"Enter admin PIN to {action_name}:", show="*", parent=parent)
    if not pin:
        return False
    candidate = _hash_pin(pin, str(data["salt"]))
    if secrets.compare_digest(candidate, str(data["pin_hash"])):
        _record_success(data)
        audit_log("auth", "success", f"PIN verified for {action_name}")
        return True

    _record_failure(data)
    audit_log("auth", "failed", f"Wrong PIN for {action_name}")
    return False


def verify_or_setup_pin_cli(action_name: str = "access") -> bool:
    data = _load_security()
    if _is_locked(data):
        audit_log("auth", "blocked", f"Locked while trying {action_name}")
        print("System temporarily locked due to multiple wrong PIN attempts.")
        return False

    if "pin_hash" not in data:
        pin1 = getpass.getpass("Create 4-digit admin PIN: ").strip()
        pin2 = getpass.getpass("Re-enter PIN: ").strip()
        if pin1 != pin2 or not pin1.isdigit() or len(pin1) != 4:
            audit_log("auth", "failed", "Invalid CLI PIN setup")
            print("Invalid PIN setup.")
            return False
        salt = secrets.token_hex(16)
        data["salt"] = salt
        data["pin_hash"] = _hash_pin(pin1, salt)
        data["failed_attempts"] = 0
        data["locked_until"] = 0
        _save_security(data)
        audit_log("auth", "success", "CLI PIN initialized")
        return True

    pin = getpass.getpass(f"Enter admin PIN to {action_name}: ").strip()
    candidate = _hash_pin(pin, str(data["salt"]))
    if secrets.compare_digest(candidate, str(data["pin_hash"])):
        _record_success(data)
        audit_log("auth", "success", f"CLI PIN verified for {action_name}")
        return True

    _record_failure(data)
    audit_log("auth", "failed", f"Wrong CLI PIN for {action_name}")
    print("Wrong PIN.")
    return False

# --- Programmatic API for CustomTkinter UIs ---

def is_pin_setup() -> bool:
    return "pin_hash" in _load_security()

def check_is_locked(action_name: str = "access") -> bool:
    data = _load_security()
    if _is_locked(data):
        audit_log("auth", "blocked", f"Locked while trying {action_name}")
        return True
    return False

def setup_new_pin(pin: str) -> bool:
    if len(pin) != 4 or not pin.isdigit():
        audit_log("auth", "failed", "Invalid PIN setup attempt")
        return False
    data = _load_security()
    salt = secrets.token_hex(16)
    data["salt"] = salt
    data["pin_hash"] = _hash_pin(pin, salt)
    data["failed_attempts"] = 0
    data["locked_until"] = 0
    _save_security(data)
    audit_log("auth", "success", "PIN initialized")
    return True

def verify_pin(pin: str, action_name: str = "access") -> bool:
    data = _load_security()
    if "pin_hash" not in data:
        return False
        
    candidate = _hash_pin(pin, str(data["salt"]))
    if secrets.compare_digest(candidate, str(data["pin_hash"])):
        _record_success(data)
        audit_log("auth", "success", f"PIN verified for {action_name}")
        return True

    _record_failure(data)
    audit_log("auth", "failed", f"Wrong PIN for {action_name}")
    return False

