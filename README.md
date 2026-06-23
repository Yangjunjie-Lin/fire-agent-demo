# Fire Emergency Agent Demo

## Goal
Build a small demo for fire emergency intelligent agent, focusing on:
1. Field input
2. Information extraction and structuring
3. Query routing and risk assessment
4. Fire KG / GraphRAG / Dynamic tools retrieval

## Project Structure

This repository follows a data-first project structure.
The current stage focuses on building the data foundation for **4A CAG / Prefix Cache**, **4B Fire KG + GraphRAG**, and **4C Dynamic KG + Tools** before developing the full Agent system.

```text
fire-agent-demo/
│
├── README.md
├── .gitignore
├── requirements.txt
├── .env.example
│
├── docs/
│   ├── 00_project_goal.md
│   ├── 01_4abc_data_plan.md
│   ├── 02_kg_schema.md
│   ├── 03_rule_schema.md
│   ├── 04_tool_schema.md
│   └── weekly_log.md
│
├── data/
│   ├── raw/
│   │   ├── regulations/
│   │   ├── sop/
│   │   ├── cases/
│   │   └── structured_incidents/
│   │
│   ├── interim/
│   │   ├── extracted_text/
│   │   ├── cleaned_chunks/
│   │   ├── entity_candidates/
│   │   ├── relation_candidates/
│   │   └── case_summaries/
│   │
│   ├── processed/
│   │   ├── 4A_cag_rules/
│   │   │   ├── stable_rules.json
│   │   │   ├── safety_constraints.json
│   │   │   ├── sop_templates.json
│   │   │   └── output_templates.json
│   │   │
│   │   ├── 4B_fire_kg_graphrag/
│   │   │   ├── entities.json
│   │   │   ├── relations.json
│   │   │   ├── triples.json
│   │   │   ├── evidence_chunks.json
│   │   │   ├── citation_edges.json
│   │   │   └── kg_metadata.json
│   │   │
│   │   └── 4C_dynamic_tools/
│   │       ├── sensor_demo.json
│   │       ├── building_layout_demo.json
│   │       ├── resource_status_demo.json
│   │       ├── route_status_demo.json
│   │       ├── equipment_status_demo.json
│   │       └── tool_registry.json
│   │
│   ├── indexes/
│   │   ├── vector_index/
│   │   └── graph_index/
│   │
│   └── examples/
│       ├── demo_inputs.json
│       ├── expected_outputs.json
│       └── mall_electrical_fire_scenario.json
│
├── schemas/
│   ├── rule.schema.json
│   ├── entity.schema.json
│   ├── relation.schema.json
│   ├── triple.schema.json
│   ├── evidence_chunk.schema.json
│   ├── dynamic_state.schema.json
│   └── tool.schema.json
│
├── scripts/
│   ├── 01_extract_text.py
│   ├── 02_clean_chunks.py
│   ├── 03_build_stable_rules.py
│   ├── 04_build_kg_entities.py
│   ├── 05_build_kg_triples.py
│   ├── 06_build_evidence_chunks.py
│   ├── 07_build_mock_tools_data.py
│   ├── 08_validate_data.py
│   └── 09_build_indexes.py
│
├── src/
│   └── fire_agent_demo/
│       ├── __init__.py
│       ├── rule_matcher.py
│       ├── kg_loader.py
│       ├── graph_retriever.py
│       ├── tool_runner.py
│       └── demo_runner.py
│
├── tests/
│   ├── test_rules.py
│   ├── test_kg_schema.py
│   ├── test_tools.py
│   └── test_demo_runner.py
│
└── notebooks/
    ├── 01_data_exploration.ipynb
    ├── 02_kg_prototype.ipynb
    └── 03_demo_query_test.ipynb
```

---

## Folder Explanation

### `docs/`

The `docs/` folder stores project design documents and research notes.

| File                   | Purpose                                                                                                |
| ---------------------- | ------------------------------------------------------------------------------------------------------ |
| `00_project_goal.md`   | Describes the overall research goal, current scope, and why the first demo focuses on 4A / 4B / 4C.    |
| `01_4abc_data_plan.md` | Explains which datasets are used for 4A, 4B, and 4C, and which datasets are postponed to later stages. |
| `02_kg_schema.md`      | Defines the Fire KG schema, including entity types, relation types, and example triples.               |
| `03_rule_schema.md`    | Defines the format of stable rules used by 4A CAG / Prefix Cache.                                      |
| `04_tool_schema.md`    | Defines the format of mock tools and dynamic state data used by 4C Dynamic KG + Tools.                 |
| `weekly_log.md`        | Weekly research progress log for meetings and supervision.                                             |

---

### `data/`

The `data/` folder follows a data lifecycle structure:

```text
raw → interim → processed → indexes / examples
```

#### `data/raw/`

Stores original downloaded or collected data.
Raw data should not be manually modified.

