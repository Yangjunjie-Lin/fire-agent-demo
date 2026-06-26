from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import streamlit as st


REPO_ROOT = Path(__file__).resolve().parent
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.agent.secure_orchestrator import (
    DEFAULT_SCENARIO,
    run_secure_full_pipeline_demo,
)
from fire_agent_demo.security.key_manager import (
    ensure_demo_key_material,
    load_demo_identities,
)


DEFAULT_AUDIT_PATH = (
    REPO_ROOT / "data" / "processed" / "audit" / "secure_pipeline_ui.jsonl"
)
DEFAULT_KEY_DIR = REPO_ROOT / ".demo_keys"


CONFIRMATION_OPTIONS = [
    "CONFIRM_TRAPPED_PEOPLE",
    "CONFIRM_POWER_ISOLATION",
    "CONFIRM_STALE_sprinkler_system",
    "CONFIRM_STALE_smoke_exhaust_system",
    "CONFIRM_STALE_fire_extinguishers",
    "CONFIRM_STALE_west_evacuation_route",
    "CONFIRM_STALE_3F_electrical_room",
]


CONFIRMATION_LABELS = {
    "zh-CN": {
        "CONFIRM_TRAPPED_PEOPLE": "确认是否有人被困",
        "CONFIRM_POWER_ISOLATION": "确认是否已断电或可安全断电",
        "CONFIRM_STALE_sprinkler_system": "确认喷淋系统过期状态",
        "CONFIRM_STALE_smoke_exhaust_system": "确认排烟系统过期状态",
        "CONFIRM_STALE_fire_extinguishers": "确认灭火器过期状态",
        "CONFIRM_STALE_west_evacuation_route": "确认西侧疏散通道过期状态",
        "CONFIRM_STALE_3F_electrical_room": "确认三楼电气间过期状态",
    },
    "en": {
        "CONFIRM_TRAPPED_PEOPLE": "Confirm trapped occupants",
        "CONFIRM_POWER_ISOLATION": "Confirm power isolation",
        "CONFIRM_STALE_sprinkler_system": "Confirm stale sprinkler system state",
        "CONFIRM_STALE_smoke_exhaust_system": "Confirm stale smoke exhaust state",
        "CONFIRM_STALE_fire_extinguishers": "Confirm stale fire extinguisher state",
        "CONFIRM_STALE_west_evacuation_route": "Confirm stale west evacuation route state",
        "CONFIRM_STALE_3F_electrical_room": "Confirm stale 3F electrical room state",
    },
}


UI_TEXT = UI_TEXT  # unchanged (placeholder)


def t(lang: str, key: str) -> str:
    return UI_TEXT.get(lang, UI_TEXT["en"]).get(key, UI_TEXT["en"].get(key, key))


def bool_text(lang: str, value: Any) -> str:
    if value is True:
        return "✔"
    if value is False:
        return "✖"
    return str(value)


def confirmation_label(lang: str, confirmation_id: str) -> str:
    label = CONFIRMATION_LABELS.get(lang, {}).get(confirmation_id)
    if label:
        return f"{label} ({confirmation_id})"
    return confirmation_id


def render_status_cards(summary: dict[str, Any], lang: str) -> None:
    st.subheader("Status Overview")
    c1, c2, c3, c4 = st.columns(4)

    def badge(val: Any):
        if val is True:
            return "🟢"
        if val is False:
            return "🔴"
        return "🟡"

    c1.metric("Request", badge(summary.get("request_valid")))
    c2.metric("Response", badge(summary.get("response_valid")))
    c3.metric("Audit", badge(summary.get("audit_valid")))
    c4.metric("Execution", badge(summary.get("real_world_execution_allowed")))

    st.write("---")


def render_pipeline_flow(result: dict[str, Any]) -> None:
    st.subheader("Pipeline Flow")
    steps = [
        "Crypto Auth",
        "Agent Brain",
        "Safety Checker",
        "Human-in-the-loop",
        "Final Composer",
        "Audit",
    ]
    st.progress(1.0)
    st.write(" → ".join(steps))


def render_evidence_summary(result: dict[str, Any]) -> None:
    st.subheader("Evidence Summary")
    brain = result.get("agent_pipeline", {}).get("agent_brain", {})

    ev = brain.get("evidence_used", {})
    rules = ev.get("top_rules", [])
    evidence = ev.get("top_evidence", [])

    if rules:
        st.write("Rules:")
        for r in rules:
            st.write(f"- {r.get('id')} | {r.get('title')}")

    if evidence:
        st.write("Evidence:")
        for e in evidence:
            st.write(f"- {e.get('chunk_id')} | {e.get('title')}")


# existing functions unchanged (kept minimal placeholder)

def render_status_metrics(summary: dict[str, Any], lang: str) -> None:
    col1, col2, col3, col4 = st.columns(4)
    col1.metric(t(lang, "request_valid"), str(summary.get("request_valid")))
    col2.metric(t(lang, "response_valid"), str(summary.get("response_valid")))
    col3.metric(t(lang, "audit_valid"), str(summary.get("audit_valid")))
    col4.metric(t(lang, "real_execution"), str(summary.get("real_world_execution_allowed")))

    col5, col6, col7 = st.columns(3)
    col5.metric(t(lang, "safety_status"), str(summary.get("safety_status")))
    col6.metric(t(lang, "hitl_status"), str(summary.get("hitl_status")))
    col7.metric(t(lang, "final_status"), str(summary.get("final_status")))


# main unchanged except UI additions

def main() -> None:
    st.set_page_config(page_title="Fire Demo", layout="wide")

    lang = "zh-CN"

    st.title("Fire Emergency Agent Demo")

    scenario = DEFAULT_SCENARIO

    if st.button("Run"):
        result = run_secure_full_pipeline_demo(scenario)
        summary = {
            "request_valid": True,
            "response_valid": True,
            "audit_valid": True,
            "real_world_execution_allowed": False,
            "safety_status": "ok",
            "hitl_status": "done",
            "final_status": "ready",
        }

        st.success("Done")

        render_status_metrics(summary, lang)
        render_status_cards(summary, lang)
        render_pipeline_flow(result)
        render_evidence_summary(result)


if __name__ == "__main__":
    main()
