---
name: skill-creation-sop
description: >-
  When the user asks to create a new Cursor Skill in this repository, follow
  this SOP: confirm scope, produce a blueprint, run a phase-by-phase MVP until
  success criteria are met, then optimize automation, and finally verify gates,
  tool mapping, and read/write boundaries.
---

# Skill Creation SOP (for this workspace)

## Invocation contract
Use this Skill when the user says something like:
- “创建 skill”
- “把 SOP 变成 skill”
- “请按这个 SOP 创建 skill”

Your job is to ensure every created Skill:
- has explicit gates and safety boundaries
- decomposes work into phases with clear acceptance criteria
- runs an MVP step-by-step until each required phase is verifiably working
- only then improves automation

## Step 0) Confirm minimum required inputs
Ask (or infer) these 3 items:
1. **Scope**: what the Skill does (read-only vs write)
2. **Trigger**: how the user’s request should map to the Skill activation
3. **MVP success criteria**: what “done” means for the first working version

## Step 1) Produce a Skill blueprint (no implementation yet)
Write a blueprint containing:
- Interaction contract: opening behavior + gates + what requires user confirmation
- Workflow phases: each phase’s action, prerequisites, and acceptance criteria
- Tools/commands map: which scripts/tools are called per phase (mark read-only vs write)
- Output contract: exactly what users see (e.g. tree only, no JSON dump)

You must get user confirmation on the blueprint before coding/adding scripts.

## Step 2) Phase-by-phase MVP execution
Implement and run MVP strictly one phase at a time. Typical order:
1. Input/rules stage (collect config and pass the “rules confirmation gate”)
2. Project/hub resolution stage (resolve hub/project and pass “hub/project confirmation gate”)
3. Core read-only capability stage (run first verified check)
4. Second capability stage (add next verified check)
5. Summarize/report stage (compose results to the required output contract)

For each phase, provide a “run proof”:
- command output summary and/or
- dry-run-style preview and/or
- compile/import verification if external calls aren’t feasible yet

Only after all MVP phases succeed, continue.

## Step 3) Automation optimization (after MVP is stable)
Reduce manual gates gradually (still keep safety):
- Convert confirm steps into default auto steps if safe and reproducible
- Keep dry-run/verify for write paths
- Preserve traceability: output should remain explainable and reproducible

## Step 4) Verification and acceptance checklist
Before declaring completion, verify:
1. `SKILL.md` gates are complete and consistent
2. Every command written in the Skill maps to an actual repo script/tool
3. No write occurs without the required user approval gates
4. Code compiles/imports successfully (at least syntax/import checks)
5. The user-defined MVP success criteria are met

Deliver:
- “verification summary” (short checklist + key evidence)

## When the user wants you to create a Skill
Request these 4 lines from the user (minimum):
1. Skill name (or ask to co-design)
2. Trigger user intent (“how should users ask?”)
3. MVP success criteria (“what checks must pass?”)
4. Read/write requirement (“only read” default; if write then specify dry-run/create/verify)

