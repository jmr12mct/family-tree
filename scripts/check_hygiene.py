"""Cross-platform repository hygiene guard for FamilyTree.

Blocks:
1. Banned paths and extensions (.env*, database files, GEDCOM, keys/certs, personal/output dirs).
2. Secret and API-key patterns in text files.
3. Cloud AI SDK dependencies in backend/pyproject.toml or imports in backend/**/*.py.
"""

from __future__ import annotations

import argparse
import ast
import fnmatch
import re
import subprocess
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


@dataclass(frozen=True, slots=True)
class Violation:
    rule: str
    path: str
    detail: str


BANNED_DB_SUFFIXES: tuple[str, ...] = (
    ".db",
    ".db-journal",
    ".db-wal",
    ".db-shm",
)
BANNED_GEDCOM_SUFFIXES: tuple[str, ...] = (".ged", ".gedcom")
BANNED_KEY_SUFFIXES: tuple[str, ...] = (".pem", ".key")
BANNED_TOP_LEVEL_DIRS: frozenset[str] = frozenset({"exports", "backups", "logs"})

SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "SECRET_GOOGLE_API_KEY",
        re.compile(r"\bAIza[0-9A-Za-z_-]{16,}\b"),
    ),
    (
        "SECRET_ANTHROPIC_KEY",
        re.compile(r"(?<![A-Za-z0-9_-])sk-ant-[0-9A-Za-z_-]{16,}(?![A-Za-z0-9_-])"),
    ),
    (
        "SECRET_SK_KEY",
        re.compile(r"(?<![A-Za-z0-9_-])sk-(?!ant-)[A-Za-z0-9_-]{16,}(?![A-Za-z0-9_-])"),
    ),
    (
        "SECRET_GITHUB_TOKEN",
        re.compile(r"\b(?:ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"),
    ),
    (
        "SECRET_AWS_ACCESS_KEY",
        re.compile(r"\bAKIA[0-9A-Z]{16,}\b"),
    ),
    (
        "SECRET_PRIVATE_KEY",
        re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
    ),
)

FORBIDDEN_CLOUD_PACKAGES: frozenset[str] = frozenset(
    {
        "google-genai",
        "google-generativeai",
        "anthropic",
        "openai",
        "boto3",
        "azure-ai",
    }
)
FORBIDDEN_CLOUD_PACKAGE_PREFIXES: tuple[str, ...] = ("azure-ai-",)

FORBIDDEN_CLOUD_MODULES: tuple[str, ...] = (
    "google.genai",
    "google.generativeai",
    "anthropic",
    "openai",
    "boto3",
    "azure.ai",
)

DEP_NAME_SPLIT_RE = re.compile(r"[\s\[=<>!~;@]")


def normalize_rel_path(path: str) -> str:
    """Normalize a relative path to POSIX forward-slash form."""
    norm = path.replace("\\", "/").strip()
    while norm.startswith("./"):
        norm = norm[2:]
    return norm


def resolve_repo_root(explicit_root: str | None) -> Path:
    """Resolve the repository root from --repo-root, git toplevel, or cwd."""
    if explicit_root is not None:
        return Path(explicit_root).resolve()

    proc = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode == 0 and proc.stdout.strip():
        return Path(proc.stdout.strip()).resolve()
    return Path.cwd().resolve()


def list_git_files(repo_root: Path, mode: str) -> list[str]:
    """Return NUL-delimited staged or tracked file paths relative to repo_root."""
    if mode == "staged":
        cmd = [
            "git",
            "-C",
            str(repo_root),
            "diff",
            "--cached",
            "--name-only",
            "--diff-filter=ACMR",
            "-z",
        ]
    elif mode == "tracked":
        cmd = ["git", "-C", str(repo_root), "ls-files", "-z"]
    else:
        raise ValueError(f"Unsupported scan mode: {mode}")

    proc = subprocess.run(cmd, capture_output=True, check=False)
    if proc.returncode != 0:
        stderr = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"git command failed ({' '.join(cmd)}): {stderr}")

    raw_items = proc.stdout.split(b"\x00")
    paths: list[str] = []
    for item in raw_items:
        if not item:
            continue
        decoded = item.decode("utf-8", errors="surrogateescape")
        paths.append(normalize_rel_path(decoded))
    return paths


