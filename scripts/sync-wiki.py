#!/usr/bin/env python3
"""Cross-platform Git sync for the shared jianxing-wiki repository.

Runs from the separate public skill repo and targets ~/jianxing-wiki (or
JIANXING_KNOWLEDGE_ROOT / --repo). Refuses to sync the skill repo itself.

Maintainer mode (default):
- Refuses to run if the target wiki repo is already mid-rebase/merge or has conflicts.
- Verifies git user.name/user.email, blocks protected admin files (SCHEMA.md,
  .gitignore, skills/, scripts/) unless --allow-protected is passed, checks for
  conflict markers or oversized files before staging, commits valid changes,
  rebases onto origin/main (auto-keeping both sides ONLY for allowed Markdown
  files), and pushes without force.

Read-only mode (--pull-only):
- Fetches origin/main and fast-forwards if clean and behind.
- Never commits, never rebases, never pushes.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL_REPO_ROOT = HERE.parent.resolve()
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

_RESOLVE_SPEC = importlib.util.spec_from_file_location(
    "resolve_sync_conflicts", HERE / "resolve-sync-conflicts.py"
)
assert _RESOLVE_SPEC is not None and _RESOLVE_SPEC.loader is not None
_RESOLVE_MOD = importlib.util.module_from_spec(_RESOLVE_SPEC)
_RESOLVE_SPEC.loader.exec_module(_RESOLVE_MOD)
resolve_repo_conflicts = _RESOLVE_MOD.resolve_repo_conflicts
unmerged_files = _RESOLVE_MOD.unmerged_files

BRANCH = "main"
REMOTE = "origin"
DEFAULT_MAX_FILE_MB = 15
MAX_REBASE_STEPS = 100
PROTECTED_EXACT = {"SCHEMA.md", ".gitignore"}
PROTECTED_PREFIXES = ("skills/", "scripts/")


def is_protected_path(rel: str) -> bool:
    norm = rel.replace("\\", "/").lstrip("./")
    if norm in PROTECTED_EXACT:
        return True
    return any(norm.startswith(prefix) for prefix in PROTECTED_PREFIXES)


def _git_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    if extra:
        env.update(extra)
    return env


def _run_git(
    repo: Path,
    args: list[str],
    *,
    check: bool = True,
    capture: bool = False,
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[bytes]:
    cmd = ["git", "-c", "core.quotepath=false", *args]
    return subprocess.run(
        cmd,
        cwd=repo,
        env=_git_env(extra_env),
        check=check,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.PIPE if capture else None,
    )


def _git_dir(repo: Path) -> Path:
    res = _run_git(repo, ["rev-parse", "--git-dir"], capture=True)
    raw = res.stdout.decode("utf-8").strip()
    path = Path(raw)
    if not path.is_absolute():
        path = (repo / path).resolve()
    return path


def _in_rebase(git_dir: Path) -> bool:
    return (git_dir / "rebase-merge").exists() or (git_dir / "rebase-apply").exists()


def _in_merge(git_dir: Path) -> bool:
    return (git_dir / "MERGE_HEAD").exists() or (git_dir / "CHERRY_PICK_HEAD").exists()


def _rebase_step_marker(git_dir: Path) -> str:
    for rel in ("rebase-merge/msgnum", "rebase-apply/next"):
        p = git_dir / rel
        if p.is_file():
            try:
                return f"{rel}:{p.read_text(encoding='utf-8').strip()}"
            except OSError:
                pass
    return ""


def _is_ancestor(repo: Path, anc: str, desc: str) -> bool:
    res = _run_git(repo, ["merge-base", "--is-ancestor", anc, desc], check=False)
    return res.returncode == 0


def _status_entries(repo: Path) -> list[tuple[str, str]]:
    """Return [(xy_status, rel_path), ...] using NUL-delimited porcelain output."""
    res = _run_git(repo, ["status", "--porcelain", "-z", "-uall"], capture=True)
    tokens = res.stdout.split(b"\0")
    entries: list[tuple[str, str]] = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        i += 1
        if not tok:
            continue
        decoded = tok.decode("utf-8", errors="surrogateescape")
        if len(decoded) < 4:
            continue
        xy = decoded[:2]
        path = decoded[3:]
        entries.append((xy, path))
        if "R" in xy or "C" in xy:
            i += 1
    return entries


def _has_conflict_markers(path: Path) -> bool:
    try:
        data = path.read_bytes()
    except OSError:
        return False
    if b"\0" in data:
        return False
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    state = 0
    for line in text.splitlines():
        s = line.rstrip("\r\n")
        if state == 0 and (s == "<<<<<<<" or s.startswith("<<<<<<< ")):
            state = 1
        elif state == 1 and s == "=======":
            state = 2
        elif state == 2 and (s == ">>>>>>>" or s.startswith(">>>>>>> ")):
            return True
    return False


def _max_file_bytes() -> int:
    raw = os.environ.get("WIKI_SYNC_MAX_FILE_MB", str(DEFAULT_MAX_FILE_MB)).strip()
    try:
        mb = int(raw)
    except ValueError:
        mb = DEFAULT_MAX_FILE_MB
    return max(0, mb) * 1024 * 1024


def _preflight_working_tree(
    repo: Path, entries: list[tuple[str, str]], *, allow_protected: bool
) -> int:
    """Validate git identity, protected paths, file sizes, and conflict markers."""
    name = _run_git(repo, ["config", "--get", "user.name"], check=False, capture=True)
    email = _run_git(repo, ["config", "--get", "user.email"], check=False, capture=True)
    if name.returncode != 0 or not name.stdout.strip() or email.returncode != 0 or not email.stdout.strip():
        print(
            "WIKI_SYNC_IDENTITY: git user.name and user.email are required before committing.\n"
            'Set them once: git config user.name "你的名字" && git config user.email "you@example.com"',
            file=sys.stderr,
        )
        return 1

    if not allow_protected:
        blocked = [rel for _, rel in entries if is_protected_path(rel)]
        if blocked:
            print(
                "WIKI_SYNC_PROTECTED: refusing to auto-commit admin-protected path(s): "
                + ", ".join(blocked)
                + " (ordinary maintainers only edit wiki content; admins may pass --allow-protected).",
                file=sys.stderr,
            )
            return 6

    limit = _max_file_bytes()
    for xy, rel in entries:
        if xy[0] == "D" or xy[1] == "D":
            continue
        full = repo / rel
        if not full.is_file() or full.is_symlink():
            continue
        if limit > 0:
            size = full.stat().st_size
            if size > limit:
                mb = size / (1024 * 1024)
                limit_mb = limit // (1024 * 1024)
                print(
                    f"WIKI_SYNC_LARGE_FILE: refusing to auto-commit {rel} ({mb:.1f} MiB > {limit_mb} MiB limit). "
                    "Do not put large unapproved videos/dumps into Git.",
                    file=sys.stderr,
                )
                return 5
        if _has_conflict_markers(full):
            print(
                f"WIKI_SYNC_CONFLICT: unresolved conflict markers found in {rel}; refusing to commit.",
                file=sys.stderr,
            )
            return 2
    return 0


def _acquire_lock(git_dir: Path) -> Path | None:
    lockdir = git_dir / "jianxing-wiki-sync.lock"
    try:
        lockdir.mkdir()
    except FileExistsError:
        print(f"WIKI_SYNC: another sync holds the lock ({lockdir})", file=sys.stderr)
        return None
    try:
        (lockdir / "pid").write_text(f"{os.getpid()}\n{int(time.time())}\n", encoding="utf-8")
    except OSError:
        pass
    return lockdir


def _release_lock(lockdir: Path) -> None:
    try:
        pid_file = lockdir / "pid"
        if pid_file.exists():
            pid_file.unlink()
        lockdir.rmdir()
    except OSError:
        pass


def _resolve_repo_root(explicit_repo: str | None) -> Path:
    if explicit_repo:
        return Path(explicit_repo).expanduser().resolve()
    env_root = os.environ.get("JIANXING_KNOWLEDGE_ROOT", "").strip()
    if env_root:
        return Path(env_root).expanduser().resolve()
    return (Path.home() / "jianxing-wiki").resolve()


def _pull_only(repo: Path, remote_ref: str) -> int:
    _run_git(repo, ["fetch", REMOTE, f"+refs/heads/{BRANCH}:refs/remotes/{REMOTE}/{BRANCH}"])

    entries = _status_entries(repo)
    if entries:
        print(
            f"WIKI_SYNC_READONLY_DIRTY: working tree has local changes in {repo}; "
            "read-only pull skipped (do not commit on read-only devices).",
            file=sys.stderr,
        )
        return 4

    if not _is_ancestor(repo, "HEAD", remote_ref):
        print(
            f"WIKI_SYNC_READONLY_DIVERGED: local commits exist in {repo} not on {remote_ref}; "
            "read-only pull refused.",
            file=sys.stderr,
        )
        return 4

    if not _is_ancestor(repo, remote_ref, "HEAD"):
        _run_git(repo, ["merge", "--ff-only", remote_ref])
        print(f"WIKI_SYNC: pulled remote updates into {repo}")
    return 0


def _maintain_sync(
    repo: Path, git_dir: Path, remote_ref: str, *, allow_protected: bool
) -> int:
    entries = _status_entries(repo)
    changed = False

    if entries:
        rc = _preflight_working_tree(repo, entries, allow_protected=allow_protected)
        if rc != 0:
            return rc
        _run_git(repo, ["add", "--all"])
        diff_cached = _run_git(repo, ["diff", "--cached", "--quiet"], check=False)
        if diff_cached.returncode != 0:
            stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
            _run_git(repo, ["commit", "-m", f"docs: auto-sync wiki {stamp}"])
            changed = True

    _run_git(repo, ["fetch", REMOTE, f"+refs/heads/{BRANCH}:refs/remotes/{REMOTE}/{BRANCH}"])

    if not _is_ancestor(repo, remote_ref, "HEAD"):
        rebase_res = _run_git(repo, ["rebase", remote_ref], check=False)
        if rebase_res.returncode != 0:
            steps = 0
            while _in_rebase(git_dir):
                steps += 1
                if steps > MAX_REBASE_STEPS:
                    print(
                        "WIKI_SYNC_ERROR: exceeded max rebase auto-resolution steps; leaving repo for manual review.",
                        file=sys.stderr,
                    )
                    return 2

                prev_marker = _rebase_step_marker(git_dir)
                unmerged = unmerged_files(repo)
                if unmerged:
                    resolve_rc = resolve_repo_conflicts(repo)
                    if resolve_rc != 0:
                        return resolve_rc

                staged_diff = _run_git(repo, ["diff", "--cached", "--quiet"], check=False)
                still_unmerged = unmerged_files(repo)
                if unmerged and not still_unmerged and staged_diff.returncode == 0:
                    cont_res = _run_git(repo, ["rebase", "--skip"], check=False)
                else:
                    cont_res = _run_git(
                        repo,
                        ["-c", "core.editor=true", "rebase", "--continue"],
                        check=False,
                        extra_env={"GIT_EDITOR": "true"},
                    )

                if not _in_rebase(git_dir):
                    if cont_res.returncode != 0:
                        return cont_res.returncode
                    break

                if cont_res.returncode != 0:
                    next_marker = _rebase_step_marker(git_dir)
                    next_unmerged = unmerged_files(repo)
                    if not next_unmerged and next_marker == prev_marker:
                        print(
                            "WIKI_SYNC_ERROR: git rebase --continue made no progress; stopping cleanly.",
                            file=sys.stderr,
                        )
                        return cont_res.returncode or 2

    if _is_ancestor(repo, "HEAD", remote_ref) and not _is_ancestor(repo, remote_ref, "HEAD"):
        _run_git(repo, ["merge", "--ff-only", remote_ref])
        print(f"WIKI_SYNC: pulled remote updates into {repo}")
        return 0

    if not _is_ancestor(repo, "HEAD", remote_ref):
        _run_git(repo, ["push", REMOTE, BRANCH])
        print(f"WIKI_SYNC: pushed local changes to {REMOTE}/{BRANCH}")
    elif changed:
        print("WIKI_SYNC: local commit already present on remote.")

    return 0


def sync_repository(
    repo: Path, *, pull_only: bool = False, allow_protected: bool = False
) -> int:
    resolved = repo.resolve()
    if resolved == SKILL_REPO_ROOT:
        print(
            f"WIKI_SYNC: refusing to sync skill repository {resolved}; target the knowledge base repo instead.",
            file=sys.stderr,
        )
        return 1

    if not (resolved / ".git").exists():
        print(f"WIKI_SYNC: missing repo {resolved}", file=sys.stderr)
        return 1

    git_dir = _git_dir(resolved)
    lockdir = _acquire_lock(git_dir)
    if lockdir is None:
        return 3

    try:
        if _in_rebase(git_dir) or _in_merge(git_dir) or unmerged_files(resolved):
            print(
                f"WIKI_SYNC_CONFLICT: repository in {resolved} has an unfinished rebase/merge or "
                "unresolved conflicts; resolve manually before syncing.",
                file=sys.stderr,
            )
            return 2

        remote_ref = f"{REMOTE}/{BRANCH}"
        if pull_only:
            return _pull_only(resolved, remote_ref)
        return _maintain_sync(resolved, git_dir, remote_ref, allow_protected=allow_protected)
    except subprocess.CalledProcessError as exc:
        print(f"WIKI_SYNC_ERROR: git command failed ({exc.returncode})", file=sys.stderr)
        return exc.returncode or 1
    finally:
        _release_lock(lockdir)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Shared jianxing-wiki Git sync tool")
    parser.add_argument(
        "--pull-only",
        action="store_true",
        help="Read-only sync: fetch and fast-forward only; never commit or push.",
    )
    parser.add_argument(
        "--allow-protected",
        action="store_true",
        help="Admin-only: allow auto-committing protected files (SCHEMA.md, .gitignore, skills/, scripts/).",
    )
    parser.add_argument(
        "--repo",
        default=None,
        help="Optional explicit knowledge base path (defaults to JIANXING_KNOWLEDGE_ROOT or ~/jianxing-wiki).",
    )
    args = parser.parse_args(argv)
    allow_protected = args.allow_protected or os.environ.get("WIKI_SYNC_ALLOW_PROTECTED") == "1"
    repo = _resolve_repo_root(args.repo)
    return sync_repository(repo, pull_only=args.pull_only, allow_protected=allow_protected)


if __name__ == "__main__":
    sys.exit(main())
