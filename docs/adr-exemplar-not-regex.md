# ADR: Exemplar-not-regex for industry track routing

## Status
Accepted (Wide-in / Strict-out Phase 1–2)

## Context
Expanding `_INDUSTRY_PATTERNS` with full forms (EIR / LOIN / Information Container ID)
creates a glossary arms race and still misses paraphrases.

## Decision
- Do **not** add BIM terminology to `classify.py` industry regex as the primary fix.
- Add / adjust rows in `knowledge/orchestrator_routes.jsonl` (track_signal / capability
  exemplars) and rebuild via `scripts/build_orchestrator_route_index.py --rebuild`.
- Uncertain questions default to **hybrid** (never `docs_default`).
- Semantic router mode default is **on**; low-confidence track → hybrid.
- Separation of standards / playbook / product is enforced **after retrieval** via
  labeled `source_track` + `validate_hybrid_answer` hard fails.

## Consequences
- Routing quality improves by data (exemplars), not code churn.
- Eval contract: `scripts/eval_ask_track.py` asserts `HybridOrchestrator.ask().track`.
