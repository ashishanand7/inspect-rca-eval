"""Small, deterministic provenance helpers."""

from __future__ import annotations

import hashlib
import subprocess
from collections.abc import Iterable
from pathlib import Path

OPENRCA_REPOSITORY = "https://github.com/microsoft/OpenRCA"
OPENRCA_REVISION = "c1bd4af7f635171a1c31cdd567c07d698dff6abc"
PROMPT_VERSION = "rca-agent-v4.3-official-catalog"
SCORER_VERSION = "openrca-compatible-v2"


def sha256_files(paths: Iterable[Path], base: Path | None = None) -> str:
    """Hash file names and bytes in stable order."""

    resolved = sorted((path.resolve() for path in paths), key=str)
    digest = hashlib.sha256()
    for path in resolved:
        name = str(path.relative_to(base.resolve())) if base else path.name
        digest.update(name.encode())
        digest.update(b"\0")
        with path.open("rb") as handle:
            while chunk := handle.read(1024 * 1024):
                digest.update(chunk)
        digest.update(b"\0")
    return digest.hexdigest()


def sha256_file_manifest(paths: Iterable[Path], base: Path) -> str:
    """Hash relative file names and byte sizes without reading a large corpus."""

    resolved = sorted((path.resolve() for path in paths), key=str)
    digest = hashlib.sha256()
    for path in resolved:
        digest.update(str(path.relative_to(base.resolve())).encode())
        digest.update(b"\0")
        digest.update(str(path.stat().st_size).encode())
        digest.update(b"\0")
    return digest.hexdigest()


def combine_sha256(*values: str) -> str:
    """Combine already-computed fingerprints into one stable fingerprint."""

    digest = hashlib.sha256()
    for value in values:
        digest.update(value.encode())
        digest.update(b"\0")
    return digest.hexdigest()


def git_revision(root: Path) -> str:
    """Return the commit, marking changes to runtime-relevant project files."""

    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=root,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return "uncommitted"
    status = subprocess.run(
        [
            "git",
            "status",
            "--porcelain",
            "--untracked-files=normal",
            "--",
            "src",
            "configs",
            "pyproject.toml",
            "uv.lock",
        ],
        cwd=root,
        check=False,
        capture_output=True,
        text=True,
    )
    suffix = "-dirty" if status.stdout.strip() else ""
    return f"{result.stdout.strip()}{suffix}"
