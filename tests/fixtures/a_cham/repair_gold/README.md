# Prompt 8 repair gold

`cases.json` is a hand-authored evaluation plane. Production repair modules do
not import this directory. Cases encode expected mode/result properties, never
candidate plans injected into a solver. Infeasible, timeout, pending and blocked
cases are retained in the denominator.
