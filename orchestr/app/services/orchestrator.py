import asyncio, base64, inspect, re, shutil, tempfile, time
from datetime import datetime, timezone
from pathlib import Path
from app import config
from app.agents import coder, reviewer, scanner, tester
from app.models.schemas import ALLOWED, TERMINAL, PatchAttempt, Review, Run, RunCreate, RunState, ScanResult, StageEvent, TestReport
from app.security.validation import validate_ref
from app.services.events import event_bus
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
        if config.SHALLOW_CLONE:
            args += ["--depth", "1"]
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


def cleanup_workspaces(
    workspace_dir: Path | None = None,
    ttl_hours: int | None = None,
    max_count: int | None = None,
) -> int:
    """Prune expired or excess cloned workspaces from disk to bound storage growth."""
    root = workspace_dir or config.WORKSPACE_DIR
    if not root.exists():
        return 0
    ttl = config.WORKSPACE_TTL_HOURS if ttl_hours is None else ttl_hours
    cap = config.WORKSPACE_MAX_COUNT if max_count is None else max_count
    now = time.time()
    dirs = [d for d in root.iterdir() if d.is_dir()]
    dirs.sort(key=lambda d: d.stat().st_mtime, reverse=True)
    removed = 0
    for idx, d in enumerate(dirs):
        age_hours = (now - d.stat().st_mtime) / 3600.0
        if (ttl > 0 and age_hours > ttl) or (cap > 0 and idx >= cap):
            shutil.rmtree(d, ignore_errors=True)
            removed += 1
    return removed


def _accepts_extra_args(fn, min_positional: int) -> bool:
    try:
        sig = inspect.signature(fn)
        params = list(sig.parameters.values())
        return len(params) > min_positional or any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in params)
    except (TypeError, ValueError):
        return False


