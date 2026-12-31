"""Tests for doc_check.py, run in throwaway git repos."""

import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import doc_check

SCRIPT = Path(__file__).with_name("doc_check.py")


def run(repo: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-I", str(SCRIPT)], cwd=repo, capture_output=True, text=True, check=False)


class DocCheckTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)
        self.write("AGENTS.md", "# AGENTS.md\n\nSee [architecture](docs/architecture.md#layers).\n")
        self.write("CLAUDE.md", "@AGENTS.md\n")
        self.write("docs/architecture.md", "# Architecture\n\n## Layers\n\nApp, then core. [Back](../AGENTS.md)\n")

    def write(self, rel: str, text: str) -> None:
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        subprocess.run(["git", "add", rel], cwd=self.repo, check=True)

    def test_clean_repo_passes(self) -> None:
        result = run(self.repo)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_dead_relative_link_fails(self) -> None:
        self.write("docs/architecture.md", "# Architecture\n\n## Layers\n\nSee [plan](plans/old-plan.md).\n")
        result = run(self.repo)
        self.assertEqual(result.returncode, 1)
        self.assertIn("docs/architecture.md:5", result.stdout)
        self.assertIn("plans/old-plan.md", result.stdout)

    def test_dead_anchor_fails(self) -> None:
        self.write("AGENTS.md", "# AGENTS.md\n\nSee [layers](docs/architecture.md#boundaries).\n")
        result = run(self.repo)
        self.assertEqual(result.returncode, 1)
        self.assertIn("#boundaries", result.stdout)

    def test_same_file_anchor_and_code_spans(self) -> None:
        self.write("docs/rules.md", "# Rules\n\n[up](#upgrading-lintel)\n\n## Upgrading lintel\n\n`[not](a-link.md)`\n"
                   "```\n[also not](missing.md)\n```\n")
        result = run(self.repo)
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_a_listed_file_that_the_commit_lacks_fails(self) -> None:
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "x"], cwd=self.repo,
                       check=True)
        result = subprocess.run([sys.executable, "-I", str(SCRIPT), "--rev", "HEAD", "--", "docs/gone.md"], cwd=self.repo,
                                capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn("docs/gone.md", result.stdout)

    def test_heading_slugs_match_github(self) -> None:
        self.write("docs/rules.md", "# Rules\n\n[a](#lintel_owner-switch) [b](#snake_case-names) [c](#bold-heading)\n\n"
                   "## `LINTEL_OWNER` switch\n\n## snake_case names\n\n## **Bold** _heading_\n")
        result = run(self.repo)
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_external_links_and_untracked_files_ignored(self) -> None:
        self.write("README.md", "# R\n\n[site](https://example.com/x.md) [mail](mailto:a@example.com)\n")
        (self.repo / "scratch.md").write_text("[dead](nope.md)\n")
        result = run(self.repo)
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_claude_md_must_import_agents_md(self) -> None:
        self.write("CLAUDE.md", "# Project notes\n\nUse uv.\n")
        result = run(self.repo)
        self.assertEqual(result.returncode, 1)
        self.assertIn("CLAUDE.md", result.stdout)
        self.assertIn("@AGENTS.md", result.stdout)

    def test_agents_md_line_budget(self) -> None:
        self.write("AGENTS.md", "# AGENTS.md\n" + "line\n" * 100)
        result = run(self.repo)
        self.assertEqual(result.returncode, 1)
        self.assertIn("AGENTS.md has 101 lines", result.stdout)

    def test_missing_agent_files_are_not_required(self) -> None:
        subprocess.run(["git", "rm", "-q", "--cached", "CLAUDE.md"], cwd=self.repo, check=True)
        (self.repo / "CLAUDE.md").unlink()
        result = run(self.repo)
        self.assertEqual(result.returncode, 0, result.stdout)

    def snapshot(self) -> str:
        tree = subprocess.run(["git", "write-tree"], cwd=self.repo, capture_output=True, text=True, check=True)
        return tree.stdout.strip()

    def changed(self, rev: str, *files: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, "-I", str(SCRIPT), "--rev", rev, *files], cwd=self.repo,
                              capture_output=True, text=True, check=False)

    def test_changed_mode_checks_only_the_given_files(self) -> None:
        self.write("docs/old.md", "[dead](gone.md)\n")
        self.write("docs/new.md", "[ok](architecture.md#layers) [dead](missing.md)\n")
        rev = self.snapshot()
        result = self.changed(rev, "docs/new.md")
        self.assertEqual(result.returncode, 1)
        self.assertIn("docs/new.md:1: link to missing.md: no such file", result.stdout)
        self.assertNotIn("gone.md", result.stdout)
        self.assertEqual(self.changed(rev, "docs/architecture.md").returncode, 0)

    def test_changed_mode_reads_the_commit_not_the_working_tree(self) -> None:
        self.write("docs/new.md", "[soon](later.md) and [anchor](architecture.md#nowhere)\n")
        rev = self.snapshot()
        (self.repo / "docs" / "later.md").write_text("# Later\n")
        result = self.changed(rev, "docs/new.md")
        self.assertIn("link to later.md: no such file", result.stdout)
        self.assertIn("no heading for #nowhere", result.stdout)

    def test_changed_mode_applies_the_agents_budget_and_claude_import(self) -> None:
        self.write("AGENTS.md", "# AGENTS.md\n" + "line\n" * 101)
        self.write("CLAUDE.md", "Read AGENTS.md\n")
        result = self.changed(self.snapshot(), "AGENTS.md", "CLAUDE.md")
        self.assertIn("AGENTS.md has 102 lines", result.stdout)
        self.assertIn("CLAUDE.md must contain only `@AGENTS.md`", result.stdout)

    def test_changed_mode_accepts_a_link_to_the_repo_root(self) -> None:
        self.write("docs/up.md", "[home](..) and [also](../)\n")
        result = self.changed(self.snapshot(), "docs/up.md")
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_changed_mode_fails_closed_on_an_unknown_commit(self) -> None:
        self.assertEqual(self.changed("f" * 40, "AGENTS.md").returncode, 2)



class Pointers(unittest.TestCase):
    def test_every_doc_heading_lintels_code_names_exists_and_says_something(self) -> None:
        """A heading that only says where its text went is kept for released versions: name the new place instead."""
        root = SCRIPT.parents[1]
        found = 0
        for path in [*root.glob("gate/*"), *root.glob("python/*.py")]:
            if path.is_dir() or path.name.startswith("test_"):
                continue
            for doc, anchor in re.findall(r"((?:python/README|docs/gate)\.md)#([a-z][a-z0-9-]*)", path.read_text()):
                with self.subTest(path.name, doc=doc, anchor=anchor):
                    found += 1
                    text = (root / doc).read_text()
                    self.assertIn(anchor, doc_check.anchors(root / doc))
                    heading = next(h for h in re.split(r"^#+ ", text, flags=re.M)[1:]
                                   if doc_check.slug(h.splitlines()[0]) == anchor)
                    self.assertNotRegex(heading, r"\n(Now in|How the gate works, its settings)")
        self.assertGreater(found, 5)


if __name__ == "__main__":
    unittest.main()
