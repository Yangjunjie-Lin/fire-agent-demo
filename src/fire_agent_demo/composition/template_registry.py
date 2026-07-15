"""Load identifier-driven bilingual deterministic composition templates."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml


SUPPORTED_LANGUAGES = frozenset({"zh-CN", "en"})
TEMPLATE_DIR = Path(__file__).with_name("templates")


@lru_cache(maxsize=2)
def get_template(language: str) -> dict[str, Any]:
    if language not in SUPPORTED_LANGUAGES:
        raise ValueError(f"unsupported output language: {language}")
    payload = yaml.safe_load(
        (TEMPLATE_DIR / f"{language}.yaml").read_text(encoding="utf-8")
    )
    if not isinstance(payload, dict):
        raise ValueError(f"invalid composition template: {language}")
    return payload
