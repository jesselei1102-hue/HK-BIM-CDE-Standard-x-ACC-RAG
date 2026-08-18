# ACC × HK CDE 文件夹工作流

面向 **Agent** 的操作说明：从本地 RAG 检索香港 CDE 目录方案，到在 ACC 指定项目的 `Project Files` 下创建并校验文件夹结构。

Cursor 内可配合 Skill 使用：`.cursor/skills/acc-hk-cde-project/SKILL.md`

## 开场介绍（技能被调用时）

Agent **必须用英语**先做简短自我介绍，本步不运行任何命令。说明技能能力、主动问是否要做 CDE 文件夹结构，并说明其它 CDE/ACC 问题也可回答但无法进入创建流程。

## 原则

| 角色 | 职责 |
|------|------|
| RAG | 决定**建什么**（有据可查的目录树） |
| APS / ACC API | 执行**怎么建** |
| Agent | 编排对话与 CLI；在关键闸门等待用户 |

### 交互规则

1. **CDE 文件夹流程**：仅 `project_type` 缺失时需确认；确认后自动跑 RAG、读原文、构建方案，无需每步确认。
2. **一般 CDE/ACC 问题**：直接回答；不进入创建流程，除非用户之后明确要求文件夹结构。
3. **用户可见输出**：只展示 **`Project Files/` 下的 folder tree**，不展示 JSON。
4. **项目名解析**：用 `resolve-project` 跨 hub 搜索；问用户「是否指 **\<hub\>** 里的 **\<project\>**？」；不要先让用户选 hub。
5. **dry-run**：hub / project / plan 就绪后**自动运行**；展示结果后再问是否 create。
6. **create**：仅在用户明确同意后运行 `--confirm`。
7. **不得擅自写入**未确认的项目。

## 架构

```text
开场介绍 → 等用户
→ CDE 文件夹意图 → 确认 project_type（如缺）→ 自动 RAG + 读原文 + 构建方案
→ 展示 folder tree（无 JSON）→ 问是否写入 ACC
→ 登录（如需）→ resolve-project → 确认「hub 里的 project」
→ 自动 dry-run → 问是否 create
→ create → verify
```

## Rate limits

脚本按 [APS DM rate limits](https://aps.autodesk.com/en/docs/data/v2/developers_guide/rate-limiting/dm-rate-limits/) 节流，并在 `429` 时按 `Retry-After` 重试：

| 端点 | 限制 |
|------|------|
| GET `/hubs`、`/projects` | 50/分钟 |
| GET `/topFolders`、`/folders/.../contents` | 300/分钟 |
| POST `/folders` | 50/分钟 |

大批量创建会较慢，属正常行为。

## 阶段 1：确认 project_type

用户要做 CDE 文件夹规划或 ACC 创建时：

- `project_type` 缺失 → 问一句，不默认 `buildings`
- 已知后 → 默认 `full_project`，自动进入 RAG

## 阶段 2：RAG 与构建方案（自动）

```bash
.venv/bin/python ask.py --corpus hybrid --no-generate "<query>"
```

读 `knowledge/` 中 cited Playbook/HK CDE 完整章节，提取层级。

## 阶段 3：呈现方案

只输出：

```text
Folder tree (under Project Files):

Project Files/
├── ...
```

不输出 JSON。内部可保存 `folder_plan.json` 供 CLI 使用。

## 阶段 4：APS 认证

用户要求写入 ACC 时：

```bash
.venv/bin/python scripts/aps_auth_3lo.py status
.venv/bin/python scripts/aps_auth_3lo.py login
.venv/bin/python scripts/aps_auth_3lo.py check
```

## 阶段 5：解析 hub / project

```bash
.venv/bin/python scripts/acc_folders.py resolve-project --query "<project name>"
```

确认：「是否指 **Datech-HK01** 里的 **test agentic workflow**？」

## 阶段 6：Dry-run（自动）

```bash
.venv/bin/python scripts/acc_folders.py dry-run \
  --hub-id <hub_id> --project-id <project_id> --plan folder_plan.json
```

展示 would create / would skip / blocking errors，然后问是否 create。

## 阶段 7：创建与校验

用户明确同意后：

```bash
.venv/bin/python scripts/acc_folders.py create ... --confirm
.venv/bin/python scripts/acc_folders.py verify ...
```

## CLI 命令

```bash
.venv/bin/python scripts/acc_folders.py list-hubs [--query NAME]
.venv/bin/python scripts/acc_folders.py list-projects --hub-id <hub_id> [--query NAME]
.venv/bin/python scripts/acc_folders.py resolve-project --query "<project name>"
.venv/bin/python scripts/acc_folders.py dry-run --hub-id ... --project-id ... --plan ...
.venv/bin/python scripts/acc_folders.py create ... --plan ... --confirm
.venv/bin/python scripts/acc_folders.py verify ... --plan ...
```

默认输出为可读文本；机器可读 JSON 用 `--format json`。

## 代码地图

```text
acc_ops/
  auth.py          # 3LO 登录
  client.py        # HTTP 客户端（region、rate limit、429 重试）
  rate_limit.py    # 按端点节流
  folders.py       # 列 hub/project、读树、diff、创建、校验、tree 格式化

scripts/
  aps_auth_3lo.py
  acc_folders.py
  ask.py
```

## Agent 决策清单

- [ ] 开场介绍（英语）已完成
- [ ] `project_type` 已确认（非 Agent 默认）
- [ ] RAG + 原文读取已完成
- [ ] 用户只看到 folder tree，未看到 JSON
- [ ] 用户明确要求 ACC 创建
- [ ] project 经 `resolve-project` 并由用户确认 hub+project
- [ ] dry-run 已自动运行并展示
- [ ] 用户明确同意 create
- [ ] verify 通过或已报告差异
