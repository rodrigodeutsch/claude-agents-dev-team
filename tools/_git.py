"""Changed files of the current work against a base revision (committed, staged, unstaged
and untracked), for tools/precheck.py and tools/dod_check.py."""
from __future__ import annotations

import re
import subprocess

REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/~^-]*$")  # no leading "-": never read as an option


def changed_files(base: str) -> list[str]:
    if not REF.match(base or ""):
        raise ValueError(f"invalid base revision {base!r}")
    def git(*args: str) -> list[str]:
        out = subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout
        return [line for line in out.splitlines() if line]
    files = git("diff", "--name-only", "--diff-filter=d", base, "--")
    files += git("ls-files", "--others", "--exclude-standard")
    return sorted(set(files))
