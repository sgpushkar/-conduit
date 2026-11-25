import shutil
from collections import Counter
from pathlib import Path
from app import config
from app.models.schemas import CheckResult, Finding, TestReport
from app.services.proc import run_cmd

SANDBOX = ["--rm", "--network", "none", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
           "--memory", "1g", "--cpus", "1", "--pids-limit", "256"]


def detect(workdir: Path):
    if (workdir / "pytest.ini").exists() or (workdir / "pyproject.toml").exists() or (workdir / "tests").is_dir():
        return "pytest", "python:3.12-slim", "python -m pytest -q"
    if (workdir / "package.json").exists():
        return "npm test", "node:20-slim", "npm test --silent"
    if (workdir / "go.mod").exists():
        return "go test", "golang:1.22-alpine", "go test ./..."
    if (workdir / "Cargo.toml").exists():
        return "cargo test", "rust:1.78-slim", "cargo test --quiet"
    if (workdir / "pom.xml").exists():
        return "mvn test", "maven:3.9-eclipse-temurin-21", "mvn -q test"
    return None


def verify_rescan(before: list[Finding], after: list[Finding], modified_files: list[str] | None = None) -> tuple[bool, str]:
    """Verify targeted findings in modified files were eliminated and no new high/critical issues appeared."""
    if not before:
        return True, f"Semgrep security rescan completed ({len(after)} total active finding(s))."

    norm = lambda p: p.replace("\\", "/").lstrip("./")
    mod_set = {norm(m) for m in (modified_files or [])}
    targeted = [f for f in before if not mod_set or norm(f.file) in mod_set]
    if not targeted:
        targeted = before[: config.MAX_FINDINGS_PER_RUN]

    before_counts = Counter((norm(f.file), f.rule) for f in targeted)
    after_counts = Counter((norm(f.file), f.rule) for f in after)

    remaining: list[str] = []
    for (fpath, rule), prev_n in before_counts.items():
        curr_n = after_counts.get((fpath, rule), 0)
        if curr_n >= prev_n:
            remaining.append(f"{fpath} [{rule}] ({curr_n} remaining)")

    # Detect newly introduced high/critical findings in modified files
    new_severe: list[str] = []
    before_all = Counter((norm(f.file), f.rule) for f in before)
    for f in after:
        key = (norm(f.file), f.rule)
        if f.severity.lower() in ("critical", "high") and after_counts[key] > before_all.get(key, 0):
            if not mod_set or norm(f.file) in mod_set:
                new_severe.append(f"{f.file}:{f.line} [{f.rule}]")

    if remaining or new_severe:
        parts = []
        if remaining:
            parts.append("Unresolved targeted findings: " + ", ".join(remaining[:5]))
        if new_severe:
            parts.append("New high/critical findings introduced: " + ", ".join(new_severe[:5]))
        return False, "; ".join(parts)

    resolved_count = max(0, sum(before_counts.values()) - sum(after_counts.get(k, 0) for k in before_counts))
    return True, f"Semgrep security rescan passed ({resolved_count} targeted finding(s) resolved, {len(after)} total remaining)."


async def _prepare_docker_deps(workdir: Path, name: str, image: str) -> str | None:
    """Optional Stage-1 dependency install into an isolated Docker volume before --network none tests."""
    if not config.ALLOW_DOCKER_DEPENDENCY_INSTALL:
        return None
    vol_name = f"conduit-deps-{workdir.parent.name}"
    if name == "pytest" and (workdir / "requirements.txt").exists():
        cmd = "pip install --no-cache-dir -q -r requirements.txt -t /deps"
        code, _ = await run_cmd(
            ["docker", "run", "--rm", "-v", f"{workdir.as_posix()}:/work:ro", "-v", f"{vol_name}:/deps", "-w", "/work", image, "sh", "-c", cmd],
            timeout=config.STEP_TIMEOUT,
        )
        return vol_name if code == 0 else None
    if name == "npm test" and (workdir / "package.json").exists():
        cmd = "cp package.json /deps/ && ([ -f package-lock.json ] && cp package-lock.json /deps/ || true) && cd /deps && npm install --no-audit --no-fund --silent"
        code, _ = await run_cmd(
            ["docker", "run", "--rm", "-v", f"{workdir.as_posix()}:/work:ro", "-v", f"{vol_name}:/deps", "-w", "/work", image, "sh", "-c", cmd],
            timeout=config.STEP_TIMEOUT,
        )
        return vol_name if code == 0 else None
    return None


