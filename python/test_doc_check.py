"""Tests for doc_check.py, run in throwaway git repos."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("doc_check.py")


def run(repo: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-I", str(SCRIPT)], cwd=repo, capture_output=True, text=True, check=False)


class DocCheckTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)
        self.write("AGENTS.md", "# AGENTS.md\n\nSee [architecture](docs/architecture.md#layers).\n")
        self.write("CLAUDE.md", "@AGENTS.md\n")
        self.write("docs/architecture.md", "# Architecture\n\n## Layers\n\nApp, then core. [Back](../AGENTS.md)\n")

    def tearDown(self) -> None:
        self.tmp.cleanup()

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


if __name__ == "__main__":
    unittest.main()
