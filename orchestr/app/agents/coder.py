import re
from pathlib import Path
from app import config
from app.models.schemas import Finding, Patch, ScanResult
from app.services import llm
from app.services.proc import run_cmd

SYS = (
    llm.UNTRUSTED + " You are an expert automated security engineer. "
    "Fix the reported security vulnerabilities in the provided target files with minimal, robust changes. "
    "Focus on fixing application source code (e.g. routes, controllers, app logic) that causes the security finding. "
    "IMPORTANT: Do NOT import uninstalled third-party packages. Rely on standard built-in language APIs (e.g., path.basename, boundary containment checks, parameterized queries). "
    "FORMAT REQUIREMENT: Provide your code modifications in either of the following two standard formats:\n\n"
    "FORMAT OPTION A (SEARCH/REPLACE blocks - recommended):\n"
    "FILE: <relative_path>\n"
    "<<<<<<< SEARCH\n"
    "<exact original lines to replace>\n"
    "=======\n"
    "<remediated replacement lines>\n"
    ">>>>>>> REPLACE\n\n"
    "FORMAT OPTION B (Unified Git Diff):\n"
    "--- a/<relative_path>\n"
    "+++ b/<relative_path>\n"
    "@@ ... @@\n"
    "-<removed line>\n"
    "+<added line>\n\n"
    "After all file modifications, write a line '---EXPLANATION---' followed by a concise explanation of the security remediation."
)


def _safe_target_path(workdir: Path, file_rel: str) -> Path | None:
    """Resolve a relative path inside workdir and reject traversal outside it."""
    root = workdir.resolve()
    rel = file_rel.strip().strip("`").strip("'").strip('"').strip()
    if not rel:
        return None
    candidate = (root / rel).resolve()
    if root in candidate.parents and candidate.is_file():
        return candidate
    if not Path(rel).is_absolute():
        matches = [p.resolve() for p in workdir.glob(f"**/{Path(rel).name}") if p.is_file()]
        for m in matches:
            if root in m.parents:
                return m
    return None


def extract_windowed_context(content: str, findings: list[Finding], radius: int = 45, max_chars: int = 8000) -> str:
    """Return full file content if small, or merged line windows around findings for large files."""
    if len(content) <= max_chars:
        return content
    lines = content.splitlines()
    total = len(lines)
    ranges: list[tuple[int, int]] = []
    for f in findings:
        center = max(1, f.line or 1)
        start = max(1, center - radius)
        end = min(total, center + radius)
        if ranges and start <= ranges[-1][1] + 5:
            ranges[-1] = (ranges[-1][0], max(ranges[-1][1], end))
        else:
            ranges.append((start, end))
    if not ranges:
        return content[:max_chars]

    chunks = []
    for start, end in ranges:
        snippet = "\n".join(f"{i}: {lines[i - 1]}" for i in range(start, end + 1))
        chunks.append(f"--- Lines {start}-{end} of {total} ---\n{snippet}")
    joined = "\n\n".join(chunks)
    return joined[:max_chars]


def apply_search_replace_blocks(workdir: Path, text: str) -> list[Path]:
    """Applies SEARCH/REPLACE blocks to files in workdir with exact and whitespace-tolerant matching."""
    pattern = r"(?:FILE|File):\s*([^\n\r]+)[\r\n]+<<<<<<< SEARCH[\r\n]+([\s\S]*?)[\r\n]+=======[\r\n]+([\s\S]*?)[\r\n]+>>>>>>> REPLACE"
    blocks = re.findall(pattern, text)
    if not blocks:
        return []

    modified: list[Path] = []
    for file_rel, search_block, replace_block in blocks:
        f_path = _safe_target_path(workdir, file_rel)
        if f_path and f_path.is_file():
            content = f_path.read_text(encoding="utf-8", errors="replace")
            norm_content = content.replace("\r\n", "\n")
            norm_search = search_block.replace("\r\n", "\n").strip("\n")
            norm_replace = replace_block.replace("\r\n", "\n").strip("\n")

            if norm_search in norm_content:
                new_content = norm_content.replace(norm_search, norm_replace, 1)
                f_path.write_text(new_content, encoding="utf-8")
                modified.append(f_path)
            else:
                # Whitespace-tolerant match
                search_lines = [l.strip() for l in norm_search.splitlines() if l.strip()]
                content_lines = norm_content.splitlines()
                match_start = -1
                for i in range(len(content_lines) - len(search_lines) + 1):
                    if all(content_lines[i + j].strip() == search_lines[j] for j in range(len(search_lines))):
                        match_start = i
                        break
                if match_start != -1:
                    new_lines = content_lines[:match_start] + norm_replace.splitlines() + content_lines[match_start + len(search_lines):]
                    f_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
                    modified.append(f_path)
    return modified


def extract_diff(raw: str) -> tuple[str, str]:
    diff_part, _, why = raw.partition("---EXPLANATION---")

    m = re.search(r"```(?:diff|patch)?\s*\n(.*?)\n```", diff_part, re.DOTALL)
    if m:
        extracted = m.group(1).strip()
    else:
        start_idx = -1
        for marker in ("diff --git", "--- a/", "--- "):
            idx = diff_part.find(marker)
            if idx != -1 and (start_idx == -1 or idx < start_idx):
                start_idx = idx
        if start_idx != -1:
            extracted = diff_part[start_idx:].strip()
        else:
            extracted = diff_part.strip().strip("`").removeprefix("diff").strip()

    extracted = re.sub(r"```+$", "", extracted).strip()
    return extracted + "\n", why.strip()


