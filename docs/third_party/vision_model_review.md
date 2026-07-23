# Fire Vision Model Review

Audit date: 2026-07-23. This record distinguishes wrapper code, framework, checkpoint, and dataset. It does not treat a wrapper's MIT label as a checkpoint or framework license.

## Selected adapter target

| Field | Recorded value |
| --- | --- |
| Candidate | `AlimTleuliyev/wildfire-detection` |
| Wrapper revision | `a44e1ecdb84b06bda145b1c3ad53854046fe14dd` (2023-08-15) |
| Wrapper license | MIT (`LICENSE`; GitHub API reports MIT) |
| Intended local checkpoint | `fire-models/fire_n.pt` |
| Source | repository path at the pinned revision; no runtime download |
| SHA-256 | `22364797523398115f67f43ff379c3d80c00dde9b4bc2e92e844bb357ca777e7` |
| Hash audit time | 2026-07-23T13:59:14Z, temporary download deleted after hashing |
| Format / input | PyTorch `.pt`, YOLOv8 detect, 640x640 |
| Class order | `0: smoke`, `1: fire` from the repository training recipe |
| Dataset | D-Fire; current upstream `gaia-solutions-on-demand/DFireDataset` revision `4bf9c31b18fadcd44d5f0b6d66f82bc56fa5e328` |
| Dataset license | Upstream LICENSE states CC0 1.0, but also disclaims rights clearance for underlying images; cite its paper when used |
| Framework | Ultralytics YOLO; upstream revision `51f2ab4f8f73937196c8dfba8742a2475e5780cb` reviewed on 2026-07-23 reports AGPL-3.0 (or commercial Enterprise terms outside this repository) |
| Redistribution status | **not verified** |
| Policy | `research_local_only=true`, `redistribution_verified=false`; no weight is tracked or downloaded by import/test/CI |

The wrapper README says the model was trained on D-Fire and reports D-Fire test mAP@50 at input 640, but this implementation makes no production or independently reproduced performance claim. The wrapper does not supply a separate checkpoint license or an explicit redistribution grant tied to `fire_n.pt`. The AGPL framework creates a material distribution/network-use review requirement. Accordingly this repository provides only an adapter and manifest tooling, not the checkpoint or a claim that the checkpoint may be put in a public repository.

PyTorch `.pt` checkpoints may invoke pickle-compatible deserialization and therefore are executable supply-chain inputs, not passive data. A SHA-256 match proves identity, not safety. Never load an untrusted checkpoint; obtain it from the recorded source, verify the pinned hash before Ultralytics import/model construction, and use an isolated local research environment. This adapter does not sandbox checkpoint deserialization.

## Secondary candidate

`TalhaKarakoyunlu/Fire-and-Smoke-Detection` was reviewed at `e60aa4e02caf2d59c93117de6773bc86d1370e76` (2024-09-22). The wrapper is MIT and includes an LFS pointer for `optimized150.pt`: the pinned pointer records artifact SHA-256 `cbe5840f952adab362689edc00197a85ec7543841c9db5d91d3a09ace01c5e64` and size 52,026,763 bytes. Metadata was checked at 2026-07-23T15:48:27Z; the 52 MB artifact itself was not downloaded or loaded. The README does not establish the checkpoint's training data, checkpoint-specific license, or redistribution authorization. Its code contains webcam, audio, screenshot, and email-alert logic; none is reused. It remains unselected and local-research-only if independently reviewed later.

## Compatibility-only reference

`spacewalk01/yolov5-fire-detection` was inspected at `0ff3cdfb79a8de6d89650155eec3a6665c2939c8`. It is a fire-only YOLOv5/YOLOv9 compatibility and hard-negative reference, not an integrated backend. Its README explicitly notes red police-light false positives. It does not establish a default reusable checkpoint license for this project.

## Required local manifest

`scripts/vision/prepare_fire_detection_model.py` accepts only a user-supplied local file, verifies an optional expected SHA-256, and writes a `fireagent.vision_model_manifest.v1` JSON record. It never downloads or copies a checkpoint, and it does not auto-accept unknown licensing. A missing file, hash mismatch, or explicitly enabled real backend with no manifest/hash is a hard failure, never a mock fallback.

## Attribution and open questions

Keep the selected wrapper's MIT notice, retain the D-Fire dataset/paper attribution if the data or derived model is evaluated, and seek written clarification from the checkpoint copyright holder and Ultralytics rights holder before public redistribution or deployment. The model is not suitable for safety-critical operational fire detection: threshold scores are not calibrated probabilities, and dataset/domain shift remains material.