def check_path_violations(rel_path: str) -> list[Violation]:
    """Check a single relative POSIX path against banned path and extension rules."""
    norm = normalize_rel_path(rel_path)
    posix = PurePosixPath(norm)
    name_lower = posix.name.lower()
    parts_lower = [part.lower() for part in posix.parts]
    violations: list[Violation] = []

    if name_lower == ".env" or (
        name_lower.startswith(".env.") and name_lower != ".env.example"
    ):
        violations.append(
            Violation(
                rule="BANNED_ENV_FILE",
                path=norm,
                detail="Environment files (except .env.example) must never be committed.",
            )
        )

    if name_lower.endswith(BANNED_DB_SUFFIXES) or fnmatch.fnmatch(
        name_lower, "*.sqlite*"
    ):
        violations.append(
            Violation(
                rule="BANNED_DB_FILE",
                path=norm,
                detail="SQLite/database files must never be committed.",
            )
        )

    if name_lower.endswith(BANNED_GEDCOM_SUFFIXES):
        violations.append(
            Violation(
                rule="BANNED_GEDCOM_FILE",
                path=norm,
                detail="GEDCOM files must never be committed.",
            )
        )

    if name_lower.endswith(BANNED_KEY_SUFFIXES):
        violations.append(
            Violation(
                rule="BANNED_KEY_FILE",
                path=norm,
                detail="Private key or certificate files must never be committed.",
            )
        )

    if len(parts_lower) >= 2 and parts_lower[0] == "data":
        if parts_lower[1] == "personal":
            violations.append(
                Violation(
                    rule="BANNED_PERSONAL_DATA_PATH",
                    path=norm,
                    detail="Files under data/personal/ must never be committed.",
                )
            )
        elif parts_lower[1] != "demo":
            violations.append(
                Violation(
                    rule="BANNED_DATA_PATH",
                    path=norm,
                    detail="Only data/demo/ is permitted under data/.",
                )
            )

    if any(part in BANNED_TOP_LEVEL_DIRS for part in parts_lower[:-1]):
        violations.append(
            Violation(
                rule="BANNED_OUTPUT_DIR",
                path=norm,
                detail="Files under exports/, backups/, or logs/ must never be committed.",
            )
        )

    return violations


def check_secret_violations(rel_path: str, content: str) -> list[Violation]:
    """Scan decoded text content for secret/token patterns without echoing the secret."""
    norm = normalize_rel_path(rel_path)
    violations: list[Violation] = []
    for line_no, line in enumerate(content.splitlines(), start=1):
        for rule_name, pattern in SECRET_PATTERNS:
            if pattern.search(line):
                violations.append(
                    Violation(
                        rule=rule_name,
                        path=norm,
                        detail=f"Matched forbidden secret pattern on line {line_no}.",
                    )
                )
    return violations


def _normalize_package_name(spec: str) -> str:
    head = DEP_NAME_SPLIT_RE.split(spec.strip(), maxsplit=1)[0]
    return re.sub(r"[-_.]+", "-", head).lower()


def _is_forbidden_package(pkg_name: str) -> bool:
    if pkg_name in FORBIDDEN_CLOUD_PACKAGES:
        return True
    return pkg_name.startswith(FORBIDDEN_CLOUD_PACKAGE_PREFIXES)


def check_pyproject_cloud_sdks(rel_path: str, content: str) -> list[Violation]:
    """Check backend/pyproject.toml dependencies for cloud AI SDKs."""
    norm = normalize_rel_path(rel_path)
    if norm != "backend/pyproject.toml":
        return []

    try:
        data = tomllib.loads(content)
    except tomllib.TOMLDecodeError as exc:
        return [
            Violation(
                rule="BACKEND_PYPROJECT_PARSE_ERROR",
                path=norm,
                detail=f"Could not parse pyproject.toml: {exc}",
            )
        ]

    dep_specs: list[str] = []
    project = data.get("project")
    if isinstance(project, dict):
        deps = project.get("dependencies")
        if isinstance(deps, list):
            dep_specs.extend(d for d in deps if isinstance(d, str))
        opt_deps = project.get("optional-dependencies")
        if isinstance(opt_deps, dict):
            for group_deps in opt_deps.values():
                if isinstance(group_deps, list):
                    dep_specs.extend(d for d in group_deps if isinstance(d, str))

    dep_groups = data.get("dependency-groups")
    if isinstance(dep_groups, dict):
        for group_deps in dep_groups.values():
            if isinstance(group_deps, list):
                dep_specs.extend(d for d in group_deps if isinstance(d, str))

    poetry_deps = data.get("tool", {}).get("poetry", {}).get("dependencies")
    if isinstance(poetry_deps, dict):
        dep_specs.extend(k for k in poetry_deps.keys() if isinstance(k, str))

    violations: list[Violation] = []
    for spec in dep_specs:
        pkg_name = _normalize_package_name(spec)
        if pkg_name and _is_forbidden_package(pkg_name):
            violations.append(
                Violation(
                    rule="BACKEND_CLOUD_SDK_DEPENDENCY",
                    path=norm,
                    detail=f"Forbidden cloud AI SDK dependency '{pkg_name}' in backend/pyproject.toml.",
                )
            )
    return violations