| Subfolder               | Purpose                                                                      |
| ----------------------- | ---------------------------------------------------------------------------- |
| `regulations/`          | Raw fire laws, regulations, codes, and official policy documents.            |
| `sop/`                  | Raw emergency response plans, SOPs, CERT documents, and response procedures. |
| `cases/`                | Raw accident investigation reports and fire/emergency case reports.          |
| `structured_incidents/` | Structured incident datasets or small samples, such as NFIRS samples.        |

#### `data/interim/`

Stores intermediate data generated during processing.

| Subfolder              | Purpose                                                                                           |
| ---------------------- | ------------------------------------------------------------------------------------------------- |
| `extracted_text/`      | Plain text extracted from PDF, HTML, DOCX, or other raw sources.                                  |
| `cleaned_chunks/`      | Cleaned and segmented text chunks prepared for evidence retrieval.                                |
| `entity_candidates/`   | Candidate entities extracted from regulations, SOPs, and cases.                                   |
| `relation_candidates/` | Candidate KG relations before final validation.                                                   |
| `case_summaries/`      | Structured summaries of accident reports, including causes, risks, problems, and recommendations. |

#### `data/processed/`

Stores final data assets that can be directly used by the demo system.

##### `data/processed/4A_cag_rules/`

This folder stores stable rules and reusable safety knowledge for **4A CAG / Prefix Cache**.

| File                      | Purpose                                                                                     |
| ------------------------- | ------------------------------------------------------------------------------------------- |
| `stable_rules.json`       | Stable fire safety rules, forbidden actions, SOP summaries, and scenario-based constraints. |
| `safety_constraints.json` | High-priority safety constraints, such as rules requiring human confirmation.               |
| `sop_templates.json`      | Reusable emergency response templates for typical scenarios.                                |
| `output_templates.json`   | Standard output formats for evidence-based responses.                                       |

##### `data/processed/4B_fire_kg_graphrag/`

This folder stores Fire KG and GraphRAG-ready data.

| File                   | Purpose                                                                                                     |
| ---------------------- | ----------------------------------------------------------------------------------------------------------- |
| `entities.json`        | Entity nodes in the Fire KG, such as fire types, hazards, equipment, actions, locations, rules, and cases.  |
| `relations.json`       | Relation schema defining allowed relation types and their valid head/tail entity types.                     |
| `triples.json`         | Knowledge graph triples in the form of head-relation-tail.                                                  |
| `evidence_chunks.json` | Evidence text chunks from regulations, SOPs, and cases for GraphRAG retrieval.                              |
| `citation_edges.json`  | Citation or reference links between evidence chunks, regulations, and cases.                                |
| `kg_metadata.json`     | Metadata of the KG, including version, source list, number of entities, number of triples, and update time. |

##### `data/processed/4C_dynamic_tools/`

This folder stores mock dynamic data and tool definitions for **4C Dynamic KG + Tools**.

| File                         | Purpose                                                                                                   |
| ---------------------------- | --------------------------------------------------------------------------------------------------------- |
| `sensor_demo.json`           | Simulated sensor data, such as temperature, smoke density, CO level, timestamp, and TTL.                  |
| `building_layout_demo.json`  | Simulated building structure, floors, areas, stairs, exits, and fire compartments.                        |
| `resource_status_demo.json`  | Simulated emergency resources, such as teams, fire trucks, SCBA units, and foam units.                    |
| `route_status_demo.json`     | Simulated route status, including blocked routes, available exits, and unknown passages.                  |
| `equipment_status_demo.json` | Simulated fire equipment status, such as extinguishers, hydrants, alarms, and sprinklers.                 |
| `tool_registry.json`         | Registry of available mock tools, including tool name, input schema, output schema, TTL, and data source. |

#### `data/indexes/`

Stores generated retrieval indexes.

| Subfolder       | Purpose                                                        |
| --------------- | -------------------------------------------------------------- |
| `vector_index/` | Vector index for semantic retrieval over evidence chunks.      |
| `graph_index/`  | Graph index or exported graph structure for KG path retrieval. |

Generated indexes should usually not be committed to GitHub because they can be rebuilt from processed data.

#### `data/examples/`

Stores demo inputs and expected outputs.

| File                                 | Purpose                                                                                                    |
| ------------------------------------ | ---------------------------------------------------------------------------------------------------------- |
| `demo_inputs.json`                   | Example emergency scene descriptions for testing.                                                          |
| `expected_outputs.json`              | Expected matched rules, KG paths, tool calls, and risk flags.                                              |
| `mall_electrical_fire_scenario.json` | Main demo scenario: shopping mall electrical fire with smoke, possible trapped people, and blocked routes. |

---

### `schemas/`

The `schemas/` folder defines JSON schemas for data validation.

