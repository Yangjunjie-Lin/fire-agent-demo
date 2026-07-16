from __future__ import annotations

from pathlib import Path


RESOURCE_ADMIN_GENERATED_ROOTS = (
    "artifacts/resource_admin_v1/reports",
    "outputs/resource_admin",
)


def is_resource_admin_generated_output(
    path: Path,
    *,
    repo_root: Path,
) -> bool:
    """Return whether a path belongs to Resource Admin's generated output tree."""

    root = Path(repo_root).resolve()
    resolved = Path(path).resolve(strict=False)
    for relative_root in RESOURCE_ADMIN_GENERATED_ROOTS:
        generated_root = (root / relative_root).resolve(strict=False)
        try:
            resolved.relative_to(generated_root)
            return True
        except ValueError:
            continue
    return False
