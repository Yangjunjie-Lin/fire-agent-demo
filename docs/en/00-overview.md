# Overview (alias)

> Prefer [`00-project-overview.md`](00-project-overview.md). Chinese: [`../zh-CN/00-项目概览.md`](../zh-CN/00-项目概览.md).

Fire Emergency Agent Demo is a **Rule-Evidence-State Fusion + Safety-Constrained Agent** research prototype for fire emergency decision support.

This project does not train or fine-tune foundation language models. `real_world_execution_allowed=false`.

## Recommended route

```bash
python scripts/run_scenario.py \
  --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。" \
  --full
```

Admin walkthrough (display only): see [`06-demo-and-presentation-guide.md`](06-demo-and-presentation-guide.md).

Chinese documentation under [`../zh-CN/README.md`](../zh-CN/README.md) is the current canonical research narrative.
