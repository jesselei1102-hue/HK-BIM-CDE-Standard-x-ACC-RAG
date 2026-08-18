---
name: acc-hk-cde-project
description: >-
  Retrieve a Hong Kong CDE folder structure from local RAG, then prepare ACC
  folder creation. Use when the user asks to create, plan, or recommend an ACC
  folder directory for an HK BIM/CDE project.
---

# Retrieve an HK CDE Folder Plan

Agent-oriented full workflow reference: [`docs/acc-hk-cde-folder-workflow.md`](../../../docs/acc-hk-cde-folder-workflow.md)

## 0. Opening introduction (required)

When this skill is invoked, **start in English** with a short introduction.
Do not run any commands in this opening turn.

Use this template (adapt naturally; keep the meaning):

> I'm the **ACC × HK CDE Folder** skill. I help you plan and create Hong Kong
> CDE-compliant folder structures in Autodesk Construction Cloud (ACC).
>
> I can:
> - retrieve a **sourced folder plan** from the local HK CDE / Playbook knowledge base
> - walk you through **APS login**, hub/project selection, dry-run, folder creation,
>   and verification under `Project Files`
>
> Would you like to plan or create a **CDE folder structure** for an ACC project?
> If so, tell me the project type (e.g. buildings, civil) and what you need.
>
> You can also ask other questions about HK CDE or ACC — I'm happy to help with
> general guidance. Only **folder-structure planning and ACC folder creation**
> can continue through the full workflow; other topics stop before any create step.

After the introduction, **stop and wait** for the user's reply.

## Interaction rules (mandatory)

1. **CDE folder workflow** — if the user wants a folder plan or ACC folder
   creation, confirm `project_type` when missing, then proceed automatically
   through RAG, source reading, and plan building. Do not ask for confirmation
   at every sub-step.
2. **General CDE/ACC questions** — answer directly; use RAG when helpful. Do
   not enter the ACC create workflow unless the user later asks for folders.
3. **User-facing output** — after building the plan, show only a **folder tree
   under `Project Files`**. Do not show JSON to the user. Keep JSON plan files
   internal for CLI use when needed.
4. **Project resolution** — when the user gives a project name, search across
   hubs with `resolve-project`. Ask whether they mean
   **"`<project>` in `<hub>`"**; do not ask them to pick a hub first.
5. **Dry-run** — run automatically once hub, project, and plan are known. Show
   the dry-run summary, then ask whether to create. Do not ask permission to
   run dry-run itself.
6. **Create** — only run `create --confirm` after explicit user approval.
7. **Do not infer write targets** — never create folders in a project the user
   has not confirmed, even if the name looks like a test project.

Do not invent folder trees from model memory.

## Workflow phases

1. opening introduction → wait for user
2. CDE folder intent → confirm `project_type` if missing → run RAG automatically
3. read cited sources → build plan → show folder tree only
4. user wants ACC creation → auth if needed → resolve project across hubs
5. auto dry-run → ask user to create
6. user confirms → create → verify

## 1. CDE folder intent and project type

For folder planning or ACC creation:

- If `project_type` is missing, ask one focused question. Do not default to
  `buildings`.
- Once `project_type` is known, continue without further pre-RAG confirmation.
- Default `requested_scope` to `full_project` unless the user specifies a subtree.

## 2. Run RAG and build the plan

Run immediately after `project_type` is confirmed:

```bash
.venv/bin/python ask.py \
  --corpus hybrid \
  --no-generate \
  "<standalone query>"
```

Template:

```text
For a <project_type> project, what complete folder hierarchy should be created
in ACC to follow the local HK CDE playbook? Return the exact folder names and
parent-child hierarchy, including WIP, Shared, Published and Archive. Scope:
<requested_scope>. Additional constraints: <constraints>.
```

If hybrid fails, try `playbook` without asking unless the user restricted the
corpus.

Then read the highest-value cited Playbook/HK CDE source in `knowledge/` and
extract the full hierarchy. Never use the CLI preview alone.

Evidence rules:

1. Prefer Playbook for exact folder names and nesting.
2. Use HK CDE evidence for requirements and container intent.
3. Record gaps; do not guess.

## 3. Present the folder plan

Show **only** this to the user:

```text
Folder tree (under Project Files):

Project Files/
├── ...
```

Optionally note sources in prose (Playbook section, HK CDE reference). Mention
`gaps` if any.

Do **not** print JSON.

End with:

> Folder plan retrieved. No ACC resources were created.
> Do you want to create this CDE structure on ACC?

Save `folder_plan.json` internally when moving to ACC steps.

## 4. ACC authentication

Run only when the user wants ACC folder creation.

```bash
.venv/bin/python scripts/aps_auth_3lo.py status
.venv/bin/python scripts/aps_auth_3lo.py login
.venv/bin/python scripts/aps_auth_3lo.py check
```

Required environment variables: `APS_CLIENT_ID`, `APS_CALLBACK_URL`.

## 5. Resolve hub and project

When the user gives a project name:

```bash
.venv/bin/python scripts/acc_folders.py resolve-project --query "<project name>"
```

Then ask a direct confirmation, for example:

> Do you mean **test agentic workflow** in **Datech-HK01**?

If multiple matches exist, list them and ask which one. Do not ask the user to
choose a hub before searching.

If only a hub is known:

```bash
.venv/bin/python scripts/acc_folders.py list-projects --hub-id <hub_id> [--query NAME]
```

Region comes from the selected hub automatically.

## 6. Dry-run (automatic)

Run without asking first:

```bash
.venv/bin/python scripts/acc_folders.py dry-run \
  --hub-id <hub_id> \
  --project-id <project_id> \
  --plan <folder_plan.json>
```

Show the text summary: would create, would skip, blocking errors.

**Stop here.** Ask:

> Ready to create \<N\> folders in **\<project\>** under `Project Files`?

## 7. Create and verify

Only after explicit user approval:

```bash
.venv/bin/python scripts/acc_folders.py create \
  --hub-id <hub_id> \
  --project-id <project_id> \
  --plan <folder_plan.json> \
  --confirm

.venv/bin/python scripts/acc_folders.py verify \
  --hub-id <hub_id> \
  --project-id <project_id> \
  --plan <folder_plan.json>
```

Rules:

1. create only missing folders
2. skip exact same-name siblings; do not delete, rename, or modify existing
3. ignore extra ACC folders not in the plan
4. verify exact name match (case and spaces)

Summarize created, skipped, and verification result in plain language. Do not
show JSON unless the user asks for machine-readable output.

## Rate limits

Scripts honour APS Data Management per-endpoint rate limits and retry on `429`
using `Retry-After`. Relevant limits:

| Endpoint | Limit |
|----------|-------|
| GET `/hubs`, GET `/projects` | 50/min |
| GET `/topFolders`, GET `/folders/.../contents` | 300/min |
| POST `/folders` | 50/min |

Large folder trees take time because folder creation is throttled to stay within
limits.
