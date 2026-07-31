# ACC × HK CDE BEP Compliance Workflow

This document describes the intended agent workflow for the **BEP compliance MVP**.

## Goals
1. **Read-only** compliance checking for a specific ACC project.
2. Run **4-layer checks** driven by BEP-derived rules:
   - Folder structure (required folder paths under `Project Files`)
   - Naming conformance (file extension attributes)
   - File metadata completeness (item/version extension fields)
   - Model element property presence (AECDM GraphQL)

## Inputs
- `project_name` (ACC project display name)
- BEP rules input:
  - `rules_yaml` directly, or
  - BEP text/file path, from which rules_yaml will be extracted and confirmed.

## Hard constraints
- No mutation: no folder/item/version/model changes.
- No default template: if a layer is absent in rules_yaml, the layer is explicitly marked **not checked**.

## Suggested implementation split
- `scripts/extract_rules_from_bep.py`: BEP → rules_yaml draft (optional)
- `scripts/summarize_bep_compliance.py`: orchestrates 4 layers
- `scripts/check_*` scripts: per-layer checks

## Authentication + project resolution
- Project resolution uses existing `scripts/acc_folders.py resolve-project`.
- Authentication uses existing repo 3LO login scripts (`scripts/aps_auth_3lo.py`) for MVP.
- AECDM GraphQL layer uses the same 3-legged access token.

## Output
- Overall score (0-100) if computed
- Per-layer scores
- Top issues grouped by layer (default top 20)

