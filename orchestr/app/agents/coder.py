import re
from pathlib import Path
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


def apply_search_replace_blocks(workdir: Path, text: str) -> list[Path]:
    """Applies SEARCH/REPLACE blocks to files in workdir with exact and whitespace-tolerant matching."""
    pattern = r"(?:FILE|File):\s*([^\n\r]+)[\r\n]+<<<<<<< SEARCH[\r\n]+([\s\S]*?)[\r\n]+=======[\r\n]+([\s\S]*?)[\r\n]+>>>>>>> REPLACE"
    blocks = re.findall(pattern, text)
    if not blocks:
        return []

    modified: list[Path] = []
    for file_rel, search_block, replace_block in blocks:
        file_rel = file_rel.strip().strip("`").strip("'").strip('"').strip()
        f_path = workdir / file_rel
        if not f_path.is_file():
            candidates = [p for p in workdir.glob(f"**/{Path(file_rel).name}") if p.is_file()]
            if candidates:
                f_path = candidates[0]

        if f_path.is_file():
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


