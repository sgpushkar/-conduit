import secrets, time
from dataclasses import dataclass, field
from fastapi import Depends, HTTPException, Request
from app import config


@dataclass
class Session:
    csrf: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    expires: float = field(default_factory=lambda: time.time() + config.SESSION_TTL)
    oauth_state: str = ""
    verifier: str = ""
    token: str = ""  # GitHub token: server-side only, never sent to the browser
    login: str = ""
    avatar_url: str = ""
    user_id: str = ""
    demo: bool = False


SESSIONS: dict[str, Session] = {}
COOKIE = "conduit_sid"


def new_session() -> tuple[str, Session]:
    sid = secrets.token_urlsafe(32)
