#!/usr/bin/env python3
"""Run only the visual context provider; no risk or action decision is made."""

from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path

from fire_agent_demo.runtime.stages.context.vision.provider import (
    load_vision_provider_config,
    run_visual_observation_provider,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Research-only fire image observation")
    parser.add_argument("--image", type=Path, required=True)
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("configs/runtime/stages/vision_provider_v1.yaml"),
    )
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--pretty", action="store_true")
    parser.add_argument(
        "--annotate",
        action="store_true",
        help="Reserved for explicit annotated output; never enabled by default",
    )
    parser.add_argument("--annotated-output", type=Path, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.annotate and args.annotated_output is None:
        print("ERROR: --annotate requires --annotated-output", file=sys.stderr)
        return 2
    try:
        config = load_vision_provider_config(args.config)
        bundle = run_visual_observation_provider(
            [
                {
                    "media_id": args.image.stem,
                    "media_type": "image",
                    "source_type": "local_path",
                    "path": str(args.image),
                }
            ],
            config=config,
        )
    except Exception as exc:  # noqa: BLE001
        print(
            f"ERROR: visual provider failed: {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return 1
    payload = json.dumps(
        bundle,
        ensure_ascii=False,
        indent=2 if args.pretty else None,
        sort_keys=not args.pretty,
    )
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload + "\n", encoding="utf-8")
    else:
        print(payload)
    observation_statuses = {
        str(item.get("status"))
        for item in bundle.get("observations", [])
        if isinstance(item, dict)
    }
    if observation_statuses.intersection(
        {"invalid_input", "timeout", "model_error"}
    ):
        return 1
    if (
        config.enabled
        and config.backend == "ultralytics_yolo"
        and "unavailable" in observation_statuses
    ):
        return 1
    if args.annotate:
        try:
            from PIL import Image, ImageDraw
            from fire_agent_demo.runtime.stages.context.vision.validation import (
                load_image_input,
            )

            image = load_image_input(
                {
                    "media_id": args.image.stem,
                    "media_type": "image",
                    "source_type": "local_path",
                    "path": str(args.image),
                },
                config=config,
                project_root=Path.cwd(),
            )
            rendered = Image.open(io.BytesIO(image.image_bytes)).convert("RGB")
            draw = ImageDraw.Draw(rendered)
            observation = bundle.get("observations", [{}])[0]
            for detection in observation.get("detections", []):
                box = detection["bbox_xyxy_px"]
                draw.rectangle(box, outline="red", width=2)
            args.annotated_output.parent.mkdir(parents=True, exist_ok=True)
            rendered.save(args.annotated_output)
        except Exception as exc:  # noqa: BLE001
            print(
                f"ERROR: annotated output failed: {type(exc).__name__}: {exc}",
                file=sys.stderr,
            )
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
