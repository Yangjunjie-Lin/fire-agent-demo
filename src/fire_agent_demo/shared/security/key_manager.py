from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from fire_agent_demo.shared.security.crypto_auth import generate_key_pair_pem


KEY_MANAGER_VERSION = "key_manager_v1"
PUBLIC_KEY_REGISTRY_FILENAME = "public_key_registry.json"
DEFAULT_IDENTITIES = ("operator_demo", "fire_agent_system")


def safe_identity_id(identity_id: str) -> str:
    normalized = identity_id.strip()

    if not normalized:
        raise ValueError("identity_id must not be empty")

    if not re.fullmatch(r"[A-Za-z0-9_.-]+", normalized):
        raise ValueError(
            "identity_id may only contain letters, numbers, underscore, dot, or hyphen"
        )

    return normalized


def public_key_fingerprint(public_key_pem: str) -> str:
    return hashlib.sha256(public_key_pem.encode("utf-8")).hexdigest()


def private_key_path(key_dir: str | Path, identity_id: str) -> Path:
    safe_id = safe_identity_id(identity_id)
    return Path(key_dir) / f"{safe_id}_private.pem"


def public_key_path(key_dir: str | Path, identity_id: str) -> Path:
    safe_id = safe_identity_id(identity_id)
    return Path(key_dir) / f"{safe_id}_public.pem"


def registry_path(key_dir: str | Path) -> Path:
    return Path(key_dir) / PUBLIC_KEY_REGISTRY_FILENAME


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def key_pair_exists(key_dir: str | Path, identity_id: str) -> bool:
    return private_key_path(key_dir, identity_id).exists() and public_key_path(
        key_dir, identity_id
    ).exists()


def save_identity_key_pair(
    key_dir: str | Path,
    identity_id: str,
    private_key_pem: str,
    public_key_pem: str,
) -> dict[str, Any]:
    private_path = private_key_path(key_dir, identity_id)
    public_path = public_key_path(key_dir, identity_id)

    write_text(private_path, private_key_pem)
    write_text(public_path, public_key_pem)

    return {
        "identity_id": safe_identity_id(identity_id),
        "private_key_path": str(private_path),
        "public_key_path": str(public_path),
        "public_key_fingerprint": public_key_fingerprint(public_key_pem),
        "private_key_notice": "private key stored locally; do not commit",
    }


def load_identity_key_pair(
    key_dir: str | Path,
    identity_id: str,
) -> dict[str, str]:
    private_path = private_key_path(key_dir, identity_id)
    public_path = public_key_path(key_dir, identity_id)

    if not private_path.exists():
        raise FileNotFoundError(f"Missing private key: {private_path}")

    if not public_path.exists():
        raise FileNotFoundError(f"Missing public key: {public_path}")

    return {
        "identity_id": safe_identity_id(identity_id),
        "private_key_pem": read_text(private_path),
        "public_key_pem": read_text(public_path),
    }


def generate_identity_key_pair(
    key_dir: str | Path,
    identity_id: str,
    *,
    key_size: int = 3072,
    overwrite: bool = False,
) -> dict[str, Any]:
    if key_pair_exists(key_dir, identity_id) and not overwrite:
        loaded = load_identity_key_pair(key_dir, identity_id)

        return {
            "identity_id": safe_identity_id(identity_id),
            "private_key_path": str(private_key_path(key_dir, identity_id)),
            "public_key_path": str(public_key_path(key_dir, identity_id)),
            "public_key_fingerprint": public_key_fingerprint(
                loaded["public_key_pem"]
            ),
            "private_key_notice": "existing private key loaded locally; do not commit",
            "created": False,
        }

    key_pair = generate_key_pair_pem(key_size=key_size)

    info = save_identity_key_pair(
        key_dir=key_dir,
        identity_id=identity_id,
        private_key_pem=key_pair["private_key_pem"],
        public_key_pem=key_pair["public_key_pem"],
    )
    info["created"] = True

    return info


def build_public_key_registry(
    key_dir: str | Path,
    identities: tuple[str, ...] | list[str] = DEFAULT_IDENTITIES,
) -> dict[str, Any]:
    registry: dict[str, Any] = {
        "registry_version": KEY_MANAGER_VERSION,
        "private_keys_included": False,
        "identities": {},
    }

    for identity_id in identities:
        safe_id = safe_identity_id(identity_id)
        public_path = public_key_path(key_dir, safe_id)

        if not public_path.exists():
            raise FileNotFoundError(f"Missing public key: {public_path}")

        public_key_pem = read_text(public_path)

        registry["identities"][safe_id] = {
            "identity_id": safe_id,
            "public_key_path": str(public_path),
            "public_key_pem": public_key_pem,
            "public_key_fingerprint": public_key_fingerprint(public_key_pem),
        }

    write_json(registry_path(key_dir), registry)
    return registry


def load_public_key_registry(key_dir: str | Path) -> dict[str, Any]:
    path = registry_path(key_dir)

    if not path.exists():
        raise FileNotFoundError(f"Missing public key registry: {path}")

    return read_json(path)


def ensure_demo_key_material(
    key_dir: str | Path,
    *,
    identities: tuple[str, ...] | list[str] = DEFAULT_IDENTITIES,
    key_size: int = 3072,
    overwrite: bool = False,
) -> dict[str, Any]:
    key_dir = Path(key_dir)
    key_dir.mkdir(parents=True, exist_ok=True)

    identity_infos = {}

    for identity_id in identities:
        identity_infos[safe_identity_id(identity_id)] = generate_identity_key_pair(
            key_dir=key_dir,
            identity_id=identity_id,
            key_size=key_size,
            overwrite=overwrite,
        )

    registry = build_public_key_registry(
        key_dir=key_dir,
        identities=list(identities),
    )

    return {
        "stage": "key_manager_v1",
        "key_dir": str(key_dir),
        "identities": identity_infos,
        "public_key_registry_path": str(registry_path(key_dir)),
        "public_key_registry": registry,
        "private_key_notice": "private keys are stored locally and must not be committed",
    }


def load_demo_identities(
    key_dir: str | Path,
) -> dict[str, dict[str, str]]:
    return {
        identity_id: load_identity_key_pair(key_dir, identity_id)
        for identity_id in DEFAULT_IDENTITIES
    }


class KeyManager:
    def __init__(self, key_dir: str | Path):
        self.key_dir = Path(key_dir)

    def ensure_demo_keys(
        self,
        *,
        key_size: int = 3072,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        return ensure_demo_key_material(
            self.key_dir,
            key_size=key_size,
            overwrite=overwrite,
        )

    def load_identity(self, identity_id: str) -> dict[str, str]:
        return load_identity_key_pair(self.key_dir, identity_id)

    def load_demo_identities(self) -> dict[str, dict[str, str]]:
        return load_demo_identities(self.key_dir)

    def load_registry(self) -> dict[str, Any]:
        return load_public_key_registry(self.key_dir)