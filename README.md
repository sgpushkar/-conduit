# CONDUIT
**Find the Flaw. Prove the Fix.**

## Problem
Scanners produce findings, not fixes, and AI-generated fixes are often accepted without anyone checking them. CONDUIT runs a vulnerable repository through four agents and only marks a patch verified when an independent review and isolated tests both back it up.

## Architecture
```
GitHub repo -> Scanner -> Coder -> Reviewer -> Tester -> Verified patch
```
The Scanner must finish before the Coder starts, because the Coder needs the findings. Review and testing are separate stages over the same diff.

| Agent | Responsibility |
|---|---|
| Scanner | Clones the repo, runs Semgrep, returns structured findings. Reports `unavailable` if Semgrep is missing. |
| Coder | Asks the configured LLM for a minimal unified diff and checks it with `git apply --check`. |
| Reviewer | Separate LLM call with findings + diff only. Can reject. |
| Tester | Applies the diff and runs pytest or `npm test` in a Docker container with no network. If Docker is unavailable, nothing is executed and the check is `unavailable`. |

States: `queued -> scanning -> patching -> reviewing -> testing -> completed`, with `failed` and `rejected` terminal. Illegal transitions raise errors. A run is `verified` only if the review approved it, at least one check passed, and none failed or were unavailable.

