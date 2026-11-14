import pytest
from fastapi.testclient import TestClient
from app import config
from app.main import app
from app.models.schemas import *
from app.security.sessions import SESSIONS, Session
from app.services.orchestrator import Orchestrator, PolicyError
from tests.test_conduit import APPROVE, Fake, OKP, OKS, chk

URL = "https://github.com/a/b"


class FakeGH:
    sha, default, push = "abc123", "main", True
    def __init__(self, t): pass
    async def repo(self, o, r): return {"default_branch": self.default, "permissions": {"push": self.push}}
    async def branch_sha(self, o, r, b): return self.sha
    async def create_pr(self, *a): return {"html_url": "https://github.com/a/b/pull/1"}


class Pub(Fake):
    def __init__(self, *a):
        super().__init__(*a); self.pushed = []
    async def apply(self, w, d): return True
    async def commit_push(self, w, branch, *a): self.pushed.append(branch)


async def verified_run(o):
    r = o.create(RunCreate(repo_url=URL), "u1"); await o._execute(r); return r


def orch(review=APPROVE, tests=chk("passed"), gh=FakeGH):
    return Orchestrator(Pub(review, tests), gh)


def client():
    c = TestClient(app); SESSIONS.clear()
    c.post("/auth/demo"); return c


def test_unauthenticated_and_csrf():
    c = TestClient(app); SESSIONS.clear()
    assert c.get("/api/me").status_code == 401
    c = client()
    csrf = c.get("/api/me").json()["csrf"]
    assert c.post("/api/runs", json={"repo_url": URL}).status_code == 403
    assert c.post("/api/runs", json={"repo_url": "bad"}, headers={"X-CSRF-Token": csrf}).status_code == 422


def test_oauth_state_validation(monkeypatch):
    c = TestClient(app); SESSIONS.clear()
    assert c.get("/auth/github/callback?code=x&state=y").status_code == 400
    monkeypatch.setattr(config, "GITHUB_CONFIGURED", True)
    r = c.get("/auth/github/login", follow_redirects=False)
    assert "code_challenge_method=S256" in r.headers["location"]
    assert c.get("/auth/github/callback?code=x&state=wrong").status_code == 400


