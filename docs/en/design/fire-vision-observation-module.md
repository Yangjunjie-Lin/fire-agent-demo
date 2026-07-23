# Fire Vision Observation Module

This research-prototype module is a Context Provider, not the Agent Brain. It converts one local image into provenance-bearing `VisualObservationV1` JSON. Deterministic text is a read-only projection of that JSON, never an authority input.

`Image -> deterministic detector -> raw boxes -> normalizer -> validated JSON -> Context Assurance Fusion -> deterministic Risk Assessment`

SAFE-Router routes only from image-media presence. The provider cannot create actions, set risk, override Incident Parsing, change rules, bypass ESCP/Safety/HITL/Final Gate, notify anyone, activate a device, or release user guidance. Agent Brain remains the only LLM-capable stage and sees structured registry observations only, never image bytes or an Ultralytics object.

`no_detection` means no target met the configured threshold and cannot exclude fire. `unavailable`, `invalid_input`, `timeout`, and `model_error` always map to `unknown`; a fire-only backend maps smoke to `unsupported`. Text/visual conflicts are retained as unresolved `text_visual_observation_conflict` records for downstream assurance.

Supported v1 inputs are project-root local paths, bytes, and fixtures. The provider rejects URL/RTSP/camera/background-monitoring inputs and checks MIME/format agreement, extension agreement, size, pixel limits, decompression bombs, corrupted images, path traversal, and symlink escape. It never persists original or annotated images by default.

Detector scores are not calibrated probabilities. Risk Assessment alone consumes thresholded JSON fields using a versioned deterministic contribution and records raw score, configured contribution, and reason. The configuration enforces `real_world_execution_allowed=false`, `allow_persist=false`, no automatic alerting, and no external notification. See [the model review](../../third_party/vision_model_review.md) for the local-only licensing decision.

Known limitations include domain shift across indoor/outdoor, day/night, CCTV, and mobile imagery. Fire false positives can arise from sunsets, sun, red lights, police lights, neon, welding, stoves, candles, warm lights, and red clothing. Smoke is especially confounded by cloud, fog, steam, dust, and normal chimney exhaust. A single frame cannot confirm or rule out an incident.

Evaluation remains split across three planes. Stage-level assurance owns schema validity, bbox/class normalization, failure semantics, provenance, latency, optional precision/recall/F1/mAP@50, and fire/smoke/hard-negative false-positive rates. Internal system evaluation owns `vision_off`, `vision_mock`, and explicitly local `vision_real_local` ablations plus authority-boundary checks. External DeepEval consumes only a frozen validated system-output bundle; detector metrics are never judge metrics. `vision_real_local` is not a paper claim unless data, weights, thresholds, provenance, train/test separation, licensing, and repeated runs are frozen and reviewed.