def _match_forbidden_module(module_name: str) -> str | None:
    for prefix in FORBIDDEN_CLOUD_MODULES:
        if module_name == prefix or module_name.startswith(prefix + "."):
            return prefix
    return None


def check_python_ast_cloud_imports(rel_path: str, content: str) -> list[Violation]:
    """Check Python AST import/from statements inside backend/ for cloud AI SDKs."""
    norm = normalize_rel_path(rel_path)
    if not (norm.startswith("backend/") and norm.endswith(".py")):
        return []

    try:
        tree = ast.parse(content, filename=norm)
    except SyntaxError:
        return []

    violations: list[Violation] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                matched = _match_forbidden_module(alias.name)
                if matched:
                    violations.append(
                        Violation(
                            rule="BACKEND_CLOUD_SDK_IMPORT",
                            path=norm,
                            detail=f"Forbidden cloud AI SDK import '{alias.name}' on line {node.lineno}.",
                        )
                    )
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            base = node.module or ""
            matched_base = _match_forbidden_module(base) if base else None
            if matched_base:
                violations.append(
                    Violation(
                        rule="BACKEND_CLOUD_SDK_IMPORT",
                        path=norm,
                        detail=f"Forbidden cloud AI SDK import from '{base}' on line {node.lineno}.",
                    )
                )
                continue

            for alias in node.names:
                if alias.name == "*":
                    continue
                full_name = f"{base}.{alias.name}" if base else alias.name
                matched_full = _match_forbidden_module(full_name)
                if matched_full:
                    violations.append(
                        Violation(
                            rule="BACKEND_CLOUD_SDK_IMPORT",
                            path=norm,
                            detail=f"Forbidden cloud AI SDK import '{full_name}' on line {node.lineno}.",
                        )
                    )
    return violations


def scan_files(repo_root: Path, rel_paths: list[str]) -> list[Violation]:
    """Run all hygiene checks across the given repo-relative paths."""
    violations: list[Violation] = []
    for rel_path in rel_paths:
        norm = normalize_rel_path(rel_path)
        violations.extend(check_path_violations(norm))

        full_path = repo_root / norm
        if not full_path.is_file():
            continue

        raw_bytes = full_path.read_bytes()
        if b"\x00" in raw_bytes:
            continue

        content = raw_bytes.decode("utf-8", errors="replace")
        violations.extend(check_secret_violations(norm, content))
        violations.extend(check_pyproject_cloud_sdks(norm, content))
        violations.extend(check_python_ast_cloud_imports(norm, content))

    return violations


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Check repository files for PII, secrets, banned artifacts, and backend cloud AI SDKs."
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--staged",
        action="store_true",
        help="Scan staged git files (for pre-commit).",
    )
    mode_group.add_argument(
        "--tracked",
        action="store_true",
        help="Scan tracked git files (for CI; default).",
    )
    parser.add_argument(
        "--repo-root",
        default=None,
        help="Path to the repository root (defaults to git toplevel or current working directory).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    mode = "staged" if args.staged else "tracked"

    try:
        repo_root = resolve_repo_root(args.repo_root)
        files = list_git_files(repo_root, mode)
    except RuntimeError as exc:
        print(f"[HYGIENE ERROR] {exc}", file=sys.stderr)
        return 2

    violations = scan_files(repo_root, files)
    if violations:
        print(
            f"[HYGIENE FAILED] Found {len(violations)} violation(s) ({mode} scan):",
            file=sys.stderr,
        )
        for v in violations:
            print(f"  - [{v.rule}] {v.path}: {v.detail}", file=sys.stderr)
        return 1

    print(f"[HYGIENE OK] Checked {len(files)} {mode} file(s) with 0 violations.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
