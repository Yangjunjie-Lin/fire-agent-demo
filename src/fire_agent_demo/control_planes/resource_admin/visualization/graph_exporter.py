from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from fire_agent_demo.control_planes.resource_admin.services.graph_service import GraphService
from fire_agent_demo.control_planes.resource_admin.visualization.html_builder import GRAPH_COLLECTION_SCRIPT, GRAPH_SCRIPT, page


class GraphExporter:
    def __init__(self, database_path: Path | str, *, schema_path: Path | str | None = None):
        self.service = GraphService(database_path); self.schema_path = Path(schema_path) if schema_path else None

    def export_json(self, output: Path | str, **query: Any) -> dict[str, Any]:
        payload = self.service.query(**query); self.validate(payload)
        path = Path(output); path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
        return payload

    def export_html(self, output: Path | str, payload: dict[str, Any]) -> Path:
        bundles = sorted(node["asset_id"] for node in payload["nodes"] if node["type"] == "resource_bundle")
        controls = '<div class="toolbar"><input id="search" placeholder="Search ID/title"><select id="view"><option value="all">All views</option><option value="lineage">Lineage</option><option value="rule-evidence">Rule-Evidence</option><option value="bundle">Bundle</option><option value="review">Review</option><option value="experiment">Experiment</option><option value="quality">Quality</option></select><select id="type"><option value="">All types</option>' + ''.join(f'<option>{item}</option>' for item in sorted({node["type"] for node in payload["nodes"]})) + '</select><select id="layer"><option value="">All layers</option><option>Normative Rule Context</option><option>Knowledge-Evidence Context</option><option>Operational State Context</option></select><select id="status"><option value="">All review states</option>' + ''.join(f'<option>{item}</option>' for item in sorted({str(node.get("review_status")) for node in payload["nodes"] if node.get("review_status")})) + '</select><select id="bundle"><option value="">All bundles</option>' + ''.join(f'<option>{item}</option>' for item in bundles) + '</select><label>Max nodes <input id="max" type="number" min="1" value="' + str(len(payload["nodes"])) + '" style="width:85px"></label><button id="export">Export visible JSON</button></div><svg id="graph"></svg><h2>Node detail / Edges</h2><pre id="detail" class="panel"></pre>'
        path = Path(output); path.parent.mkdir(parents=True, exist_ok=True); path.write_text(page("Resource Graph Explorer", controls, script=GRAPH_SCRIPT, data=payload), encoding="utf-8"); return path

    def export_collection_html(self, output: Path | str, graphs: dict[str, dict[str, Any]]) -> Path:
        if not graphs:
            raise ValueError("at least one graph view is required")
        for payload in graphs.values():
            self.validate(payload)
        first = next(iter(graphs.values()))
        options = "".join(f'<option value="{key}">{key}</option>' for key in graphs)
        statuses = sorted({str(node.get("review_status")) for graph in graphs.values() for node in graph["nodes"] if node.get("review_status")})
        controls = f'<div class="toolbar"><input id="search" placeholder="Search ID/title/details"><select id="view">{options}</select><select id="type"><option value="">All types</option></select><select id="layer"><option value="">All layers</option><option>Normative Rule Context</option><option>Knowledge-Evidence Context</option><option>Operational State Context</option></select><select id="status"><option value="">All review states</option>{"".join(f"<option>{item}</option>" for item in statuses)}</select><label>Max nodes <input id="max" type="number" min="1" value="{len(first["nodes"])}" style="width:85px"></label><button id="export">Export visible JSON</button></div><pre id="summary" class="panel"></pre><svg id="graph"></svg><h2>Node detail / Edges</h2><pre id="detail" class="panel"></pre>'
        path = Path(output)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(page("Resource Graph Explorer", controls, script=GRAPH_COLLECTION_SCRIPT, data={"graphs": graphs}), encoding="utf-8")
        return path

    def validate(self, payload: dict[str, Any]) -> None:
        if self.schema_path and self.schema_path.is_file():
            Draft202012Validator(json.loads(self.schema_path.read_text(encoding="utf-8"))).validate(payload)
