"""Detect overlapping changed files and duplicate code patches across open PRs."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any


def split_diff_by_file(diff_text: str) -> dict[str, str]:
    """Return ``{path: sha256_of_added_removed_lines}`` for a unified git diff."""
    hashes: dict[str, str] = {}
    current_path: str | None = None
    body_lines: list[str] = []

    def _flush() -> None:
        if current_path is None:
            return
        meaningful = [
            line
            for line in body_lines
            if (line.startswith("+") and not line.startswith("+++"))
            or (line.startswith("-") and not line.startswith("---"))
        ]
        if meaningful:
            payload = "\n".join(meaningful).encode("utf-8")
            hashes[current_path] = hashlib.sha256(payload).hexdigest()

    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            _flush()
            parts = line.split(" b/", 1)
            current_path = parts[1].strip() if len(parts) == 2 else None
            body_lines = []
        elif current_path is not None:
            body_lines.append(line)
    _flush()
    return hashes


def find_overlaps_and_duplicates(
    current_pr: int,
    current_files: set[str],
    current_hashes: dict[str, str],
    other_prs: list[dict[str, Any]],
) -> tuple[list[tuple[int, str]], list[tuple[int, str, str]]]:
    """Compare current PR against others; return ``(file_overlaps, duplicate_code_patches)``."""
    overlaps: list[tuple[int, str]] = []
    duplicates: list[tuple[int, str, str]] = []
    for other in other_prs:
        other_num = int(other["number"])
        if other_num == current_pr:
            continue
        other_files = set(other.get("files", []))
        other_hashes: dict[str, str] = other.get("hashes", {})
        for path in sorted(current_files & other_files):
            overlaps.append((other_num, path))
            if (
                not path.endswith(".md")
                and path in current_hashes
                and current_hashes[path] == other_hashes.get(path)
            ):
                duplicates.append((other_num, path, current_hashes[path]))
    return overlaps, duplicates


def _run_gh(args: list[str]) -> str:
    proc = subprocess.run(["gh", *args], capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout


def _append_summary(lines: list[str]) -> None:
    summary_path = os.getenv("GITHUB_STEP_SUMMARY")
    if summary_path:
        with Path(summary_path).open("a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check open PRs for overlaps and duplicate patches.")
    parser.add_argument("--repo", required=True, help="owner/repo")
    parser.add_argument("--pr", required=True, type=int, help="Current PR number")
    parser.add_argument("--limit", type=int, default=50, help="Max open PRs to inspect")
    args = parser.parse_args(argv)

    raw_prs = json.loads(
        _run_gh(
            [
                "pr",
                "list",
                "-R",
                args.repo,
                "--state",
                "open",
                "--limit",
                str(args.limit),
                "--json",
                "number,title,isDraft",
            ]
        )
    )

    current_files_data = json.loads(
        _run_gh(["pr", "view", str(args.pr), "-R", args.repo, "--json", "files"])
    )
    current_files = {str(item["path"]) for item in current_files_data.get("files", [])}
    current_hashes = split_diff_by_file(_run_gh(["pr", "diff", str(args.pr), "-R", args.repo]))

    other_prs: list[dict[str, Any]] = []
    for item in raw_prs:
        num = int(item["number"])
        if num == args.pr:
            continue
        files_data = json.loads(
            _run_gh(["pr", "view", str(num), "-R", args.repo, "--json", "files"])
        )
        other_files = [str(f["path"]) for f in files_data.get("files", [])]
        if not (current_files & set(other_files)):
            other_prs.append({"number": num, "files": other_files, "hashes": {}})
            continue
        other_hashes = split_diff_by_file(_run_gh(["pr", "diff", str(num), "-R", args.repo]))
        other_prs.append({"number": num, "files": other_files, "hashes": other_hashes})

    overlaps, duplicates = find_overlaps_and_duplicates(
        args.pr, current_files, current_hashes, other_prs
    )

    summary = [f"### PR Overlap Check (`#{args.pr}`)"]
    if not overlaps:
        summary.append("No overlapping files or duplicate code patches found across open PRs.")
        _append_summary(summary)
        print("PR overlap check passed: no overlaps found.")
        return 0

    summary.append("")
    summary.append("| Other PR | File | Status |")
    summary.append("| :--- | :--- | :--- |")
    dup_set = {(num, path) for num, path, _ in duplicates}
    for other_num, path in overlaps:
        status = "**DUPLICATE PATCH**" if (other_num, path) in dup_set else "File overlap"
        summary.append(f"| #{other_num} | `{path}` | {status} |")
        level = "error" if (other_num, path) in dup_set else "warning"
        print(f"::{level} file={path}::PR #{args.pr} overlaps with open PR #{other_num} ({status}).")

    _append_summary(summary)
    if duplicates:
        print(
            f"PR #{args.pr} contains {len(duplicates)} byte-identical code patch(es) "
            "matching another open PR. Consolidate before merging.",
            file=sys.stderr,
        )
        return 1
    print(f"PR overlap check completed with {len(overlaps)} overlap warning(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
