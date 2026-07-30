# Architecture

```mermaid
flowchart LR
    A["Scenario / Plan / Context"] --> B["ACTAH"]
    B --> C["Sound Invalidation"]
    C --> D["Certificate Revocation"]
    D --> E["Cut / Dominator / Alternatives"]
    E --> F["Four-Mode Selection"]
    F --> G["MARP"]
    G --> H["Selective Re-verification"]
    H --> I["ESCP"]
    I --> J["Safety"]
    J --> K["HITL"]
    K --> L["Final Gate"]
    L --> M["New PlanVersion / Certificate"]
```

`AChamEngine.transition` is the sole orchestration entry. It delegates each stage to the existing canonical service. It does not contain a second dependency compiler, invalidation algorithm, solver, or verifier.

Authority is one-way: Agent Brain may propose catalog-constrained candidates; A-CHAM manages dependency and lifecycle state; ESCP validates plans; Safety decides action safety; HITL supplies scoped confirmation; Final Gate alone authorizes release; Composer may express but never change a verdict.

Every failure returns a structured `FAILED_CLOSED` transition with `release_eligible=false`, no new current plan pointer, and no newly accepted certificate.
