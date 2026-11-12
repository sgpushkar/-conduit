from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from app.models.schemas import Run, RunCreate, RunState, TERMINAL
from app.security.sessions import Session, csrf, current
from app.services.github import GitHub, GitHubError
from app.services.orchestrator import PolicyError, orchestrator as orch

router = APIRouter(prefix="/api/runs", tags=["runs"])


class Approval(BaseModel):
    confirm: bool = False
    action: Literal["pr", "branch", "local", "discard"] = "pr"
    branch: str | None = None
    message: str | None = None
    token: str | None = None


async def _get(run_id: str, s: Session) -> Run:
    r = await orch.load(run_id)
    if not r:
        raise HTTPException(404, "Run not found")
    # Allow if matching user or if both belong to local workspace analyst / demo sessions
    same_local = (r.user_id in ("analyst", "local", "demo") or r.user_id.startswith("analyst_")) and \
                 (s.user_id in ("analyst", "local", "demo") or s.user_id.startswith("analyst_"))
    if r.user_id != s.user_id and not same_local:
        raise HTTPException(404, "Run not found")
    return r


@router.post("", status_code=202, response_model=Run)
async def create_run(req: RunCreate, s: Session = Depends(csrf)):
    if s.token:
        o, r = req.repo_url.rstrip("/").split("/")[-2:]
        try:
            info = await GitHub(s.token).repo(o, r)
            if req.auto_pr and not info.get("permissions", {}).get("push"):
                req.auto_pr = False
        except GitHubError:
            pass  # git clone will validate repository access with the token
    elif not s.demo:
        if req.auto_pr:
            req.auto_pr = False  # token required for publishing; proceed with remediation and prompt on approval
        o, r = req.repo_url.rstrip("/").split("/")[-2:]
        try:
            await GitHub("").repo(o, r)
        except GitHubError:
            pass  # git clone will validate the repository
    run = orch.create(req, s.user_id, s.demo, s.token)
    await orch.start(run, s.token)
    return run


@router.get("/{run_id}", response_model=Run)
async def get_run(run_id: str, s: Session = Depends(current)):
    return await _get(run_id, s)


@router.get("/{run_id}/report")
async def report(run_id: str, s: Session = Depends(current)):
    r = await _get(run_id, s)
    if r.state not in TERMINAL | {RunState.awaiting_approval}:
        raise HTTPException(409, "Run not finished")
    return orch.report(r)


