"""Immutable Resource Bundle cache for experiment runs."""

from __future__ import annotations

from typing import Any

from fire_agent_demo.shared.resources.models import LoadedResourceBundle


class ResourceCache:
    """Holds a preloaded LoadedResourceBundle for the duration of a run."""

    def __init__(self) -> None:
        self._bundle: LoadedResourceBundle | None = None
        self._reload_count = 0
        self._hit_count = 0
        self._miss_count = 0

    @property
    def bundle(self) -> LoadedResourceBundle | None:
        return self._bundle

    def preload(self, bundle: LoadedResourceBundle) -> LoadedResourceBundle:
        if self._bundle is not None:
            self._reload_count += 1
        self._bundle = bundle
        return bundle

    def get(self) -> LoadedResourceBundle:
        if self._bundle is None:
            self._miss_count += 1
            raise RuntimeError("ResourceCache has no preloaded bundle")
        self._hit_count += 1
        return self._bundle

    def clear(self) -> None:
        self._bundle = None

    def metrics(self) -> dict[str, Any]:
        bundle = self._bundle
        load_metrics = dict(bundle.load_metrics) if bundle is not None else {}
        return {
            "resource_load_latency_ms": float(
                load_metrics.get("resource_load_latency_ms", 0.0)
            ),
            "rule_record_count": int(
                load_metrics.get(
                    "rule_record_count",
                    len(bundle.rule_records) if bundle is not None else 0,
                )
            ),
            "evidence_chunk_count": int(
                load_metrics.get(
                    "evidence_chunk_count",
                    len(bundle.evidence_chunks) if bundle is not None else 0,
                )
            ),
            "kg_triple_count": int(
                load_metrics.get(
                    "kg_triple_count",
                    len(bundle.kg_triples) if bundle is not None else 0,
                )
            ),
            "cache_mode": "preloaded_immutable",
            "cache_hit_count": self._hit_count,
            "cache_miss_count": self._miss_count,
            "resource_reload_count": self._reload_count,
            "reload_count": self._reload_count,
        }
