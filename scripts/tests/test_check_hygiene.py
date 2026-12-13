"""Unit and CLI tests for scripts/check_hygiene.py."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import check_hygiene  # noqa: E402


def _init_git_repo(repo_dir: Path) -> None:
    subprocess.run(["git", "init"], cwd=repo_dir, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=repo_dir,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test User"],
        cwd=repo_dir,
        check=True,
        capture_output=True,
    )


def _git_add(repo_dir: Path, rel_paths: list[str]) -> None:
    subprocess.run(
        ["git", "add", "-f", *rel_paths],
        cwd=repo_dir,
        check=True,
        capture_output=True,
    )


def _git_commit(repo_dir: Path, message: str = "init") -> None:
    subprocess.run(
        ["git", "commit", "-m", message],
        cwd=repo_dir,
        check=True,
        capture_output=True,
    )


class TestPathAndExtensionGuards(unittest.TestCase):
    def test_allows_safe_paths(self) -> None:
        safe_paths = [
            ".env.example",
            "data/demo/sample.json",
            "backend/src/familytree/storage.py",
            "frontend/src/App.tsx",
            "scripts/check_hygiene.py",
        ]
        for rel_path in safe_paths:
            with self.subTest(rel_path=rel_path):
                self.assertEqual(check_hygiene.check_path_violations(rel_path), [])

    def test_blocks_banned_paths_and_extensions(self) -> None:
        banned_cases = [
            (".env", "BANNED_ENV_FILE"),
            (".env.local", "BANNED_ENV_FILE"),
            ("backend/.env.production", "BANNED_ENV_FILE"),
            ("personal.db", "BANNED_DB_FILE"),
            ("personal.db-wal", "BANNED_DB_FILE"),
            ("personal.db-shm", "BANNED_DB_FILE"),
            ("personal.db-journal", "BANNED_DB_FILE"),
            ("family.sqlite", "BANNED_DB_FILE"),
            ("family.sqlite3-wal", "BANNED_DB_FILE"),
            ("tree.ged", "BANNED_GEDCOM_FILE"),
            ("tree.gedcom", "BANNED_GEDCOM_FILE"),
            ("server.pem", "BANNED_KEY_FILE"),
            ("signing.key", "BANNED_KEY_FILE"),
            ("data/personal/x", "BANNED_PERSONAL_DATA_PATH"),
            ("data/scratch/notes.txt", "BANNED_DATA_PATH"),
            ("exports/tree.json", "BANNED_OUTPUT_DIR"),
            ("backups/snap.json", "BANNED_OUTPUT_DIR"),
            ("logs/app.log", "BANNED_OUTPUT_DIR"),
        ]
        for rel_path, expected_rule in banned_cases:
            with self.subTest(rel_path=rel_path):
                violations = check_hygiene.check_path_violations(rel_path)
                rules = {v.rule for v in violations}
                self.assertIn(expected_rule, rules)


class TestSecretPatternGuards(unittest.TestCase):
    def test_detects_synthetic_secrets_without_literal_fixtures(self) -> None:
        # Build synthetic tokens dynamically so this test file itself stays hygiene-clean.
        synthetic_cases = [
            ("SECRET_GOOGLE_API_KEY", "AIza" + "SyDummyKey1234567890abcdef"),
            ("SECRET_ANTHROPIC_KEY", "sk-" + "ant-" + "api03-DummyToken1234567890"),
            ("SECRET_SK_KEY", "sk-" + "proj-" + "DummySecretToken1234567890"),
            ("SECRET_GITHUB_TOKEN", "ghp_" + "DummyGitHubToken1234567890abcd"),
            (
                "SECRET_GITHUB_TOKEN",
                "github_pat_" + "11DUMMYTOKEN0123456789_abcdef",
            ),
            ("SECRET_AWS_ACCESS_KEY", "AKIA" + "IOSFODNN7EXAMPLE"),
            (
                "SECRET_PRIVATE_KEY",
                "-----BEGIN " + "RSA PRIVATE KEY" + "-----",
            ),
        ]
        for expected_rule, token in synthetic_cases:
            with self.subTest(expected_rule=expected_rule):
                content = f'CONFIG_VALUE = "{token}"\n'
                violations = check_hygiene.check_secret_violations(
                    "backend/src/config.py", content
                )
                rules = {v.rule for v in violations}
                self.assertIn(expected_rule, rules)
                # Ensure the violation detail never echoes the secret value.
                for v in violations:
                    self.assertNotIn(token, v.detail)

    def test_allows_clean_code_and_docs(self) -> None:
        content = (
            "FAMILYTREE_HOST=127.0.0.1\n"
            "# Placeholder docs mentioning AIza... or sk-... without real tokens\n"
            "mask-image: none;\n"
        )
        self.assertEqual(
            check_hygiene.check_secret_violations("README.md", content), []
        )


class TestBackendCloudSdkGuards(unittest.TestCase):
    def test_blocks_cloud_sdk_dependencies_in_pyproject(self) -> None:
        for pkg in (
            "google-genai>=1.0.0",
            "google-generativeai==0.8.0",
            "anthropic>=0.40.0",
            "openai>=1.0.0",
            "boto3>=1.35.0",
            "azure-ai-inference>=1.0.0",
        ):
            with self.subTest(pkg=pkg):
                toml_text = (
                    '[project]\nname = "familytree"\nversion = "0.1.0"\n'
                    f'dependencies = ["fastapi>=0.115.0", "{pkg}"]\n'
                )
                violations = check_hygiene.check_pyproject_cloud_sdks(
                    "backend/pyproject.toml", toml_text
                )
                self.assertEqual(len(violations), 1)
                self.assertEqual(violations[0].rule, "BACKEND_CLOUD_SDK_DEPENDENCY")

    def test_allows_local_backend_pyproject(self) -> None:
        toml_text = (
            '[project]\nname = "familytree"\nversion = "0.1.0"\n'
            'dependencies = ["fastapi>=0.115.0", "pydantic>=2.0", "uvicorn>=0.32.0"]\n'
            '[dependency-groups]\ndev = ["pytest>=8.0", "ruff>=0.8", "pyright>=1.1"]\n'
        )
        self.assertEqual(
            check_hygiene.check_pyproject_cloud_sdks(
                "backend/pyproject.toml", toml_text
            ),
            [],
        )

    def test_blocks_cloud_sdk_ast_imports_in_backend(self) -> None:
        bad_snippets = [
            "import google.genai\n",
            "from google import genai\n",
            "import google.generativeai as genai\n",
            "from google.generativeai import GenerativeModel\n",
            "import anthropic\n",
            "from anthropic import Anthropic\n",
            "import openai\n",
            "from openai import OpenAI\n",
            "import boto3\n",
            "import azure.ai.inference\n",
            "from azure import ai\n",
        ]
        for code in bad_snippets:
            with self.subTest(code=code.strip()):
                violations = check_hygiene.check_python_ast_cloud_imports(
                    "backend/src/familytree/bad.py", code
                )
                self.assertGreaterEqual(len(violations), 1)
                self.assertEqual(violations[0].rule, "BACKEND_CLOUD_SDK_IMPORT")

    def test_ignores_comments_and_non_backend_files(self) -> None:
        comment_only = '# Never import openai or google.genai here\nIMPORT_NOTE = "anthropic"\n'
        self.assertEqual(
            check_hygiene.check_python_ast_cloud_imports(
                "backend/src/familytree/clean.py", comment_only
            ),
            [],
        )
        self.assertEqual(
            check_hygiene.check_python_ast_cloud_imports(
                "evals/run_baseline.py", "import openai\nfrom google import genai\n"
            ),
            [],
        )
        evals_toml = (
            '[project]\nname = "familytree-evals"\nversion = "0.1.0"\n'
            'dependencies = ["pydantic>=2.0"]\n'
            '[project.optional-dependencies]\n'
            'baselines = ["google-genai>=3.5.0", "anthropic>=0.45.0"]\n'
        )
        self.assertEqual(
            check_hygiene.check_pyproject_cloud_sdks("evals/pyproject.toml", evals_toml),
            [],
        )


class TestHygieneCli(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="hygiene-test-"))
        _init_git_repo(self.tmp_dir)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_clean_repo_passes_staged_and_tracked(self) -> None:
        (self.tmp_dir / ".env.example").write_text(
            "FAMILYTREE_HOST=127.0.0.1\n", encoding="utf-8"
        )
        demo_dir = self.tmp_dir / "data" / "demo"
        demo_dir.mkdir(parents=True)
        (demo_dir / "sample.json").write_text('{"schemaVersion": 1}\n', encoding="utf-8")

        backend_dir = self.tmp_dir / "backend" / "src" / "familytree"
        backend_dir.mkdir(parents=True)
        (self.tmp_dir / "backend" / "pyproject.toml").write_text(
            '[project]\nname = "familytree"\ndependencies = ["fastapi"]\n',
            encoding="utf-8",
        )
        (backend_dir / "main.py").write_text("from fastapi import FastAPI\n", encoding="utf-8")

        rel_files = [
            ".env.example",
            "data/demo/sample.json",
            "backend/pyproject.toml",
            "backend/src/familytree/main.py",
        ]
        _git_add(self.tmp_dir, rel_files)

        self.assertEqual(
            check_hygiene.main(["--staged", "--repo-root", str(self.tmp_dir)]), 0
        )

        _git_commit(self.tmp_dir, "clean baseline")
        self.assertEqual(
            check_hygiene.main(["--tracked", "--repo-root", str(self.tmp_dir)]), 0
        )

    def test_staged_and_tracked_fail_on_violations(self) -> None:
        (self.tmp_dir / ".env.local").write_text("SECRET=1\n", encoding="utf-8")
        _git_add(self.tmp_dir, [".env.local"])
        self.assertEqual(
            check_hygiene.main(["--staged", "--repo-root", str(self.tmp_dir)]), 1
        )

        _git_commit(self.tmp_dir, "commit forbidden file")
        self.assertEqual(
            check_hygiene.main(["--tracked", "--repo-root", str(self.tmp_dir)]), 1
        )


if __name__ == "__main__":
    unittest.main()
