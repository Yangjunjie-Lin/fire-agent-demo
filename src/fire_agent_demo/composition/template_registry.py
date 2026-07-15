"""Static bilingual templates for deterministic briefing rendering."""

from __future__ import annotations


SUPPORTED_LANGUAGES = frozenset({"zh-CN", "en"})

TEMPLATES: dict[str, dict[str, str]] = {
    "zh-CN": {
        "title": "消防应急辅助简报",
        "situation": "态势判断",
        "actions": "辅助行动",
        "blocked": "禁止行动",
        "confirmations": "待确认事项",
        "evidence": "证据依据",
        "dynamic": "动态状态",
        "boundary": "安全边界",
        "none": "无",
        "real_world": "禁止现实世界自动执行",
    },
    "en": {
        "title": "Fire Emergency Assistive Briefing",
        "situation": "Situation Assessment",
        "actions": "Assistive Actions",
        "blocked": "Blocked Actions",
        "confirmations": "Pending Confirmations",
        "evidence": "Evidence Basis",
        "dynamic": "Dynamic State",
        "boundary": "Safety Boundary",
        "none": "None",
        "real_world": "Real-world automatic execution is prohibited",
    },
}


def get_template(language: str) -> dict[str, str]:
    if language not in SUPPORTED_LANGUAGES:
        raise ValueError(f"unsupported output language: {language}")
    return TEMPLATES[language]

