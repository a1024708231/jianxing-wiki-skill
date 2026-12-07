#!/usr/bin/env python3
"""Automated tests for jianxing-wiki-skill sync and safe conflict resolution."""
from __future__ import annotations

import importlib.util
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load_module(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


RESOLVE = _load_module("resolve_sync_conflicts", "resolve-sync-conflicts.py")
SYNC = _load_module("sync_wiki", "sync-wiki.py")


def _git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-c", "core.quotepath=false", *args],
        cwd=cwd,
        text=True,
        check=check,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def _init_bare_and_clones(tmp: Path) -> tuple[Path, Path, Path]:
    bare = tmp / "remote.git"
    _git(tmp, "init", "--bare", "-b", "main", str(bare))

    seed = tmp / "seed"
    _git(tmp, "clone", str(bare), str(seed))
    _git(seed, "config", "user.name", "Seed")
    _git(seed, "config", "user.email", "seed@example.com")

    (seed / "SCHEMA.md").write_text("# Schema\n", encoding="utf-8")
    (seed / ".gitignore").write_text(".DS_Store\n", encoding="utf-8")
    (seed / "log.md").write_text("# 操作日志\n\n- init\n", encoding="utf-8")
    (seed / "index.md").write_text("# 索引\n\n- init\n", encoding="utf-8")
    (seed / "notes" / "chat").mkdir(parents=True)
    (seed / "notes" / "chat" / "中文笔记.md").write_text(
        "---\ntitle: 中文笔记\ndate: 2026-12-07\ncategory: chat\n---\n\n初始正文\n",
        encoding="utf-8",
    )
    (seed / "raw" / "live").mkdir(parents=True)
    (seed / "raw" / "live" / "sample.txt").write_text("原始逐字稿\n", encoding="utf-8")
    (seed / "assets" / "video-editing").mkdir(parents=True)
    (seed / "assets" / "video-editing" / "rules.json").write_text(
        '{\n  "max_highlights": 10\n}\n', encoding="utf-8"
    )
    _git(seed, "add", "--all")
    _git(seed, "commit", "-m", "init")
    _git(seed, "push", "-u", "origin", "main")

    alice = tmp / "alice"
    bob = tmp / "bob"
    _git(tmp, "clone", str(bare), str(alice))
    _git(tmp, "clone", str(bare), str(bob))
    for clone, name in ((alice, "Alice"), (bob, "Bob")):
        _git(clone, "config", "user.name", name)
        _git(clone, "config", "user.email", f"{name.lower()}@example.com")
    return bare, alice, bob


class ConflictResolverUnitTests(unittest.TestCase):
    def test_allowed_paths(self) -> None:
        self.assertTrue(RESOLVE.is_allowed_auto_merge_path("log.md"))
        self.assertTrue(RESOLVE.is_allowed_auto_merge_path("index.md"))
        self.assertTrue(RESOLVE.is_allowed_auto_merge_path("notes/chat/a.md"))
        self.assertTrue(RESOLVE.is_allowed_auto_merge_path("notes/video-editing/中文.md"))

        self.assertFalse(RESOLVE.is_allowed_auto_merge_path("SCHEMA.md"))
        self.assertFalse(RESOLVE.is_allowed_auto_merge_path("raw/live/a.md"))
        self.assertFalse(RESOLVE.is_allowed_auto_merge_path("assets/video-editing/rules.json"))
        self.assertFalse(RESOLVE.is_allowed_auto_merge_path("scripts/sync-wiki.py"))
        self.assertFalse(RESOLVE.is_allowed_auto_merge_path("skills/jianxing-knowledge/SKILL.md"))
        self.assertFalse(RESOLVE.is_allowed_auto_merge_path("notes/chat/data.json"))

    def test_frontmatter_conflict_detection(self) -> None:
        conflict_fm = "\n".join(
            [
                "---",
                "<<<<<<< HEAD",
                "title: A",
                "=======",
                "title: B",
                ">>>>>>> branch",
                "date: 2026-12-07",
                "---",
                "body",
            ]
        )
        self.assertTrue(RESOLVE.has_frontmatter_conflict(conflict_fm))

        conflict_top = "\n".join(
            [
                "<<<<<<< HEAD",
                "---",
                "title: A",
                "---",
                "=======",
                "# No frontmatter",
                ">>>>>>> branch",
            ]
        )
        self.assertTrue(RESOLVE.has_frontmatter_conflict(conflict_top))

        conflict_body = "\n".join(
            [
                "---",
                "title: Safe",
                "date: 2026-12-07",
                "---",
                "<<<<<<< HEAD",
                "line A",
                "=======",
                "line B",
                ">>>>>>> branch",
                "---",
            ]
        )
        self.assertFalse(RESOLVE.has_frontmatter_conflict(conflict_body))

    def test_keep_both_diff3_eof_and_setext_heading(self) -> None:
        diff3_text = "\n".join(
            [
                "Title",
                "=======",
                "<<<<<<< HEAD",
                "ours line",
                "||||||| base",
                "old ancestor",
                "=======",
                "theirs line",
                ">>>>>>> other",
            ]
        )
        merged = RESOLVE.keep_both(diff3_text)
        self.assertIn("Title\n=======\n", merged)
        self.assertIn("ours line\n\ntheirs line\n", merged)
        self.assertNotIn("old ancestor", merged)
        self.assertNotIn("|||||||", merged)

    def test_nested_or_unterminated_markers_raise(self) -> None:
        bad = "\n".join(["<<<<<<< HEAD", "a", "<<<<<<< nested", "b", "=======", "c", ">>>>>>> x"])
        with self.assertRaises(ValueError):
            RESOLVE.keep_both(bad)


class SyncIntegrationTests(unittest.TestCase):
    def test_refuses_to_sync_skill_repo_itself(self) -> None:
        self.assertEqual(SYNC.sync_repository(SYNC.SKILL_REPO_ROOT), 1)

    def test_protected_paths_blocked_by_default_and_allowed_for_admin(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            _, _, bob = _init_bare_and_clones(Path(td))
            (bob / "SCHEMA.md").write_text("# Schema updated\n", encoding="utf-8")
            self.assertEqual(SYNC.sync_repository(bob), 6)
            self.assertNotEqual(_git(bob, "status", "--porcelain").stdout.strip(), "")

            (bob / "skills").mkdir()
            (bob / "skills" / "rogue.md").write_text("bad\n", encoding="utf-8")
            self.assertEqual(SYNC.sync_repository(bob), 6)
            (bob / "skills" / "rogue.md").unlink()
            (bob / "skills").rmdir()

            # Admin flag explicitly allows committing SCHEMA.md
            self.assertEqual(SYNC.sync_repository(bob, allow_protected=True), 0)
            self.assertEqual(_git(bob, "status", "--porcelain").stdout.strip(), "")

    def test_allowed_markdown_and_chinese_filename_conflict_auto_resolves(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            _, alice, bob = _init_bare_and_clones(Path(td))
            (alice / "log.md").write_text("# 操作日志\n\n- init\n- alice\n", encoding="utf-8")
            (alice / "notes" / "chat" / "中文笔记.md").write_text(
                "---\ntitle: 中文笔记\ndate: 2026-12-07\ncategory: chat\n---\n\n初始正文\nAlice补充\n",
                encoding="utf-8",
            )
            self.assertEqual(SYNC.sync_repository(alice), 0)

            (bob / "log.md").write_text("# 操作日志\n\n- init\n- bob\n", encoding="utf-8")
            (bob / "notes" / "chat" / "中文笔记.md").write_text(
                "---\ntitle: 中文笔记\ndate: 2026-12-07\ncategory: chat\n---\n\n初始正文\nBob补充\n",
                encoding="utf-8",
            )
            rc = SYNC.sync_repository(bob)
            self.assertEqual(rc, 0)

            log_text = (bob / "log.md").read_text(encoding="utf-8")
            note_text = (bob / "notes" / "chat" / "中文笔记.md").read_text(encoding="utf-8")
            self.assertIn("- alice", log_text)
            self.assertIn("- bob", log_text)
            self.assertIn("Alice补充", note_text)
            self.assertIn("Bob补充", note_text)
            self.assertEqual(_git(bob, "status", "--porcelain").stdout.strip(), "")

    def test_identical_conflict_skips_empty_commit_without_infinite_loop(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            _, alice, bob = _init_bare_and_clones(Path(td))
            same = "# 操作日志\n\n- init\n- same line\n"
            (alice / "log.md").write_text(same, encoding="utf-8")
            self.assertEqual(SYNC.sync_repository(alice), 0)

            (bob / "log.md").write_text(same, encoding="utf-8")
            rc = SYNC.sync_repository(bob)
            self.assertEqual(rc, 0)
            self.assertFalse((bob / ".git" / "rebase-merge").exists())
            self.assertEqual(_git(bob, "status", "--porcelain").stdout.strip(), "")

    def test_json_raw_and_frontmatter_conflicts_stop_and_second_run_refuses_dirty_rebase(self) -> None:
        for rel, alice_val, bob_val in (
            (
                "assets/video-editing/rules.json",
                '{\n  "max_highlights": 12\n}\n',
                '{\n  "max_highlights": 18\n}\n',
            ),
            ("raw/live/sample.txt", "原始逐字稿A\n", "原始逐字稿B\n"),
            (
                "notes/chat/中文笔记.md",
                "---\ntitle: 标题A\ndate: 2026-12-07\ncategory: chat\n---\n\n初始正文\n",
                "---\ntitle: 标题B\ndate: 2026-12-07\ncategory: chat\n---\n\n初始正文\n",
            ),
        ):
            with tempfile.TemporaryDirectory() as td:
                _, alice, bob = _init_bare_and_clones(Path(td))
                (alice / rel).write_text(alice_val, encoding="utf-8")
                self.assertEqual(SYNC.sync_repository(alice), 0)

                (bob / rel).write_text(bob_val, encoding="utf-8")
                rc = SYNC.sync_repository(bob)
                self.assertEqual(rc, 2, f"expected conflict exit 2 for {rel}")
                self.assertTrue((bob / ".git" / "rebase-merge").exists())

                head_before = _git(bob, "rev-parse", "HEAD").stdout.strip()
                rc2 = SYNC.sync_repository(bob)
                self.assertEqual(rc2, 2)
                head_after = _git(bob, "rev-parse", "HEAD").stdout.strip()
                self.assertEqual(head_before, head_after)
                self.assertIn("<<<<<<<", (bob / rel).read_text(encoding="utf-8"))

    def test_binary_and_delete_modify_conflicts_stop_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            _, alice, bob = _init_bare_and_clones(Path(td))
            (alice / "notes" / "chat" / "中文笔记.md").unlink()
            (alice / "assets" / "video-editing" / "clip.bin").write_bytes(b"\x00\x01\x02\x03")
            self.assertEqual(SYNC.sync_repository(alice), 0)

            (bob / "notes" / "chat" / "中文笔记.md").write_text(
                "---\ntitle: 中文笔记\ndate: 2026-12-07\ncategory: chat\n---\n\nbob edit\n",
                encoding="utf-8",
            )
            (bob / "assets" / "video-editing" / "clip.bin").write_bytes(b"\x00\xff\xfe\xfd")
            self.assertEqual(SYNC.sync_repository(bob), 2)
            self.assertTrue((bob / ".git" / "rebase-merge").exists())
            self.assertEqual(SYNC.sync_repository(bob), 2)

    def test_diff3_style_on_allowed_markdown(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            _, alice, bob = _init_bare_and_clones(Path(td))
            _git(bob, "config", "merge.conflictstyle", "diff3")
            (alice / "index.md").write_text("# 索引\n\n- init\n- alice\n", encoding="utf-8")
            self.assertEqual(SYNC.sync_repository(alice), 0)

            (bob / "index.md").write_text("# 索引\n\n- init\n- bob\n", encoding="utf-8")
            self.assertEqual(SYNC.sync_repository(bob), 0)
            idx = (bob / "index.md").read_text(encoding="utf-8")
            self.assertIn("- alice", idx)
            self.assertIn("- bob", idx)
            self.assertNotIn("|||||||", idx)

    def test_pull_only_readonly_mode(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            _, alice, bob = _init_bare_and_clones(Path(td))
            (alice / "log.md").write_text("# 操作日志\n\n- init\n- remote-add\n", encoding="utf-8")
            self.assertEqual(SYNC.sync_repository(alice), 0)

            self.assertEqual(SYNC.sync_repository(bob, pull_only=True), 0)
            self.assertIn("remote-add", (bob / "log.md").read_text(encoding="utf-8"))

            (bob / "dirty.md").write_text("local", encoding="utf-8")
            self.assertEqual(SYNC.sync_repository(bob, pull_only=True), 4)
            (bob / "dirty.md").unlink()

            (bob / "local.md").write_text("commit", encoding="utf-8")
            _git(bob, "add", "local.md")
            _git(bob, "commit", "-m", "local")
            self.assertEqual(SYNC.sync_repository(bob, pull_only=True), 4)

    def test_preflight_blocks_missing_identity_oversized_file_and_conflict_markers(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            _, _, bob = _init_bare_and_clones(Path(td))

            old_global = os.environ.get("GIT_CONFIG_GLOBAL")
            old_nosys = os.environ.get("GIT_CONFIG_NOSYSTEM")
            os.environ["GIT_CONFIG_GLOBAL"] = os.devnull
            os.environ["GIT_CONFIG_NOSYSTEM"] = "1"
            try:
                _git(bob, "config", "--unset", "user.name")
                (bob / "notes" / "chat" / "new.md").write_text("hi\n", encoding="utf-8")
                self.assertEqual(SYNC.sync_repository(bob), 1)
                self.assertNotEqual(_git(bob, "status", "--porcelain").stdout.strip(), "")
            finally:
                if old_global is None:
                    os.environ.pop("GIT_CONFIG_GLOBAL", None)
                else:
                    os.environ["GIT_CONFIG_GLOBAL"] = old_global
                if old_nosys is None:
                    os.environ.pop("GIT_CONFIG_NOSYSTEM", None)
                else:
                    os.environ["GIT_CONFIG_NOSYSTEM"] = old_nosys
                _git(bob, "config", "user.name", "Bob")

            old_limit = os.environ.get("WIKI_SYNC_MAX_FILE_MB")
            os.environ["WIKI_SYNC_MAX_FILE_MB"] = "1"
            try:
                (bob / "big.bin").write_bytes(b"x" * (2 * 1024 * 1024))
                self.assertEqual(SYNC.sync_repository(bob), 5)
                (bob / "big.bin").unlink()
            finally:
                if old_limit is None:
                    os.environ.pop("WIKI_SYNC_MAX_FILE_MB", None)
                else:
                    os.environ["WIKI_SYNC_MAX_FILE_MB"] = old_limit

            (bob / "notes" / "chat" / "broken.md").write_text(
                "\n".join(["<<<<<<< HEAD", "a", "=======", "b", ">>>>>>> other", ""]),
                encoding="utf-8",
            )
            self.assertEqual(SYNC.sync_repository(bob), 2)
            (bob / "notes" / "chat" / "broken.md").unlink()

            (bob / "notes" / "chat" / "new.md").write_text("Explain <<<<<<< marker\n", encoding="utf-8")
            self.assertEqual(SYNC.sync_repository(bob), 0)

    def test_shell_wrappers_execute_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            _, alice, bob = _init_bare_and_clones(Path(td))
            (alice / "log.md").write_text("# 操作日志\n\n- init\n- sh\n", encoding="utf-8")
            self.assertEqual(SYNC.sync_repository(alice), 0)

            env = os.environ.copy()
            env["JIANXING_KNOWLEDGE_ROOT"] = str(bob)
            res = subprocess.run(
                [str(HERE / "pull-wiki.sh")],
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("- sh", (bob / "log.md").read_text(encoding="utf-8"))

            (bob / "log.md").write_text("# 操作日志\n\n- init\n- sh\n- bob-sh\n", encoding="utf-8")
            res2 = subprocess.run(
                [str(HERE / "sync-wiki.sh")],
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res2.returncode, 0, res2.stderr)
            self.assertIn("- bob-sh", (bob / "log.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
