"""Stable content fingerprints for Resource Bundle assets."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Iterable, Mapping


def normalize_relative_path(path: str | Path, *, repo_root: Path | None = None) -> str:
    """Return a forward-slash relative path suitable for cross-platform hashing."""

    text = str(path).replace("\\", "/")
    candidate = Path(text)
    if repo_root is not None:
        root = repo_root.resolve()
        try:
            resolved = candidate if candidate.is_absolute() else (root / candidate)
            text = resolved.resolve().relative_to(root).as_posix()
        except (OSError, ValueError):
            text = candidate.as_posix().lstrip("./")
    else:
        text = candidate.as_posix().lstrip("./")
    return text.replace("\\", "/")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def stable_json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def fingerprint_files(
    files: Mapping[str, Path] | Iterable[tuple[str, Path]],
) -> dict[str, str]:
    """Hash file contents keyed by normalized relative paths (forward slashes)."""

    if isinstance(files, Mapping):
        items = list(files.items())
    else:
        items = list(files)

    normalized: list[tuple[str, Path]] = []
    for relative, path in items:
        key = normalize_relative_path(relative)
        normalized.append((key, Path(path)))

    normalized.sort(key=lambda item: item[0])
    return {relative: sha256_file(path) for relative, path in normalized}


def fingerprint_corpus(file_sha256: Mapping[str, str]) -> str:
    """Stable corpus fingerprint from sorted relative-path -> content SHA map."""

    ordered = {
        key: file_sha256[key]
        for key in sorted(file_sha256.keys(), key=lambda item: item.replace("\\", "/"))
    }
    return sha256_text(stable_json_dumps(ordered))


def fingerprint_resource_bundle(
    *,
    config_payload: Mapping[str, Any],
    file_sha256: Mapping[str, str],
) -> tuple[str, str]:
    """Return (bundle_config_sha256, resource_bundle_sha256)."""

    config_sha = sha256_text(stable_json_dumps(dict(config_payload)))
    files_sha = fingerprint_corpus(file_sha256)
    bundle_sha = sha256_text(
        stable_json_dumps(
            {
                "bundle_config_sha256": config_sha,
                "files": {
                    key: file_sha256[key]
                    for key in sorted(
                        file_sha256.keys(), key=lambda item: item.replace("\\", "/")
                    )
                },
                "files_corpus_sha256": files_sha,
            }
        )
    )
    return config_sha, bundle_sha