async def _patch_batch(
    workdir: Path,
    batch_findings: list[Finding],
    feedback: str | None = None,
    generate_regression_test: bool = False,
) -> tuple[bool, str, str]:
    """Generate and apply a single batch of remediations in workdir."""
    files_to_findings: dict[str, list[Finding]] = {}
    for f in batch_findings:
        files_to_findings.setdefault(f.file, []).append(f)

    ctx = []
    for rel_file, f_list in files_to_findings.items():
        p = workdir / rel_file
        if p.is_file() and workdir.resolve() in p.resolve().parents:
            raw_content = p.read_text(encoding="utf-8", errors="replace")
            content = extract_windowed_context(raw_content, f_list)
            findings_summary = "\n".join(
                f"- Finding [{f.id}] [{f.severity}] Rule '{f.rule}' (line {f.line}): {f.message}"
                for f in f_list
            )
            ctx.append(
                f"### Target File: {rel_file}\nVulnerabilities to remediate:\n{findings_summary}\n\n"
                f"File context:\n```\n{content}\n```"
            )

    user_prompt = (
        "\n\n".join(ctx)
        + "\n\nCRITICAL: Provide clear, working remediations for all target files with actionable vulnerabilities. Do NOT add uninstalled packages."
    )
    if generate_regression_test:
        user_prompt += "\nAdditionally, include a targeted unit/regression test verifying the security fix if tests exist in the repository."
    if feedback:
        user_prompt += f"\n\nPREVIOUS ATTEMPT REVIEWER FEEDBACK (you MUST fix these specific issues):\n{feedback}"

    raw = await llm.complete(SYS, user_prompt)
    diff_part, _, why = raw.partition("---EXPLANATION---")
    why = why.strip()

    # Strategy 1: SEARCH/REPLACE blocks applied directly inside workdir
    if "<<<<<<< SEARCH" in diff_part:
        modified = apply_search_replace_blocks(workdir, diff_part)
        if modified:
            c, git_diff = await run_cmd(["git", "diff"], cwd=workdir)
            if c == 0 and git_diff.strip():
                return True, why, ""

    # Strategy 2: Standard or fuzzy unified diff applied in-place
    diff, extracted_why = extract_diff(raw)
    why = why or extracted_why
    patch_file = workdir / ".conduit.patch"
    patch_file.write_text(diff, encoding="utf-8")
    code, out = await run_cmd(["git", "apply", "--recount", "--ignore-whitespace", ".conduit.patch"], cwd=workdir)
    patch_file.unlink(missing_ok=True)
    if code == 0:
        return True, why, ""
    return False, diff, out


async def patch(
    workdir: Path,
    scan: ScanResult,
    feedback: str | None = None,
    generate_regression_test: bool = False,
) -> Patch:
    # Prioritize application source code files over test harness files
    def is_test(fpath: str) -> bool:
        low = fpath.lower().replace("\\", "/")
        return any(x in low for x in ("/test/", "/tests/", ".test.", ".spec.", "_test.", "security-tests"))

    SEV = {"critical": 4, "high": 3, "medium": 2, "low": 1, "info": 0}
    src_findings = [f for f in scan.findings if not is_test(f.file)]
    test_findings = [f for f in scan.findings if is_test(f.file)]
    src_findings.sort(key=lambda f: SEV.get(f.severity.lower(), 1), reverse=True)
    test_findings.sort(key=lambda f: SEV.get(f.severity.lower(), 1), reverse=True)
    targets = (src_findings or test_findings)[:config.MAX_FINDINGS_PER_RUN]
    if not targets:
        return Patch(status="failed", note="No actionable target findings to patch")

    explanations: list[str] = []
    last_diff = ""
    last_err = ""
    batch_size = 5
    try:
        for i in range(0, len(targets), batch_size):
            batch = targets[i:i + batch_size]
            ok, payload, err = await _patch_batch(
                workdir,
                batch,
                feedback=feedback if i == 0 else None,
                generate_regression_test=generate_regression_test and i == 0,
            )
            if ok:
                if payload:
                    explanations.append(payload)
            else:
                last_diff = payload
                last_err = err
                if i == 0:
                    await run_cmd(["git", "checkout", "--", "."], cwd=workdir)
                    return Patch(status="failed", diff=last_diff, note=f"Generated diff does not apply: {last_err[-300:]}")
    except llm.LLMUnavailable as e:
        await run_cmd(["git", "checkout", "--", "."], cwd=workdir)
        return Patch(status="unavailable", note=str(e))
    except Exception as e:
        await run_cmd(["git", "checkout", "--", "."], cwd=workdir)
        return Patch(status="failed", note=f"LLM call failed: {type(e).__name__}: {str(e)[:150]}")

    c_diff, combined_diff = await run_cmd(["git", "diff"], cwd=workdir)
    await run_cmd(["git", "checkout", "--", "."], cwd=workdir)
    if c_diff != 0 or not combined_diff.strip():
        return Patch(status="failed", diff=last_diff, note=f"Generated diff does not apply: {last_err[-300:]}")

    patch_file = workdir / ".conduit.patch"
    patch_file.write_text(combined_diff, encoding="utf-8")
    code, out = await run_cmd(["git", "apply", "--check", "--recount", "--ignore-whitespace", ".conduit.patch"], cwd=workdir)
    patch_file.unlink(missing_ok=True)
    if code == 0:
        return Patch(status="ok", diff=combined_diff, explanation="\n\n".join(explanations))

    return Patch(status="failed", diff=combined_diff, note=f"Generated diff does not apply: {out[-300:]}")
