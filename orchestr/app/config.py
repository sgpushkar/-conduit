import os
from pathlib import Path

_env = Path(__file__).resolve().parents[1] / ".env"  # auto-load orchestr/.env (real env vars win)
if _env.exists():
    for _l in _env.read_text().splitlines():
        _l = _l.strip()
        if _l and not _l.startswith("#") and "=" in _l:
            _k, _v = _l.split("=", 1)
            os.environ[_k.strip()] = _v.strip().strip('"')

def _b(name, default):
    return os.getenv(name, str(default)).lower() in ("1", "true", "yes")

CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "gemini-3.5-flash-lite")
LLM_API_URL = os.getenv("LLM_API_URL", "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent")
SEMGREP_CONFIG = os.getenv("SEMGREP_CONFIG", "auto")
ALLOW_DOCKER_TESTS = _b("ALLOW_DOCKER_TESTS", True)
STEP_TIMEOUT = int(os.getenv("STEP_TIMEOUT_SECONDS", "300"))
MAX_OUTPUT_CHARS = 8000