| File                         | Purpose                                                                              |
| ---------------------------- | ------------------------------------------------------------------------------------ |
| `rule.schema.json`           | Schema for `stable_rules.json`.                                                      |
| `entity.schema.json`         | Schema for `entities.json`.                                                          |
| `relation.schema.json`       | Schema for `relations.json`.                                                         |
| `triple.schema.json`         | Schema for `triples.json`.                                                           |
| `evidence_chunk.schema.json` | Schema for `evidence_chunks.json`.                                                   |
| `dynamic_state.schema.json`  | Schema for dynamic state files, such as sensor, route, resource, and equipment data. |
| `tool.schema.json`           | Schema for `tool_registry.json`.                                                     |

Each important JSON data file should have a corresponding schema to keep the dataset consistent and easy to validate.

---

### `scripts/`

The `scripts/` folder contains data processing scripts.
Scripts are numbered according to the data construction pipeline.

| File                          | Purpose                                                               |
| ----------------------------- | --------------------------------------------------------------------- |
| `01_extract_text.py`          | Extract text from raw PDF, HTML, DOCX, or other source files.         |
| `02_clean_chunks.py`          | Clean and split extracted text into retrieval-ready chunks.           |
| `03_build_stable_rules.py`    | Build 4A stable rules from regulations and SOPs.                      |
| `04_build_kg_entities.py`     | Extract and build KG entities.                                        |
| `05_build_kg_triples.py`      | Build KG triples from validated entities and relations.               |
| `06_build_evidence_chunks.py` | Build GraphRAG evidence chunks with source metadata.                  |
| `07_build_mock_tools_data.py` | Build or update mock dynamic tool data for 4C.                        |
| `08_validate_data.py`         | Validate JSON files against schemas and check cross-file consistency. |
| `09_build_indexes.py`         | Build vector and graph indexes for retrieval.                         |

---

### `src/fire_agent_demo/`

The `src/` folder stores reusable system logic.
Unlike `scripts/`, files here are not one-time data processing scripts. They are modules used by the demo system.

| File                 | Purpose                                                                            |
| -------------------- | ---------------------------------------------------------------------------------- |
| `__init__.py`        | Makes `fire_agent_demo` a Python package.                                          |
| `rule_matcher.py`    | Loads and matches 4A stable rules based on scenario keywords and structured input. |
| `kg_loader.py`       | Loads KG entities, relations, and triples into a graph structure.                  |
| `graph_retriever.py` | Retrieves relevant KG paths and evidence chunks for GraphRAG-style reasoning.      |
| `tool_runner.py`     | Calls mock tools defined in `tool_registry.json` and returns dynamic state data.   |
| `demo_runner.py`     | Runs the minimal 4A / 4B / 4C demo pipeline from an input scenario.                |

---

### `tests/`

The `tests/` folder stores unit tests and data validation tests.

| File                  | Purpose                                                              |
| --------------------- | -------------------------------------------------------------------- |
| `test_rules.py`       | Tests whether 4A stable rules can be correctly matched.              |
| `test_kg_schema.py`   | Tests whether KG entities, relations, and triples follow the schema. |
| `test_tools.py`       | Tests whether 4C mock tools return the expected outputs.             |
| `test_demo_runner.py` | Tests whether the full 4A / 4B / 4C demo pipeline works as expected. |

---

### `notebooks/`

The `notebooks/` folder stores exploratory experiments.

| File                        | Purpose                                                     |
| --------------------------- | ----------------------------------------------------------- |
| `01_data_exploration.ipynb` | Explore raw regulations, SOPs, and accident reports.        |
| `02_kg_prototype.ipynb`     | Prototype the Fire KG structure and visualize small graphs. |
| `03_demo_query_test.ipynb`  | Test example queries before turning them into stable code.  |

Notebook experiments are useful for exploration, but final data processing steps should be moved into `scripts/`.

---

## Current Stage Priority

The current stage does not aim to build the full Agent system or video-based fire recognition.
The priority is to construct clean and callable data assets for 4A / 4B / 4C.

Minimum files to complete first:

```text
data/processed/4A_cag_rules/stable_rules.json
data/processed/4A_cag_rules/safety_constraints.json

data/processed/4B_fire_kg_graphrag/entities.json
data/processed/4B_fire_kg_graphrag/triples.json
data/processed/4B_fire_kg_graphrag/evidence_chunks.json

data/processed/4C_dynamic_tools/sensor_demo.json
data/processed/4C_dynamic_tools/building_layout_demo.json
data/processed/4C_dynamic_tools/resource_status_demo.json
data/processed/4C_dynamic_tools/route_status_demo.json
data/processed/4C_dynamic_tools/tool_registry.json

data/examples/mall_electrical_fire_scenario.json
scripts/08_validate_data.py
src/fire_agent_demo/demo_runner.py
```

Once these files are ready, the project can move to the next stage: implementing the Query Router, GraphRAG retrieval, FastAPI backend, and optional frontend demo.