class Orchestrator:
    def __init__(self, pipeline=None, gh=GitHub, store=None, queue=None):
        self.store, self.queue = store or MemoryStore(), queue
        self.runs: dict[str, Run] = {}
        self.tasks: dict[str, asyncio.Task] = {}
        self._tokens: dict[str, str] = {}  # never serialized
        self.pipe, self.gh = pipeline or Pipeline(), gh

    def create(self, req: RunCreate, user_id="local", demo=False, token="") -> Run:
        run = Run(
            repo_url=DEMO_URL if demo else req.repo_url,
            ref=req.ref,
            user_id=user_id,
            demo=demo,
            max_attempts=config.MAX_ATTEMPTS,
            generate_regression_test=req.generate_regression_test,
            policy={"auto_pr": bool(req.auto_pr and not demo), "actions": []},
        )
        run.history.append(StageEvent(state=RunState.queued, at=datetime.now(timezone.utc)))
        self.runs[run.id], self._tokens[run.id] = run, token
        return run

    async def start(self, run: Run, token: str = ""):
        await self.store.save(run)
        event_bus.publish(run)
        if self.queue is not None:  # tokens cross Redis only encrypted
            from app.security import crypto
            await self.queue.enqueue_job("execute_run", run.id, crypto.encrypt(token) if token else "")
        else:
            self.tasks[run.id] = asyncio.create_task(self._execute(run))

    async def load(self, run_id: str):
        return await self.store.get(run_id) or self.runs.get(run_id)

    async def list_runs(self, user_id: str, limit: int = 30) -> list[Run]:
        if hasattr(self.store, "list_runs"):
            return await self.store.list_runs(user_id, limit=limit)
        rows = [r for r in self.runs.values() if r.user_id == user_id]
        rows.sort(key=lambda r: r.created_at, reverse=True)
        return rows[:limit]

    async def count_active(self, user_id: str) -> int:
        if hasattr(self.store, "count_active"):
            return await self.store.count_active(user_id)
        return sum(1 for r in self.runs.values() if r.user_id == user_id and r.state not in TERMINAL)

    def transition(self, run: Run, new: RunState, note: str = ""):
        if new not in ALLOWED[run.state]:
            raise InvalidTransition(f"{run.state.value} -> {new.value}")
        run.state = new
        run.history.append(StageEvent(state=new, at=datetime.now(timezone.utc), note=note))

    async def _go(self, run: Run, new: RunState, note: str = ""):
        if new not in TERMINAL and await self.store.is_cancelled(run.id):
            raise asyncio.CancelledError()
        self.transition(run, new, note)
        await self.store.save(run)
        event_bus.publish(run)

    async def _fail(self, run: Run, msg: str, state=RunState.failed):
        if run.state not in TERMINAL:
            run.error = msg
            await self._go(run, state, msg)

    async def _execute(self, run: Run):
        # Persistent workspace directory for in-place cloning and inspection
        cleanup_workspaces()
        safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", run.repo_url.rstrip("/").split("/")[-1])
        repo_workspace = config.WORKSPACE_DIR / f"{safe_name}_{run.id[:8]}"
        repo_workspace.mkdir(parents=True, exist_ok=True)
        work = repo_workspace / "repo"

        try:
            effective_token = self._tokens.get(run.id, "") or config.GITHUB_TOKEN
            await self._go(run, RunState.cloning)
            await self.pipe.clone(run, work, effective_token)
            run.base_sha = await self.pipe.head_sha(work)
            run.local_path = str(work.resolve())

            await self._go(run, RunState.scanning)
            run.scan = await self.pipe.scan(work)
            if run.scan.status != "ok":
                return await self._fail(run, f"Scan {run.scan.status}: {run.scan.note}")
            if not run.scan.findings:
                return await self._go(run, RunState.completed, "No findings; nothing to patch")

            active_scan = run.scan
            last_good_diff = ""
            restore_checkpoint = False
            feedback = None
            for attempt in range(1, config.MAX_ATTEMPTS + 1):
                if attempt > 1 and restore_checkpoint and (work / ".git").exists():
                    await run_cmd(["git", "checkout", "--", "."], cwd=work)
                    if last_good_diff.strip():
                        pf = work / ".conduit.ckpt.patch"
                        pf.write_text(last_good_diff, encoding="utf-8")
                        await run_cmd(["git", "apply", "--recount", "--ignore-whitespace", ".conduit.ckpt.patch"], cwd=work)
                        pf.unlink(missing_ok=True)
                run.attempts = attempt
                await self._go(run, RunState.patching, f"iteration {attempt}/{config.MAX_ATTEMPTS} ({len(active_scan.findings)} finding(s))")
                if _accepts_extra_args(self.pipe.patch, 3):
                    run.patch = await self.pipe.patch(work, active_scan, feedback, run.generate_regression_test)
                else:
                    run.patch = await self.pipe.patch(work, active_scan, feedback)
                if run.patch.status == "unavailable":
                    return await self._fail(run, f"Patch {run.patch.status}: {run.patch.note}")
                if run.patch.status != "ok":
                    restore_checkpoint = True
                    feedback = run.patch.note or "Previous patch failed to apply cleanly; regenerate a minimal valid patch."
                    if attempt == config.MAX_ATTEMPTS:
                        return await self._fail(run, f"Patch {run.patch.status}: {run.patch.note}")
                    continue
                run.files = changed_files(run.patch.diff)

                await self._go(run, RunState.reviewing)
                if _accepts_extra_args(self.pipe.review, 2):
                    run.review = await self.pipe.review(run.scan, run.patch, work)
                else:
                    run.review = await self.pipe.review(run.scan, run.patch)
                if run.review.status != "ok":
                    return await self._fail(run, f"Review {run.review.status}: {run.review.summary}")

                attempt_rec = PatchAttempt(
                    attempt=attempt,
                    diff=run.patch.diff,
                    explanation=run.patch.explanation,
                    files=list(run.files),
                    changes=list(run.patch.changes),
                    review_verdict=run.review.verdict,
                    review_summary=run.review.summary,
                )

                if run.review.verdict == "rejected":
                    run.patch_history.append(attempt_rec)
                    return await self._go(run, RunState.rejected, "Reviewer rejected the patch")
                if run.review.verdict == "changes_requested":
                    run.patch_history.append(attempt_rec)
                    restore_checkpoint = True
                    feedback = "; ".join(run.review.issues) or run.review.summary
                    if attempt == config.MAX_ATTEMPTS:
                        return await self._go(run, RunState.completed, "Changes still requested at retry limit; not verified")
                    continue

                await self._go(run, RunState.testing)
                if _accepts_extra_args(self.pipe.test, 2):
                    run.tests = await self.pipe.test(work, run.patch.diff, run.scan.findings)
                else:
                    run.tests = await self.pipe.test(work, run.patch.diff)
