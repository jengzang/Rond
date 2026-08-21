from __future__ import annotations

import os
import secrets
import string
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = ROOT / ".env"


def load_dotenv(path: Path = ENV_PATH) -> None:
    """Load KEY=value pairs from .env without overriding existing env vars."""
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


def get_required_secret(name: str) -> str:
    load_dotenv()
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit(f"ERROR: Set {name} in environment or .env")
    return value


def random_password(length: int = 28) -> str:
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*()-_=+"
    return "".join(secrets.choice(alphabet) for _ in range(length))


def ensure_local_env() -> bool:
    """Create a local .env with random secrets if missing. Returns True if created."""
    if ENV_PATH.exists():
        load_dotenv()
        return False

    content = (
        "# Local secrets. Do not commit this file.\n"
        f"MAP_PASSWORD={random_password()}\n"
        "PHOTO_TIME_OFFSET_MINUTES=0\n"
        "PHOTO_MATCH_WINDOW_MINUTES=0\n"
        "PHOTO_MAX_DISTANCE_METERS=1000\n"
    )
    ENV_PATH.write_text(content, encoding="utf-8")
    load_dotenv()
    return True
