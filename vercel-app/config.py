"""Environment-driven settings. Secrets never live in code: .env locally, Vercel env vars in production."""
from __future__ import annotations

import os
from pathlib import Path


def _load_dotenv() -> None:
    """Read KEY=VALUE lines from a .env next to this file or in the repo root; never overrides real env."""
    here = Path(__file__).resolve().parent
    for candidate in (here / ".env", here.parent / ".env"):
        if not candidate.exists():
            continue
        for line in candidate.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()


def env(name: str, default: str | None = None) -> str | None:
    v = os.environ.get(name)
    return v if v not in (None, "") else default


BASE_URL: str = (env("BASE_URL", "http://localhost:8000") or "").rstrip("/")
COOKIE_SECURE: bool = BASE_URL.startswith("https://")
SESSION_DAYS = 30
SESSION_COOKIE = "kc_session"


def is_demo_mode() -> bool:
    """No Google client configured: only the demo button works on the login page."""
    return not env("GOOGLE_CLIENT_ID")
