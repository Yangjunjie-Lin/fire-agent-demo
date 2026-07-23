# BM25 retrieval root-cause report

## Observed failure

The frozen BM25-v1 checkpoint had 12 predictions but `0/12` retrieval coverage. Every Chinese query received zero BM25 score against both English corpus documents, and the zero-score guard correctly returned an empty set.

## Root cause and repair

The failure was a language-boundary token mismatch, not lost serialization. BM25-v2 uses `deterministic_bilingual_lexical_v2` (NFKC/casefold, Latin tokens, CJK unigrams/bigrams, and a frozen case-agnostic emergency lexical alias table). The corpus is unchanged at `5881144faadec5a4e0b7220a4b11e3b6fc8b7ed9f3da17022731fb896c0a0f50` with `2` documents. Ranking remains pure BM25 (`k1=1.5`, `b=0.75`, `top_k=5`, strict score `> 0.0`); no dense embeddings, RRF, LLM query rewriting, gold access, hardcoded case mapping, or fallback documents are used.

The repaired result is `12/12`. All selected documents have positive lexical overlap, all scores/ranks were independently recomputed, repeated retrieval is deterministic, and the five non-BM25 prediction files are byte-identical to the blocked successor.

## Qualification

Coverage is not evidence of broad relevance: the corpus contains only two short documents. Low-score cases are listed in `retrieval/bm25_retrieval_audit.json` and must remain visible as a negative limitation.
