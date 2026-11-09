import asyncio, base64, re, shutil, tempfile
from datetime import datetime, timezone
from pathlib import Path
from app import config
from app.agents import coder, reviewer, scanner, tester
from app.models.schemas import ALLOWED, TERMINAL, Review, Run, RunCreate, RunState, StageEvent, TestReport
from app.security.validation import validate_ref
from app.services.github import GitHub
from app.services.proc import run_cmd
from app.services.store import MemoryStore

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "vulnerable_app"
DEMO_URL = "https://github.com/conduit-demo/vulnerable-fixture"


class InvalidTransition(Exception): pass
class PolicyError(Exception):
    def __init__(self, status: int, msg: str): self.status, self.msg = status, msg


def compute_verdict(review: Review | None, tests: TestReport | None) -> bool:
    """Verified only if review approved AND >=1 check passed AND none failed/unavailable."""
    if not review or review.status != "ok" or review.verdict != "approved" or not tests or not tests.checks:
        return False
    s = [c.status for c in tests.checks]
    return "passed" in s and not any(x in ("failed", "unavailable") for x in s)


def _auth_env(token: str):
    if not token:
        return {}
    b = base64.b64encode(f"x-access-token:{token}".encode()).decode()  # via env: not visible in argv
    return {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.extraheader", "GIT_CONFIG_VALUE_0": f"Authorization: Basic {b}"}


class Pipeline:
    async def clone(self, run: Run, dest: Path, token: str = ""):
        if run.demo:
            shutil.copytree(FIXTURE, dest)
            for a in (["init", "-q"], ["add", "."], ["-c", "user.name=c", "-c", "user.email=c@c", "commit", "-qm", "fixture"]):
                await run_cmd(["git", *a], cwd=dest)
            return
        args = ["git", "clone", "--no-tags", "--config", "core.hooksPath="]
        if run.ref:
            args += ["--branch", run.ref]
        code, out = await run_cmd(args + ["--", run.repo_url, str(dest)], env=_auth_env(token))
        if code != 0:
            raise RuntimeError(f"clone failed: {out[-250:].strip()}")

    async def head_sha(self, work: Path) -> str:
        return (await run_cmd(["git", "rev-parse", "HEAD"], cwd=work))[1].strip()

    async def commit_push(self, work: Path, branch: str, msg: str, token: str, url: str):
        # Switch to branch if not already on it
        c_br, _ = await run_cmd(["git", "checkout", branch], cwd=work)
        if c_br != 0:
            c_br2, _ = await run_cmd(["git", "checkout", "-b", branch], cwd=work)
            if c_br2 != 0:
                raise RuntimeError(f"failed to checkout branch {branch}")
        
        await run_cmd(["git", "add", "-A"], cwd=work)
        c_status, s_out = await run_cmd(["git", "status", "--porcelain"], cwd=work)
        if c_status == 0 and s_out.strip():
            c, o = await run_cmd([
                "git", "-c", "user.name=CONDUIT", "-c", "user.email=conduit@users.noreply.github.com",
                "commit", "-m", msg
            ], cwd=work)
            if c != 0:
                raise RuntimeError(f"git commit failed: {o}")
                
        c, o = await run_cmd(["git", "push", "-u", "--", url, f"HEAD:refs/heads/{branch}"], cwd=work, env=_auth_env(token))
        if c != 0:
            raise RuntimeError(f"push failed: {o[-200:].strip()}")

    async def apply(self, work: Path, diff: str) -> bool:
        (work / ".conduit.patch").write_text(diff)
        c, _ = await run_cmd(["git", "apply", "--recount", "--ignore-whitespace", ".conduit.patch"], cwd=work)
        (work / ".conduit.patch").unlink(missing_ok=True)
        return c == 0

    scan = staticmethod(scanner.scan)
    patch = staticmethod(coder.patch)
    review = staticmethod(reviewer.review)
    test = staticmethod(tester.run_tests)


def changed_files(diff: str) -> list[str]:
    files = []
    for l in diff.splitlines():
        if l.startswith("+++ b/"):
            files.append(l[6:].strip())
        elif l.startswith("+++ ") and not l.startswith("+++ /dev/null"):
            p = l[4:].strip()
            files.append(p[2:] if p.startswith("b/") else p)
    return list(dict.fromkeys(files))


