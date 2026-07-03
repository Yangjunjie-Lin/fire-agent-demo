# Changelog

## Unreleased

- Consolidated documentation around Prototype Demo v1 / Phase 1-6 Safe Integration Complete and archived superseded Chinese phase notes.
- Added demo-level SQLite dynamic state database for simulated fireground updates.
- Added DB-backed dynamic state query wrappers and `29_demo_dynamic_state_db.py`.
- Connected SQLite-backed dynamic state to the 4C behavior and secure pipeline tools.
- Added `30_demo_db_backed_dynamic_tools.py` for the secure pipeline DB-backed tools path.
- Added DB-backed resource/team state for fire, medical, evacuation, smoke control, search-and-rescue, and incident command resources.
- Exposed LLM Output Safety Checker status, findings, and deterministic fallback in the Streamlit UI.
- Added an unsafe LLM briefing demo for `blocked_by_output_safety`.
- Added selectable Agent Brain mode to the secure pipeline: `rule_based` and `hybrid_llm`.
- Added secure pipeline demo for hybrid LLM Agent Brain v2.
- Added Streamlit controls and diagnostics for Agent Brain mode, LLM status, fallback, and `llm_analysis`.
- Added optional LLM-assisted Briefing through a SiliconFlow / DeepSeek-compatible chat completion API.
- Added Streamlit LLM Briefing tab and deterministic fallback for skipped, failed, or timed-out LLM calls.
- Added `.env.example` for local LLM API configuration.

## 0.1.0 - Secure Pipeline Prototype

- Added secure full pipeline showcase.
- Added bilingual documentation structure.
- Added one-command showcase entry.
- Added root project documents for security, contributing, roadmap, and changelog.
- Documented Crypto Auth v1.1, Audit Layer v1, Key Management v1, and Secure Full Pipeline Orchestrator.
