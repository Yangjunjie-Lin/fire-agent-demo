# Third-Party Notices

## Vision adapter and research-only model target

- `AlimTleuliyev/wildfire-detection`, pinned review revision `a44e1ecdb84b06bda145b1c3ad53854046fe14dd`: wrapper code reports MIT. No wrapper source code or model weights are copied into this repository.
- The optional local target checkpoint is `fire_n.pt`, SHA-256 `22364797523398115f67f43ff379c3d80c00dde9b4bc2e92e844bb357ca777e7`. It is not tracked here. Checkpoint redistribution is not verified and remains research-local-only.
- Ultralytics YOLO is reviewed as AGPL-3.0 in its upstream GitHub repository. Installing/running it is optional, explicit, local-only, and requires the user's own license/compliance review.
- PyTorch `.pt` is a pickle-compatible executable supply-chain format. A digest verifies identity but does not make untrusted weights safe; only the pinned local research artifact may be loaded.
- D-Fire (`gaia-solutions-on-demand/DFireDataset`) currently presents a CC0 1.0 LICENSE while disclaiming clearance of underlying-image rights. Retain source attribution and the cited D-Fire paper for any dataset/derived-model use.
- `TalhaKarakoyunlu/Fire-and-Smoke-Detection` and `spacewalk01/yolov5-fire-detection` were audit references only. Their alerting/device/notification code is not used.

See `docs/third_party/vision_model_review.md` for provenance, versions, class mapping, unresolved rights questions, and the no-redistribution decision.
