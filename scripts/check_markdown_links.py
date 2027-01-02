"""Validate relative Markdown links across tracked files (zero external deps)."""

from __future__ import annotations

import posixpath
import re
import subprocess
import sys
from pathlib import Path

_LINK_RE = re.compile(r"\[[^\]]+\]\(([^)#]+)(?:#[^)]*)?\)")
_FENCE_RE = re.compile(r"^\s*(?:```|~~~)")


def find_broken_links(repo_dir: Path, rel_paths: list[str]) -> list[tuple[str, int, str, str]]:
    """Return ``(file, line_no, raw_target, resolved_path)`` for broken relative links."""
    broken: list[tuple[str, int, str, str]] = []
    for rel in rel_paths:
        md_path = repo_dir / rel
        if not md_path.is_file():
            continue
        in_fence = False
        parent = posixpath.dirname(rel)
        for line_no, line in enumerate(md_path.read_text(encoding="utf-8").splitlines(), start=1):
            if _FENCE_RE.match(line):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            for match in _LINK_RE.finditer(line):
                target = match.group(1).strip()
                if not target or target.startswith(
                    ("http://", "https://", "mailto:", "data:", "/")
                ):
                    continue
                resolved = posixpath.normpath(
                    posixpath.join(parent, target) if parent else target
                )
                if not (repo_dir / resolved).exists():
                    broken.append((rel, line_no, target, resolved))
    return broken


def main() -> int:
    repo_dir = Path.cwd()
    result = subprocess.run(
        ["git", "ls-files", "*.md"],
        check=True,
        capture_output=True,
        text=True,
    )
    rel_paths = [line for line in result.stdout.splitlines() if line.strip()]
    broken = find_broken_links(repo_dir, rel_paths)
    if broken:
        print("Broken relative Markdown links detected:", file=sys.stderr)
        for rel, line_no, target, resolved in broken:
            print(f"::error file={rel},line={line_no}::Broken link '{target}' -> '{resolved}'", file=sys.stderr)
        return 1
    print(f"Markdown link check passed ({len(rel_paths)} files scanned).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