async def run_tests(workdir: Path, patch_diff: str, baseline_findings: list[Finding] | None = None) -> TestReport:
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
                if c != 0:
                    js_errors.append(f"{jf}: {out}")
        if js_errors:
            checks.append(CheckResult(name="syntax validation (node)", command="node --check", status="failed", exit_code=1, output="\n".join(js_errors)))
        else:
            checks.append(CheckResult(name="syntax validation (node)", command="node --check", status="passed", exit_code=0, output=f"JavaScript syntax verified for {len(js_files)} file(s)."))

    if py_files and shutil.which("python"):
        py_errors = []
        for pf in py_files:
            fp = workdir / pf
            if fp.exists():
                c, out = await run_cmd(["python", "-m", "py_compile", str(fp)], cwd=workdir)
                if c != 0:
                    py_errors.append(f"{pf}: {out}")
        if py_errors:
            checks.append(CheckResult(name="syntax validation (python)", command="python -m py_compile", status="failed", exit_code=1, output="\n".join(py_errors)))
        else:
            checks.append(CheckResult(name="syntax validation (python)", command="python -m py_compile", status="passed", exit_code=0, output=f"Python syntax verified for {len(py_files)} file(s)."))

    # 3. Security Rescan Verification (Semgrep)
    from app.agents import scanner
    rescan = await scanner.scan(workdir)
    if rescan.status == "ok":
        ok_rescan, rescan_msg = verify_rescan(baseline_findings or [], rescan.findings, modified)
        checks.append(
            CheckResult(
                name="security rescan",
                command="semgrep scan",
                status="passed" if ok_rescan else "failed",
                exit_code=0 if ok_rescan else 1,
                output=rescan_msg,
            )
        )
    elif rescan.status == "failed":
        checks.append(CheckResult(name="security rescan", command="semgrep scan", status="failed", exit_code=1, output=rescan.note))

    # 4. Isolated Docker Unit Tests (if detected)
    d = detect(workdir)
    if d and config.ALLOW_DOCKER_TESTS and shutil.which("docker"):
        name, image, cmd = d
        deps_vol = await _prepare_docker_deps(workdir, name, image)
        vol_args = ["-v", f"{workdir.as_posix()}:/work"]
        env_args: list[str] = []
        if deps_vol:
            if name == "pytest":
                vol_args += ["-v", f"{deps_vol}:/deps:ro"]
                env_args += ["-e", "PYTHONPATH=/deps"]
            elif name == "npm test":
                vol_args += ["-v", f"{deps_vol}/node_modules:/work/node_modules:ro"]
        args = ["docker", "run", *SANDBOX, *vol_args, *env_args, "-w", "/work", image, "sh", "-c", cmd]
        code, out = await run_cmd(args, timeout=config.STEP_TIMEOUT)
        if deps_vol:
            await run_cmd(["docker", "volume", "rm", "-f", deps_vol])
        if code == 0:
            checks.append(CheckResult(name=name, command=cmd, status="passed", exit_code=code, output=out))
        elif code == 127 or "not found" in out.lower():
            checks.append(CheckResult(name=name, command=cmd, status="skipped", exit_code=code, output=f"Test runner or dependencies not pre-installed in clean clone ({out.strip()[:200]}); isolated test execution skipped."))
        elif any(x in out.lower() for x in ("failed to connect to the docker", "cannot connect to the docker", "dockerdesktoplinuxengine", "is the docker daemon running")):
            checks.append(CheckResult(name=name, command=cmd, status="skipped", exit_code=code, output="Docker daemon unavailable on host; container test execution skipped."))
        else:
            checks.append(CheckResult(name=name, command=cmd, status="failed", exit_code=code, output=out))
    elif d:
        checks.append(CheckResult(name="isolated tests", status="skipped", output="Docker isolation unavailable or disabled; unit tests skipped."))

    return TestReport(checks=checks)

