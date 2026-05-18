from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parent
EXPORTS_DIR = PROJECT_DIR / "exports"


def ensure_exports_dir() -> Path:
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    return EXPORTS_DIR
