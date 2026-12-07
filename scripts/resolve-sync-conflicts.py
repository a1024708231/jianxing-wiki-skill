#!/usr/bin/env python3
"""Safely resolve text merge conflicts for append-friendly Markdown files only.

Allows auto-keeping both sides ONLY for:
- log.md
- index.md
- notes/**/*.md (excluding conflicts inside leading YAML frontmatter)

Fails (exit 2) for raw/, assets/, scripts/, skills/, SCHEMA.md, JSON/code/binary
files, delete/modify conflicts, malformed/nested markers, or frontmatter conflicts.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ALLOWED_EXACT = {"log.md", "index.md"}


def is_allowed_auto_merge_path(rel: str) -> bool:
    norm = rel.replace("\\", "/").lstrip("./")
    if norm in ALLOWED_EXACT:
        return True
    return norm.startswith("notes/") and norm.endswith(".md")


def _strip_eol(line: str) -> str:
    return line.rstrip("\r\n")


def _is_marker(line: str, prefix: str) -> bool:
    raw = _strip_eol(line)
    if prefix == "=======":
        return raw == "======="
    return raw == prefix or raw.startswith(prefix + " ")


def has_frontmatter_conflict(text: str) -> bool:
    """Return True if conflict markers overlap leading YAML frontmatter."""
    cleaned = text.lstrip("\ufeff")
    lines = cleaned.splitlines()
    if not lines:
        return False

    first = lines[0].strip()
    if _is_marker(lines[0], "<<<<<<<"):
        for line in lines[1:]:
            stripped = line.strip()
            if stripped == "---" or stripped.startswith(("title:", "date:", "category:")):
                return True
            if _is_marker(line, ">>>>>>>"):
                break
        return False

    if first != "---":
        return False

    for line in lines[1:]:
        if (
            _is_marker(line, "<<<<<<<")
            or _is_marker(line, "|||||||")
            or _is_marker(line, ">>>>>>>")
            or _is_marker(line, "=======")
        ):
            return True
        if line.strip() == "---":
            return False

    return True


def keep_both(text: str) -> str:
    """Resolve standard 2-way and diff3/zdiff3 conflict hunks by keeping both sides."""
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines(keepends=True)

    out: list[str] = []
    state = "normal"
    ours: list[str] = []
    theirs: list[str] = []

    for line in lines:
        if state == "normal":
            if _is_marker(line, "<<<<<<<"):
                state = "ours"
                ours = []
                theirs = []
            elif _is_marker(line, "|||||||") or _is_marker(line, ">>>>>>>"):
                raise ValueError("stray conflict marker")
            else:
                out.append(line)
        elif state == "ours":
            if _is_marker(line, "<<<<<<<") or _is_marker(line, ">>>>>>>"):
                raise ValueError("nested or malformed conflict markers")
            if _is_marker(line, "|||||||"):
                state = "base"
            elif _is_marker(line, "======="):
                state = "theirs"
            else:
                ours.append(line)
        elif state == "base":
            if (
                _is_marker(line, "<<<<<<<")
                or _is_marker(line, "|||||||")
                or _is_marker(line, ">>>>>>>")
            ):
                raise ValueError("malformed diff3 conflict markers")
            if _is_marker(line, "======="):
                state = "theirs"
        elif state == "theirs":
            if (
                _is_marker(line, "<<<<<<<")
                or _is_marker(line, "|||||||")
                or _is_marker(line, "=======")
            ):
                raise ValueError("nested or malformed conflict markers")
            if _is_marker(line, ">>>>>>>"):
                left = "".join(ours).rstrip("\r\n")
                right = "".join(theirs).rstrip("\r\n")
                if left == right:
                    if left:
                        out.append(left + nl)
                elif not left:
                    out.append(right + nl)
                elif not right:
                    out.append(left + nl)
                else:
                    out.append(f"{left}{nl}{nl}{right}{nl}")
                state = "normal"
            else:
                theirs.append(line)

    if state != "normal":
        raise ValueError("unterminated conflict markers")

    return "".join(out)


def unmerged_files(repo: Path | None = None) -> list[str]:
    out = subprocess.check_output(
        ["git", "-c", "core.quotepath=false", "diff", "--name-only", "--diff-filter=U", "-z"],
        cwd=repo,
    )
    return [part.decode("utf-8", errors="surrogateescape") for part in out.split(b"\0") if part]


def binary_paths(repo: Path | None = None) -> set[str]:
    found: set[str] = set()
    raw = subprocess.check_output(
        ["git", "-c", "core.quotepath=false", "diff", "--numstat", "-z"],
        cwd=repo,
    )
    tokens = [part.decode("utf-8", errors="surrogateescape") for part in raw.split(b"\0") if part]
    for token in tokens:
        parts = token.split("\t", 2)
        if len(parts) == 3 and parts[0] == "-" and parts[1] == "-":
            found.add(parts[2])
    return found


def resolve_repo_conflicts(repo: Path | None = None) -> int:
    root = repo or Path.cwd()
    files = unmerged_files(root)
    if not files:
        return 0

    binaries = binary_paths(root)
    failed: list[str] = []
    resolved_paths: list[str] = []

    for rel in files:
        if not is_allowed_auto_merge_path(rel):
            failed.append(rel)
            continue

        path = root / rel
        if rel in binaries or not path.is_file():
            failed.append(rel)
            continue

        data = path.read_bytes()
        if b"\0" in data:
            failed.append(rel)
            continue

        try:
            text = data.decode("utf-8")
            if rel.replace("\\", "/").startswith("notes/") and has_frontmatter_conflict(text):
                failed.append(rel)
                continue
            merged = keep_both(text)
            path.write_text(merged, encoding="utf-8")
        except (UnicodeDecodeError, ValueError):
            failed.append(rel)
            continue

        subprocess.check_call(["git", "add", "--", rel], cwd=root)
        resolved_paths.append(rel)

    if failed:
        if resolved_paths:
            print(
                f"WIKI_SYNC: auto-resolved {len(resolved_paths)} allowed markdown file(s): "
                + ", ".join(resolved_paths)
            )
        print(
            "WIKI_SYNC_CONFLICT: cannot auto-merge (manual resolution required): "
            + ", ".join(failed),
            file=sys.stderr,
        )
        return 2

    print(
        f"WIKI_SYNC: auto-resolved {len(resolved_paths)} allowed markdown conflict(s); "
        "kept both sides (review recommended): " + ", ".join(resolved_paths)
    )
    return 0


def main() -> int:
    return resolve_repo_conflicts(Path.cwd())


if __name__ == "__main__":
    sys.exit(main())
