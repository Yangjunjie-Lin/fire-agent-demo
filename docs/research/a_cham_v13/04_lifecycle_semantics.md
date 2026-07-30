# Commitment Lifecycle Semantics

The Batch 1 transition relation is closed:

| From | To | Allowed |
|---|---|---|
| MUTABLE | BOUND | yes |
| BOUND | CONSUMED | yes |
| BOUND | DISCHARGED | yes |
| CONSUMED | DISCHARGED | yes |
| CONSUMED | MUTABLE or BOUND | no |
| DISCHARGED | MUTABLE, BOUND or CONSUMED | no |
| BOUND | MUTABLE | no |

Binding moves declared mutable proof fields into the bound set. Consumption and discharge require explicit nonempty subsets. No path silently rebinds a consumed field or resurrects a discharged field. Unknown states and all unlisted transitions fail closed.
