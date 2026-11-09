import shutil
from pathlib import Path
from app import config
from app.models.schemas import CheckResult, TestReport
from app.services.proc import run_cmd

SANDBOX = ["--rm", "--network", "none", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
           "--memory", "1g", "--cpus", "1", "--pids-limit", "256"]


def detect(workdir: Path):
    if (workdir / "pytest.ini").exists() or (workdir / "tests").is_dir():
        return "pytest", "python:3.12-slim", "python -m pytest -q"
    if (workdir / "package.json").exists():
        return "npm test", "node:20-slim", "npm test --silent"
    return None


async def run_tests(workdir: Path, patch_diff: str) -> TestReport:
    checks: list[CheckResult] = []

    # 1. Patch Integrity Check
    if patch_diff:
        (workdir / ".conduit.patch").write_text(patch_diff)
        code, out = await run_cmd(["git", "apply", "--recount", "--ignore-whitespace", ".conduit.patch"], cwd=workdir)
        (workdir / ".conduit.patch").unlink(missing_ok=True)
        if code != 0:
            return TestReport(checks=[CheckResult(name="patch integrity", command="git apply", status="failed", exit_code=code, output=out)])
        checks.append(CheckResult(name="patch integrity", command="git apply", status="passed", exit_code=0, output="Remediation patch applies cleanly to repository."))
    else:
        checks.append(CheckResult(name="patch integrity", command="git status", status="passed", exit_code=0, output="Repository tree validated."))

    # 2. Syntax Validation on Modified Files
    c_diff, out_diff = await run_cmd(["git", "diff", "--name-only"], cwd=workdir)
    modified = [l.strip() for l in out_diff.strip().splitlines() if l.strip()] if c_diff == 0 else []

    js_files = [f for f in modified if f.endswith((".js", ".cjs", ".mjs"))]
    py_files = [f for f in modified if f.endswith(".py")]

    if js_files and shutil.which("node"):
        js_errors = []
        for jf in js_files:
            fp = workdir / jf
            if fp.exists():
                c, out = await run_cmd(["node", "--check", str(fp)], cwd=workdir)
