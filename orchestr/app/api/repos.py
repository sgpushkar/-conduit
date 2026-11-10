import re
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException
from app import config
from app.security.sessions import Session, current
from app.services.github import GitHub, GitHubError
from app.services.orchestrator import DEMO_URL
from app.services.proc import run_cmd

router = APIRouter(prefix="/api/repositories", tags=["repositories"])
NAME = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")


async def get_local_workspaces() -> list[dict]:
    workspaces = []
    w_dir = config.WORKSPACE_DIR
    if not w_dir.exists():
        return []
    
    for item in w_dir.iterdir():
        if not item.is_dir():
            continue
        # Check if repo is directly in item or in item/repo
        target_repo = item / "repo" if (item / "repo" / ".git").exists() else (item if (item / ".git").exists() else None)
        if target_repo:
            c, branch_out = await run_cmd(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=target_repo)
            branch = branch_out.strip() if c == 0 else "main"
            c2, remote_out = await run_cmd(["git", "config", "--get", "remote.origin.url"], cwd=target_repo)
            remote = remote_out.strip() if c2 == 0 and remote_out.strip() else f"local://{item.name}"
            
            workspaces.append({
                "full_name": f"local/{item.name}",
                "html_url": remote,
                "description": f"Local workspace on disk at {target_repo.resolve()}",
                "language": "Local",
                "default_branch": branch,
                "private": True,
                "updated_at": "On Disk",
                "source": "workspace",
                "local_path": str(target_repo.resolve())
            })
    return workspaces


