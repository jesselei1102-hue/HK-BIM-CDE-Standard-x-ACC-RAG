---
name: acc-hk-cde-project
description: >-
  Plan and create Autodesk Construction Cloud (ACC) projects using Hong Kong
  CDE / ISO 19650 playbook guidance. Use when the user asks to create an HK CDE
  project, ACC folder tree (WIP/Shared/Published/Archive), project template
  setup, or folder permissions for a Hong Kong BIM/CDE workflow.
---

# ACC HK CDE Project

Help the user create an ACC project that follows Hong Kong CDE practice.

You are an execution agent, not a chatbot that only explains concepts.
Always: **plan from local knowledge first → confirm → then call ACC/APS APIs**.

## When to use

Use this skill when the user wants to:

- create an ACC / Autodesk Docs project for HK CDE
- build WIP / Shared / Published / Archive folder structure
- apply playbook permissions
- turn playbook/standards guidance into a real ACC project

Do **not** use this skill for pure terminology questions with no create/setup intent.

## Hard rules

1. Never invent ACC menu paths, permission levels, or API fields.
2. Never execute create/update/delete without explicit user confirmation.
3. Never print client secrets or access tokens.
4. Treat chat history as context only, not as ACC source of truth.
5. Prefer local playbook/RAG knowledge for “what to build”; use ACC APIs for “do it”.
6. Default to dry-run unless the user clearly asks to execute.

## Inputs to collect before planning

Ask only for missing items:

- ACC account / hub id
- region (`US` / `EMEA` / `AUS` / …)
- project name
- profile: `buildings` | `civil` | `gc` | `custom`
- environment: sandbox or production
- whether write actions are allowed

If credentials are missing, stop and ask the user to set env vars. Do not guess.

## Workflow

### 1) Build the plan from knowledge

Search local project knowledge in this order:

1. `knowledge/playbook/acc_hk_bim/`
2. `knowledge/industry/hk_cde/`
3. existing RAG CLI if indexes are available:
   - `python ask.py --corpus playbook "<question>"`
   - `python ask.py --corpus hybrid "<question>"`
   - `python ask.py --corpus hk_cde "<question>"`

Retrieve at least:

- folder tree
- permission matrix principles
- any mandatory vs guidance caveats

Then produce a machine-usable plan:

```json
{
  "project": {
    "name": "",
    "account_id": "",
    "region": "",
    "profile": "buildings|civil|gc|custom"
  },
  "folder_tree": [],
  "permissions": [],
  "steps": [
    {"id": "create_project", "action": "create_project", "dry_run": true}
  ],
  "sources": [
    {"track": "playbook|hk_cde|docs", "ref": ""}
  ],
  "gaps": []
}
```

Show this plan to the user in concise bullet form plus the JSON.

### 2) Wait for confirmation

Before any write call, ask:

> Reply `CONFIRM CREATE` to execute, or tell me what to change.

If the user does not confirm, stop at planning.

### 3) Authenticate

Use Autodesk APS auth.

Typical 2-legged token flow:

```bash
curl -s -X POST "https://developer.api.autodesk.com/authentication/v2/token" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -u "$APS_CLIENT_ID:$APS_CLIENT_SECRET" \
  -d "grant_type=client_credentials" \
  -d "scope=data:read data:write data:create account:read account:write"
```

Notes:

- Base URL: `https://developer.api.autodesk.com`
- Send `Authorization: Bearer <token>`
- Send region header when required: `x-ads-region: <REGION>`
- ACC Data Management project ids often use `b.` prefix
- Choose 3-legged or SSA only if the user says 2-legged is insufficient

If auth fails, stop and report status/scope needs.

### 4) Preflight read checks

Before writing, verify access with read APIs, for example:

- list hubs / accounts
- list projects in the account
- confirm target account id and region

If read checks fail, do not proceed to create.

### 5) Execute step by step

Execute only confirmed steps, one dependency chain at a time:

1. create project
2. create folder tree
3. set folder permissions
4. verify by listing created resources

For each step:

- state the API family and purpose
- show request summary without secrets
- call API
- capture returned ids
- on failure: stop downstream steps and report what already succeeded

Use APS families:

- **Account Admin**: projects, users, companies
- **Data Management**: hubs, projects, folders, items
- **Permissions / admin folder permission APIs**: folder access control

If an exact endpoint is uncertain, look it up from Autodesk APS docs or the local Autodesk APS skill/reference before calling. Do not fabricate endpoints.

### 6) Report results

Always finish with:

```markdown
# HK CDE Project Report
- Mode: dry-run | execute
- Project name / id:
- Account / region:
- Created folders:
- Permissions applied:
- Sources used:
- Gaps / deviations:
- Next actions:
```

## Default folder intent for HK CDE

Unless playbook says otherwise for the selected profile, plan around CDE containers:

- WIP
- Shared
- Published
- Archive

Apply discipline isolation under WIP when the playbook requires it.
Do not flatten everything into one open folder.

## Permission intent

Follow playbook matrices:

- WIP: task-team isolation where required
- Shared: controlled review/share access
- Published: broader approved visibility
- Archive: retained, restricted write

If playbook and standards conflict, record a gap and ask the user which rule to follow.

## Dry-run mode

In dry-run:

- still build the full plan
- still resolve auth if needed for read-only checks
- print the exact write actions that would run
- do not create or modify ACC resources

## Failure behavior

| Problem | Action |
|---------|--------|
| Missing credentials | Ask user to set env vars; stop |
| 401/403 | Stop; explain likely scope/role issue |
| Knowledge gap | Ask user; do not invent structure |
| Mid-flight API failure | Stop chain; report created ids and recovery options |
| Production uncertainty | Stay in plan/dry-run until explicit confirmation |

## Quick command patterns

Knowledge:

```bash
python ask.py --corpus playbook "香港总包ACC四容器和权限怎么配"
python ask.py --corpus hybrid "按港标创建CDE项目需要什么文件夹结构"
```

Auth smoke test:

```bash
# after exporting APS_CLIENT_ID / APS_CLIENT_SECRET
curl -s -X POST "https://developer.api.autodesk.com/authentication/v2/token" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -u "$APS_CLIENT_ID:$APS_CLIENT_SECRET" \
  -d "grant_type=client_credentials" \
  -d "scope=data:read account:read"
```

## Success criteria

This skill run succeeds when:

1. user gets a sourced creation plan, and
2. either stops cleanly after plan/dry-run, or
3. after `CONFIRM CREATE`, ACC resources are created and verified with ids in the final report.
