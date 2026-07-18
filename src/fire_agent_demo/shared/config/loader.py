"""Load and resolve FireAgent runtime configuration YAML."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from fire_agent_demo.shared.config.models import RuntimeConfig
from fire_agent_demo.shared.config.validation import validate_runtime_config_dict
from fire_agent_demo.shared.paths import PROJECT_ROOT

DEFAULT_RUNTIME_CONFIG_PATH = PROJECT_ROOT / "configs" / "runtime" / "default_v1.yaml"


def load_runtime_config(path: str | Path | None = None) -> RuntimeConfig:
    """Load, schema-validate, and return a RuntimeConfig.

    When ``path`` is omitted, loads ``configs/runtime/default_v1.yaml``.
    """
    config_path = Path(path) if path is not None else DEFAULT_RUNTIME_CONFIG_PATH
    if not config_path.is_file():
        raise FileNotFoundError(f"runtime config not found: {config_path}")

    loaded: Any = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        raise ValueError(f"runtime config must be a mapping: {config_path}")

    validated = validate_runtime_config_dict(loaded)
    return RuntimeConfig.from_mapping(validated)
