# Limitations

- The public 12-case split is legacy-converted and its labels have medium confidence with no completed adjudication.
- The main FireAgent resource bundle contains candidate/unreviewed assets; semantic and safety results therefore require publication qualification.
- The external corpus is small (two evidence chunks plus a compact KG), limiting retrieval generalizability.
- Provider pricing is unavailable; reported cost uses a frozen conservative notional rate and is not an invoice.
- Controlled-track semantic output/RAG scores reuse the exact same-run candidate proposal and retrieval scores; downstream structured and safety scores are re-executed through unchanged gates.
