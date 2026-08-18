"""免检索标准答案：开局总览（A）与助手使用（F）。

命中后走 meta 轨，不检索、不调用 LLM；答案末尾带后续指引问句。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from rag.answer_language import resolve_answer_language


@dataclass(frozen=True)
class CannedAnswer:
    id: str
    category: str  # A | F
    patterns: tuple[re.Pattern[str], ...]
    # Optional: reject if these business-detail patterns dominate
    exclude: tuple[re.Pattern[str], ...] = ()
    max_chars: int = 80
    answer_en: str = ""
    answer_zh_hans: str = ""
    answer_zh_hant: str = ""
    followups_en: tuple[str, ...] = ()
    followups_zh_hans: tuple[str, ...] = ()
    followups_zh_hant: tuple[str, ...] = ()


@dataclass(frozen=True)
class CannedMatch:
    entry: CannedAnswer
    answer: str
    followups: list[str]


def _re(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.I)


# ---------------------------------------------------------------------------
# Category A — 开局总览
# ---------------------------------------------------------------------------

_A_START_PROJECT = CannedAnswer(
    id="a_start_hk_bim_project",
    category="A",
    patterns=(
        _re(
            r"(如何|怎么|怎樣|怎样).{0,12}(开始|開始|启动|啟動).{0,20}"
            r"(香港|HK).{0,12}(BIM|CDE).{0,12}(项目|項目|Project)"
        ),
        _re(
            r"(how\s+(do\s+i|to)|where\s+(do\s+i|to)\s+start).{0,40}"
            r"(hong\s*kong|hk).{0,20}(bim|cde).{0,20}project"
        ),
        _re(r"(开始|開始).{0,8}(一个|一個)?(香港|HK).{0,8}BIM\s*(项目|項目|Project)"),
        _re(r"start\s+(a\s+)?(hong\s*kong|hk)\s+bim\s+project"),
    ),
    exclude=(
        _re(r"文件夹|文件夾|权限|權限|命名|审批|審批|ADV-?34|ADM-?19|LandsD"),
    ),
    answer_zh_hans="""## 直接结论

要在香港语境下开始一个 BIM / CDE 项目，建议按 **「定目标 → 选项目类型 → 建信息环境 → 配规则 → 跑流程 → 再谈提交」** 的顺序推进。优先在 **Autodesk Construction Cloud（ACC / Docs）** 上落实公共数据环境（CDE），并同时对齐 **港标要求** 与 **项目落地配置（Playbook）**，而不是一上来只点产品功能。

本回答是 **开局路线图**（免检索标准说明），不是某一条 CIC/DEVB/BD/LandsD 条文的替代解释，也不能替代合同或法定意见。

## 推荐实施顺序（7 步）

1. **确认项目类型**  
   楼宇（Buildings）还是土木（Civil）。两者在文件夹、命名、法定提交（BD vs LandsD）上不同，后面配置不要混用。

2. **对齐信息要求**  
   开工前至少理清：谁要什么信息、何时交付（可对标 PIR / EIR / BEP 层级）。没有「要什么」，后面目录和审批会反复返工。

3. **建立 CDE 容器结构**  
   按港标思路配置 WIP / Shared / Published（及归档），并在 ACC Project Files 落地对应文件夹树。

4. **配置权限与角色**  
   Owner / GC / 顾问 / 分包在 WIP 与 Shared 上的可见、可写边界要先定原则，再落到 ACC 权限级别。

5. **命名与元数据**  
   按 DEVB / CIC 与项目说明书约定字段，在 Docs 建立 Naming Standard / 自定义属性，避免后期批量改名。

6. **审批与状态流转**  
   把 Authorisation / Gateway 概念映射到 ACC Reviews / Issues 工作流，明确「谁批、批完去哪」。

7. **法定 / 移交准备（按项目类型）**  
   Buildings 关注 BD（如 ADM-19 / ADV-34）相关提交包；Civil 关注 LandsD / 工务提交完整性。正式提交前再问具体检查表。

## 和「普通 ACC 项目」差在哪里

| 维度 | 普通 ACC 项目 | 香港 BIM / CDE 项目 |
|------|---------------|---------------------|
| 目录 | 按团队习惯即可 | 需对齐四容器 / 港标信息状态 |
| 命名 | 可选 Naming Standard | 通常要对齐 DEVB/CIC 与项目 Spec |
| 审批 | 可选 Reviews | 需体现授权网关与状态跃迁 |
| 提交 | 少法定包要求 | BD / LandsD 等有专门检查项 |

## 免责与范围

- 手册与 Playbook 是 **推荐落地配置**，不是政府官方「唯一正确」模板。  
- 具体条款、字段表、检查表请继续用检索问答（会给出资料引用）。  
- 本助手不联网、不操作你的真实 ACC 账号。

## 接下来可以这样问

下面问题会进入检索 / hybrid，拿到带引用的细则：""",
    answer_zh_hant="""## 直接結論

要在香港語境下開始一個 BIM / CDE 專案，建議按 **「定目標 → 選專案類型 → 建資訊環境 → 配規則 → 跑流程 → 再談提交」** 的順序推進。優先在 **Autodesk Construction Cloud（ACC / Docs）** 上落實公共數據環境（CDE），並同時對齊 **港標要求** 與 **專案落地配置（Playbook）**，而不是一開始只點產品功能。

本回答是 **開局路線圖**（免檢索標準說明），不是某一條 CIC/DEVB/BD/LandsD 條文的替代解釋，也不能替代合約或法定意見。

## 建議實施順序（7 步）

1. **確認專案類型**  
   樓宇（Buildings）還是土木（Civil）。兩者在資料夾、命名、法定提交（BD vs LandsD）上不同，後面配置不要混用。

2. **對齊資訊要求**  
   開工前至少理清：誰要什麼資訊、何時交付（可對標 PIR / EIR / BEP 層級）。沒有「要什麼」，後面目錄和審批會反覆返工。

3. **建立 CDE 容器結構**  
   按港標思路配置 WIP / Shared / Published（及歸檔），並在 ACC Project Files 落地對應資料夾樹。

4. **配置權限與角色**  
   Owner / GC / 顧問 / 分包在 WIP 與 Shared 上的可見、可寫邊界要先定原則，再落到 ACC 權限級別。

5. **命名與元數據**  
   按 DEVB / CIC 與專案說明書約定欄位，在 Docs 建立 Naming Standard / 自訂屬性，避免後期批量改名。

6. **審批與狀態流轉**  
   把 Authorisation / Gateway 概念映射到 ACC Reviews / Issues 工作流，明確「誰批、批完去哪」。

7. **法定 / 移交準備（按專案類型）**  
   Buildings 關注 BD（如 ADM-19 / ADV-34）相關提交包；Civil 關注 LandsD / 工務提交完整性。正式提交前再問具體檢查表。

## 和「普通 ACC 專案」差在哪裡

| 維度 | 普通 ACC 專案 | 香港 BIM / CDE 專案 |
|------|---------------|---------------------|
| 目錄 | 按團隊習慣即可 | 需對齊四容器 / 港標資訊狀態 |
| 命名 | 可選 Naming Standard | 通常要對齊 DEVB/CIC 與專案 Spec |
| 審批 | 可選 Reviews | 需體現授權網關與狀態躍遷 |
| 提交 | 少法定包要求 | BD / LandsD 等有專門檢查項 |

## 免責與範圍

- 手冊與 Playbook 是 **推薦落地配置**，不是政府官方「唯一正確」模板。  
- 具體條款、欄位表、檢查表請繼續用檢索問答（會給出資料引用）。  
- 本助手不聯網、不操作你的真實 ACC 帳號。

## 接下來可以這樣問

下面問題會進入檢索 / hybrid，拿到帶引用的細則：""",
    answer_en="""## Direct answer

To start a Hong Kong BIM / CDE project, follow **goals → project type → information environment → rules → workflows → submissions**. Land the Common Data Environment (CDE) on **Autodesk Construction Cloud (ACC / Docs)** while aligning **Hong Kong standards** and the **implementation playbook**—do not begin with random product clicks alone.

This is an **onboarding roadmap** (canned, no retrieval). It is not a substitute for a specific CIC/DEVB/BD/LandsD clause, and not legal or contractual advice.

## Recommended sequence (7 steps)

1. **Confirm project type** — Buildings vs Civil. Folder trees, naming, and statutory packages differ; do not mix configurations.
2. **Align information requirements** — Who needs what, by when (PIR / EIR / BEP level). Without this, folders and reviews will churn.
3. **Stand up CDE containers** — WIP / Shared / Published (and Archive) mapped into ACC Project Files.
4. **Roles and permissions** — Set visibility/write boundaries for Owner / GC / consultants / subcons, then map to Docs permission levels.
5. **Naming and metadata** — Agree DEVB/CIC/project-spec fields; create Naming Standards / attributes early.
6. **Approvals and state transitions** — Map Gateways / authorisation to ACC Reviews / Issues; define who approves and where files go next.
7. **Statutory / handover prep** — Buildings: BD (e.g. ADM-19 / ADV-34) packages; Civil: LandsD / works submission completeness. Ask for checklists when you are ready.

## How this differs from a “plain” ACC project

| Area | Plain ACC | HK BIM / CDE |
|------|-----------|--------------|
| Folders | Team preference | Align to CDE states / HK practice |
| Naming | Optional | Usually DEVB/CIC + project Spec |
| Reviews | Optional | Gateways / authorised transitions |
| Submissions | Light | BD / LandsD packages matter |

## Scope note

Playbook text is **recommended configuration**, not an official government template. For clause-level or UI-step detail, ask a follow-up—the assistant will retrieve grounded sources. It does not browse the live web or operate your ACC account.

## Ask next

These questions will use retrieval / hybrid with citations:""",
    followups_zh_hans=(
        "Buildings 和 Civil 项目说明书有什么区别？我该用哪套？",
        "如何按港标在 ACC Docs 搭建文件夹结构？",
        "开工前要准备哪些信息（PIR / EIR / BEP）？",
    ),
    followups_zh_hant=(
        "Buildings 和 Civil 專案說明書有什麼區別？我該用哪套？",
        "如何按港標在 ACC Docs 搭建資料夾結構？",
        "開工前要準備哪些資訊（PIR / EIR / BEP）？",
    ),
    followups_en=(
        "What is the difference between Buildings and Civil specs, and which should I use?",
        "How do I set up ACC Docs folders to align with HK CDE standards?",
        "What information should I prepare before kickoff (PIR / EIR / BEP)?",
    ),
)

_A_ACC_FIRST_STEP = CannedAnswer(
    id="a_acc_first_step",
    category="A",
    patterns=(
        _re(
            r"(用|在)?\s*ACC.{0,20}(落地|实施|實施|开始|開始).{0,20}"
            r"(香港|HK).{0,12}(BIM|CDE)"
        ),
        _re(
            r"(ACC|Docs).{0,20}(香港|HK).{0,12}(BIM|CDE).{0,20}"
            r"(第一步|先做什么|先做什麼|从哪开始|從哪開始)"
        ),
        _re(
            r"(first\s+step|where\s+to\s+start|how\s+to\s+start).{0,40}"
            r"ACC.{0,30}(hong\s*kong|hk).{0,20}(bim|cde)"
        ),
        _re(r"(ACC|Docs).{0,15}(落地|实施|實施).{0,15}(第一步|先)"),
    ),
    exclude=(_re(r"文件夹树|文件夾樹|九段|WF-A|权限矩阵|權限矩陣"),),
    answer_zh_hans="""## 直接结论

用 **ACC / Docs** 落地香港 BIM 项目时，**第一步不是建一堆文件夹**，而是：

1. 确认 **Buildings 还是 Civil**；  
2. 建好（或套用）**项目 / 模板**；  
3. 先落下 **CDE 四容器对应的顶层目录 + 权限原则**；  
4. 再配命名与审批。

先定「信息状态与谁可写」，再细化专业子目录，返工最少。

## 建议的 Day-1 动作清单

1. **选定 Spec 路径** — Buildings（BD 相关）或 Civil（LandsD / 工务相关）。  
2. **创建 ACC 项目**（或从组织模板创建）— 保证成员与工具（Docs 等）已开通。  
3. **搭顶层 CDE 结构** — WIP / Shared / Published（及需要的归档区），与港标状态语义对齐。  
4. **设默认权限原则** — 例如：分包默认看不到他人 WIP；Shared 只读或按角色写入。  
5. **冻结命名字段草案** — 即使 Naming Standard 稍后精细化，字段清单要先有共识。  
6. **指定 1 条试点审批流** — 例如设计提资或 Shared 入库，验证 Reviews 能跑通。

## 刻意先不做的事

- 不要一上来建完整专业树却没有权限规则。  
- 不要先纠结 Viewer / 碰撞细节，CDE 骨架未稳时收益低。  
- 不要在未分 Buildings/Civil 前套用另一套文件夹或提交包逻辑。

## 接下来可以这样问
""",
    answer_zh_hant="""## 直接結論

用 **ACC / Docs** 落地香港 BIM 專案時，**第一步不是建一堆資料夾**，而是：

1. 確認 **Buildings 還是 Civil**；  
2. 建好（或套用）**專案 / 範本**；  
3. 先落下 **CDE 四容器對應的頂層目錄 + 權限原則**；  
4. 再配命名與審批。

先定「資訊狀態與誰可寫」，再細化專業子目錄，返工最少。

## 建議的 Day-1 動作清單

1. **選定 Spec 路徑** — Buildings（BD 相關）或 Civil（LandsD / 工務相關）。  
2. **建立 ACC 專案**（或從組織範本建立）— 保證成員與工具（Docs 等）已開通。  
3. **搭頂層 CDE 結構** — WIP / Shared / Published（及需要的歸檔區），與港標狀態語意對齊。  
4. **設預設權限原則** — 例如：分包預設看不到他人 WIP；Shared 唯讀或按角色寫入。  
5. **凍結命名欄位草案** — 即使 Naming Standard 稍後精細化，欄位清單要先有共識。  
6. **指定 1 條試點審批流** — 例如設計提資或 Shared 入庫，驗證 Reviews 能跑通。

## 刻意先不做的事

- 不要一開始建完整專業樹卻沒有權限規則。  
- 不要先糾結 Viewer / 碰撞細節，CDE 骨架未穩時收益低。  
- 不要在未分 Buildings/Civil 前套用另一套資料夾或提交包邏輯。

## 接下來可以這樣問
""",
    answer_en="""## Direct answer

When landing a Hong Kong BIM project on **ACC / Docs**, the first step is **not** “create every folder.” Do this instead:

1. Confirm **Buildings vs Civil**;  
2. Create (or apply) the **project / template**;  
3. Stand up **top-level CDE containers + permission principles**;  
4. Then naming and reviews.

Stabilize information states and write rights before deep discipline trees.

## Day-1 checklist

1. Choose Spec path — Buildings (BD-related) or Civil (LandsD / works).  
2. Create the ACC project (or from an org template) with Docs enabled and members invited.  
3. Create top-level WIP / Shared / Published (and Archive if needed).  
4. Set permission principles (e.g. isolated WIP; controlled Shared).  
5. Agree a draft naming field list before polishing Naming Standards.  
6. Pilot one review workflow end-to-end.

## Deliberately defer

Full discipline trees without permissions; clash/viewer deep-dives; mixing Buildings/Civil package logic.

## Ask next
""",
    followups_zh_hans=(
        "如何按港标在 ACC Docs 搭建文件夹结构？",
        "如何按港标配置 ACC 文件夹权限？",
        "怎样创建一个符合 CIC BIM Standard 的 ACC 项目？",
    ),
    followups_zh_hant=(
        "如何按港標在 ACC Docs 搭建資料夾結構？",
        "如何按港標配置 ACC 資料夾權限？",
        "怎樣建立一個符合 CIC BIM Standard 的 ACC 專案？",
    ),
    followups_en=(
        "How do I set up ACC Docs folders to align with HK CDE standards?",
        "How should ACC folder permissions be configured for HK CDE?",
        "How do I create an ACC project aligned with CIC BIM Standard?",
    ),
)

_A_CDE_ROLLOUT_ORDER = CannedAnswer(
    id="a_cde_rollout_order",
    category="A",
    patterns=(
        _re(
            r"(从零|從零|到可用|实施顺序|實施順序|落地顺序|落地順序|推荐顺序|推薦順序).{0,20}CDE"
        ),
        _re(r"CDE.{0,20}(实施顺序|實施順序|落地顺序|落地順序|怎么推进|怎麼推進)"),
        _re(
            r"(rollout|implementation)\s+(order|sequence|roadmap).{0,30}CDE"
        ),
        _re(r"(zero\s+to|from\s+scratch).{0,30}(usable\s+)?CDE"),
    ),
    answer_zh_hans="""## 直接结论

从零到「可用的香港语境 CDE」，推荐顺序是：

**信息要求 → 项目类型 → 容器与文件夹 → 权限 → 命名 → 审批流 → 提交/移交检查 → 再扩展协同与模型审查。**

跳过前两步直接「先建目录」，是最常见的返工原因。

## 分阶段说明

### 阶段 0 — 对齐（1–2 次工作坊即可）
- 明确交付物与责任（PIR/EIR/BEP 级别清单即可）。  
- 选定 Buildings 或 Civil。

### 阶段 1 — 可存放（Minimum Viable CDE）
- ACC 项目可用；WIP / Shared / Published 顶层存在。  
- 核心角色能登录、能按原则读写。

### 阶段 2 — 可治理
- Naming Standard / 关键属性生效。  
- 至少一条审批流从发起走到 Shared/Published。

### 阶段 3 — 可提交
- 按类型挂上 BD 或 LandsD 相关检查意识与文件夹落点。  
- 移交/归档规则有人维护。

### 阶段 4 — 可扩展
- Design Collaboration、模型审查、Issues 分类等按需加深。

## 「可用」的验收标准（简版）

- 任一专业文件能说清：当前在哪个状态容器。  
- 跨组织共享不会误进他人 WIP。  
- 命名冲突能在入库前被规则拦住或提示。  
- 至少一条审批路径可审计（谁批、何时、结果）。

## 接下来可以这样问
""",
    answer_zh_hant="""## 直接結論

從零到「可用的香港語境 CDE」，建議順序是：

**資訊要求 → 專案類型 → 容器與資料夾 → 權限 → 命名 → 審批流 → 提交/移交檢查 → 再擴展協同與模型審查。**

跳過前兩步直接「先建目錄」，是最常見的返工原因。

## 分階段說明

### 階段 0 — 對齊
- 明確交付物與責任（PIR/EIR/BEP 層級清單即可）。  
- 選定 Buildings 或 Civil。

### 階段 1 — 可存放（Minimum Viable CDE）
- ACC 專案可用；WIP / Shared / Published 頂層存在。  
- 核心角色能登入、能按原則讀寫。

### 階段 2 — 可治理
- Naming Standard / 關鍵屬性生效。  
- 至少一條審批流從發起到 Shared/Published。

### 階段 3 — 可提交
- 按類型掛上 BD 或 LandsD 相關檢查意識與資料夾落點。  
- 移交/歸檔規則有人維護。

### 階段 4 — 可擴展
- Design Collaboration、模型審查、Issues 分類等按需加深。

## 「可用」的驗收標準（簡版）

- 任一專業檔案能說清：目前在哪個狀態容器。  
- 跨組織共享不會誤進他人 WIP。  
- 命名衝突能在入庫前被規則攔住或提示。  
- 至少一條審批路徑可審計。

## 接下來可以這樣問
""",
    answer_en="""## Direct answer

From zero to a usable Hong Kong-context CDE, use this order:

**Information requirements → project type → containers/folders → permissions → naming → reviews → submission/handover checks → then deeper collaboration/model review.**

Skipping the first two steps and “just making folders” is the most common rework pattern.

## Phases

**0 — Align** — PIR/EIR/BEP-level needs; Buildings vs Civil.  
**1 — Store** — ACC live; WIP/Shared/Published tops; core roles can work.  
**2 — Govern** — Naming/attributes on; one review path works.  
**3 — Submit** — BD or LandsD awareness and folder drop-points; archive ownership.  
**4 — Extend** — Design Collaboration, model review, issue taxonomies as needed.

## “Usable” smoke checks

State of any file is clear; WIP isolation holds; naming issues caught early; at least one auditable approval path.

## Ask next
""",
    followups_zh_hans=(
        "如何开始一个香港 BIM Project？",
        "WIP 和 Shared 有什么区别？",
        "如何在 ACC 跑符合港标的审批流程？",
    ),
    followups_zh_hant=(
        "如何開始一個香港 BIM Project？",
        "WIP 和 Shared 有什麼區別？",
        "如何在 ACC 跑符合港標的審批流程？",
    ),
    followups_en=(
        "How do I start a Hong Kong BIM project?",
        "What is the difference between WIP and Shared?",
        "How do I run HK-aligned approval workflows in ACC?",
    ),
)

_A_HK_VS_PLAIN = CannedAnswer(
    id="a_hk_vs_plain_acc",
    category="A",
    patterns=(
        _re(
            r"(香港|HK).{0,12}(BIM|CDE).{0,20}(和|与|與|跟).{0,12}"
            r"(普通|一般|普通的)?\s*ACC.{0,12}(项目|項目|有什么不同|有什麼不同|区别|區別)"
        ),
        _re(
            r"(普通|一般)\s*ACC.{0,20}(香港|HK|港标|港標)"
        ),
        _re(
            r"(difference|differ|vs\.?|versus).{0,30}"
            r"(hong\s*kong|hk).{0,20}(bim|cde).{0,30}ACC"
        ),
        _re(r"HK\s*BIM.{0,20}(vs|versus|different).{0,20}ACC"),
    ),
    answer_zh_hans="""## 直接结论

**普通 ACC 项目**解决的是「云端存文件、协作、审阅」；**香港 BIM / CDE 项目**还要额外满足：**信息状态（WIP/Shared/Published）可治理、命名与责任可追溯、授权跃迁可审计，并按项目类型对接 BD 或 LandsD 等提交要求**。

ACC 仍是载体；港标与项目 Spec 决定「怎么配、配到什么深度」。

## 对照表

| 主题 | 普通 ACC | 香港 BIM / CDE |
|------|----------|----------------|
| 成功标准 | 能传、能看、能批 | 还能说清状态、权限、命名、授权链 |
| 文件夹 | 团队习惯 | 对齐 CDE 容器 + 项目 Spec（Buildings/Civil） |
| 权限 | 够用即可 | 常需专业隔离与 Shared 控制 |
| 命名 | 可选 | 常对接 DEVB/CIC / 九段等约定 |
| 工作流 | 可选 Reviews | 映射 Gateway / 授权含义 |
| 合规包 | 弱 | BD / LandsD 等检查与落点 |

## 对你意味着什么

- 只会「建 ACC 项目」不够，还要一套 **港标对齐的配置清单**。  
- 同一套 ACC 功能，Buildings 与 Civil 的落地细节不同。  
- 问助手时：概念/开局可用标准说明；条款与逐步配置请用检索问题。

## 接下来可以这样问
""",
    answer_zh_hant="""## 直接結論

**普通 ACC 專案**解決的是「雲端存檔、協作、審閱」；**香港 BIM / CDE 專案**還要額外滿足：**資訊狀態可治理、命名與責任可追溯、授權躍遷可審計，並按專案類型對接 BD 或 LandsD 等提交要求**。

ACC 仍是載體；港標與專案 Spec 決定「怎麼配、配到什麼深度」。

## 對照表

| 主題 | 普通 ACC | 香港 BIM / CDE |
|------|----------|----------------|
| 成功標準 | 能傳、能看、能批 | 還能說清狀態、權限、命名、授權鏈 |
| 資料夾 | 團隊習慣 | 對齊 CDE 容器 + 專案 Spec |
| 權限 | 夠用即可 | 常需專業隔離與 Shared 控制 |
| 命名 | 可選 | 常對接 DEVB/CIC 等約定 |
| 工作流 | 可選 Reviews | 映射 Gateway / 授權含義 |
| 合規包 | 弱 | BD / LandsD 等檢查與落點 |

## 接下來可以這樣問
""",
    answer_en="""## Direct answer

A **plain ACC project** optimizes cloud storage, collaboration, and reviews. A **Hong Kong BIM / CDE project** additionally needs **governed information states**, **traceable naming/responsibility**, **auditable authorisation transitions**, and **BD or LandsD-oriented submission readiness** by project type.

ACC is the platform; HK standards + project Spec set configuration depth.

## Comparison

| Topic | Plain ACC | HK BIM / CDE |
|-------|-----------|--------------|
| Success | Upload / view / approve | Plus clear state, rights, naming, auth chain |
| Folders | Team preference | CDE containers + Buildings/Civil Spec |
| Permissions | “Good enough” | Often discipline isolation |
| Naming | Optional | Often DEVB/CIC-aligned |
| Workflows | Optional | Gateway / authorisation mapping |
| Packages | Light | BD / LandsD awareness |

## Ask next
""",
    followups_zh_hans=(
        "如何开始一个香港 BIM Project？",
        "符合 CIC 的 CDE 怎么在 ACC 落实？",
        "Buildings 和 Civil 项目说明书有什么区别？我该用哪套？",
    ),
    followups_zh_hant=(
        "如何開始一個香港 BIM Project？",
        "符合 CIC 的 CDE 怎麼在 ACC 落實？",
        "Buildings 和 Civil 專案說明書有什麼區別？我該用哪套？",
    ),
    followups_en=(
        "How do I start a Hong Kong BIM project?",
        "How can a CIC-aligned CDE be implemented in ACC?",
        "Buildings vs Civil — which specification should I use?",
    ),
)

_A_KICKOFF_PREP = CannedAnswer(
    id="a_kickoff_prep",
    category="A",
    patterns=(
        _re(
            r"(开工前|開工前|启动前|啟動前|开标前|開標前|kickoff|kick-off).{0,20}"
            r"(准备|準備|需要|要哪些|checklist|信息|資訊)"
        ),
        _re(
            r"(准备|準備).{0,15}(PIR|EIR|BEP|AIR|OIR)"
        ),
        _re(
            r"(what|which).{0,20}(prepare|need|information|requirements).{0,40}"
            r"(before|kick\s*-?off|starting).{0,30}(bim|cde|project)"
        ),
        _re(r"(PIR|EIR|BEP).{0,20}(要准备|要準備|清单|清單|层级|層級)"),
    ),
    exclude=(_re(r"D3模板字段|附录 D3|Appendix D3 有哪些字段"),),
    answer_zh_hans="""## 直接结论

开工前不必一次写完所有模板，但建议至少备齐下面 **五类信息**（可对标 OIR→PIR→EIR / BEP 层级）。缺任何一类，后面的文件夹、权限、审批都会反复改。

## 建议准备清单

### 1. 组织与项目目标（偏 OIR / 项目章程）
- 业主/管理方对信息管理的目标（移交？法定提交？设计协同？）。  
- 成功标准：例如「所有正式共享必须经审批」「命名违规不可入库」。

### 2. 项目信息要求（偏 PIR）
- 要交付哪些模型/图纸/资料包、阶段里程碑、责任方。  
- Buildings 或 Civil（决定 Spec 与提交路径）。

### 3. 交换与协同规则（偏 EIR / BEP 协作章）
- 软件与格式（RVT/IFC/DWG 等）、共享频率、联邦/分区策略原则。  
- 谁维护 CDE、谁有权发布到 Shared/Published。

### 4. CDE 与 ACC 落地草案
- 顶层容器命名；核心角色列表（Owner/GC/顾问/分包）。  
- 权限原则（不必先到完整矩阵）。  
- 命名字段草案（与 DEVB/CIC / 项目 Spec 对齐的方向）。

### 5. 合规与移交入口
- 是否涉及 BD 图则/BIM 提交、LandsD BIM-GIS、工务移交。  
- 已知检查表或既有项目教训（若有）。

## 层级怎么记（一张图）

```
组织需求 (OIR/AIR 方向)
    ↓
项目要什么 (PIR)
    ↓
交换与执行规则 (EIR / BEP)
    ↓
ACC 上怎么配 (文件夹 / 权限 / 命名 / 审批)
```

## 接下来可以这样问
""",
    answer_zh_hant="""## 直接結論

開工前不必一次寫完所有模板，但建議至少備齊下面 **五類資訊**（可對標 OIR→PIR→EIR / BEP 層級）。缺任何一類，後面的資料夾、權限、審批都會反覆改。

## 建議準備清單

### 1. 組織與專案目標
- 業主/管理方對資訊管理的目標。  
- 成功標準（共享須經審批、命名違規不可入庫等）。

### 2. 專案資訊要求（偏 PIR）
- 交付物、里程碑、責任方；Buildings 或 Civil。

### 3. 交換與協同規則（偏 EIR / BEP）
- 格式與共享節奏；誰維護 CDE、誰可發布。

### 4. CDE 與 ACC 落地草案
- 頂層容器；核心角色；權限原則；命名欄位草案。

### 5. 合規與移交入口
- 是否涉及 BD / LandsD / 工務移交；既有檢查表或教訓。

## 層級怎麼記

組織需求 → 專案要什麼 (PIR) → 交換與執行 (EIR/BEP) → ACC 怎麼配。

## 接下來可以這樣問
""",
    answer_en="""## Direct answer

You do not need every template finished on day one, but you should cover **five information packs** (roughly OIR→PIR→EIR/BEP). Missing any of them usually forces folder/permission/review rework.

## Prep checklist

1. **Org / project goals** — Why CDE exists; success criteria.  
2. **Project information needs (PIR-level)** — Deliverables, milestones, parties; Buildings vs Civil.  
3. **Exchange rules (EIR/BEP-level)** — Formats, share cadence, who may publish.  
4. **ACC landing draft** — Top containers, core roles, permission principles, naming field draft.  
5. **Compliance entry points** — BD / LandsD / handover awareness and known checklists.

## Hierarchy reminder

Org intent → project needs (PIR) → exchange/execution (EIR/BEP) → ACC configuration.

## Ask next
""",
    followups_zh_hans=(
        "什么是 Project Information Requirements（PIR）？",
        "如何开始一个香港 BIM Project？",
        "符合 CIC 的 CDE 怎么在 ACC 落实？",
    ),
    followups_zh_hant=(
        "什麼是 Project Information Requirements（PIR）？",
        "如何開始一個香港 BIM Project？",
        "符合 CIC 的 CDE 怎麼在 ACC 落實？",
    ),
    followups_en=(
        "What are Project Information Requirements (PIR)?",
        "How do I start a Hong Kong BIM project?",
        "How can a CIC-aligned CDE be implemented in ACC?",
    ),
)

# ---------------------------------------------------------------------------
# Category F — 助手使用
# ---------------------------------------------------------------------------

_F_CAPABILITIES = CannedAnswer(
    id="f_capabilities",
    category="F",
    patterns=(
        _re(
            r"^(帮助|幫助|help|hello|hi|"
            r"你可以做什么|你能做什么|你能帮什么|你会什么|"
            r"有什么功能|有哪些功能|能回答什么|可以问什么|"
            r"怎么用|如何使用|使用说明|"
            r"what\s+can\s+you\s+do\??|"
            r"what\s+do\s+you\s+do\??|"
            r"how\s+can\s+you\s+help\??|"
            r"your\s+capabilities\??)\s*$"
        ),
        _re(r"你是谁|你是誰|介绍一下(你|系统)|介紹一下(你|系統)"),
        _re(
            r"(你可以做什么|你能做什么|有什么功能|what\s+can\s+you\s+do|"
            r"how\s+can\s+you\s+help|your\s+capabilities)"
        ),
    ),
    exclude=(
        _re(
            r"文件夹|文件夾|审批|審批|命名|权限|權限|WIP|CDE|ADM|ADV|BIM|ACC|Docs|"
            r"EMSD|Tandem|移交|WF-[ABCD]|_Code|"
            r"ISO\s*19650|LOIN|EIR|Container\s*ID|"
            r"文件夹权限|folder\s+permissions"
        ),
    ),
    max_chars=48,
    answer_zh_hans="""## 直接结论

我是本地 **ACC × 港标 RAG 助手**：只根据已入库资料回答，**不联网**。你可以问港标条款概念、ACC/Docs 操作，以及香港项目落地（Playbook / HK CDE Spec）；复合问题可用三轨综合（hybrid）。

## 我能做什么

1. **Autodesk Docs / ACC 产品操作** — 文件夹、权限、命名标准、审批流、项目模板、协同等「界面怎么做」。  
2. **香港 BIM / CDE 标准** — CIC、DEVB、ISO 19650 相关概念、WIP/Shared/Published，以及 BD ADM-19 / ADV-34、LandsD BIM-GIS 等。  
3. **实施手册（Playbook）** — Buildings/Civil 项目说明书落地：目录、权限、工作流、提交检查等推荐配置。  
4. **三轨综合（hybrid）** — 同一问题给出：标准要求 → 实施建议 → 产品操作 → 对齐与缺口。  
5. **开局标准说明（免检索）** — 如「如何开始香港 BIM 项目」类路线图问题。

## 我不能做什么

- 不能替代合同 / 法定意见；Playbook 是推荐配置，不是政府官方唯一模板。  
- 不能登录或操作你的真实 ACC 项目。  
- 不能保证与官网帮助 100% 同步（以本地语料为准）。  
- 资料不足时会明确说「根据现有资料无法确认」，而不是编造。

## 怎么得到更好的答案

- 尽量包含：**场景（Buildings/Civil）+ 对象（文件夹/权限/审批）+ 目标（港标对齐 / 法定提交）**。  
- 需要条文或逐步操作时，直接问具体问题（会走检索并给引用）。  
- 可用语料轨道：`auto`（默认）/ `hybrid` / `docs` / `hk_cde` / `playbook`。

## 接下来可以这样问
""",
    answer_zh_hant="""## 直接結論

我是本地 **ACC × 港標 RAG 助手**：只根據已入庫資料回答，**不聯網**。你可以問港標條款概念、ACC/Docs 操作，以及香港專案落地（Playbook / HK CDE Spec）；複合問題可用三軌綜合（hybrid）。

## 我能做什麼

1. **Autodesk Docs / ACC 產品操作**  
2. **香港 BIM / CDE 標準**  
3. **實施手冊（Playbook）**  
4. **三軌綜合（hybrid）**  
5. **開局標準說明（免檢索）**

## 我不能做什麼

- 不能替代合約／法定意見。  
- 不能操作真實 ACC 帳號。  
- 資料不足會說「無法確認」，不編造。

## 接下來可以這樣問
""",
    answer_en="""## Direct answer

I am the local **ACC × Hong Kong BIM RAG assistant**. Answers are grounded in the ingested corpus only (**no live web**). Ask about HK standards, ACC/Docs how-tos, and implementation playbooks; use hybrid for multi-track synthesis. Some onboarding questions return canned roadmaps without retrieval.

## What I can do

1. Autodesk Docs / ACC product guidance  
2. Hong Kong BIM / CDE standards (CIC, DEVB, BD, LandsD, …)  
3. Implementation playbook (Buildings / Civil Spec landing)  
4. Hybrid answers: Standards → Playbook → Product → Gaps  
5. Starter canned roadmaps (e.g. how to start an HK BIM project)

## What I cannot do

Not legal advice; cannot operate your live ACC project; will say “cannot confirm” when evidence is missing instead of inventing facts.

## Ask next
""",
    followups_zh_hans=(
        "如何开始一个香港 BIM Project？",
        "我该怎么提问才更容易得到有用答案？",
        "如何按港标在 ACC Docs 搭建文件夹结构？",
    ),
    followups_zh_hant=(
        "如何開始一個香港 BIM Project？",
        "我該怎麼提問才更容易得到有用答案？",
        "如何按港標在 ACC Docs 搭建資料夾結構？",
    ),
    followups_en=(
        "How do I start a Hong Kong BIM project?",
        "How should I phrase questions to get better answers?",
        "How do I set up ACC Docs folders to align with HK standards?",
    ),
)

_F_HOW_TO_ASK = CannedAnswer(
    id="f_how_to_ask",
    category="F",
    patterns=(
        _re(
            r"(怎么|如何|怎樣).{0,8}(提问|提問|问问题|問問題|问得更好|問得更好)"
        ),
        _re(r"(怎样|怎麼|如何).{0,12}(得到|获得|獲得).{0,8}(有用|更好|准确|準確).{0,8}(答案|回答)"),
        _re(
            r"(how\s+(should|do)\s+i\s+(ask|phrase)|better\s+questions|"
            r"how\s+to\s+ask\s+(good|better)\s+questions)"
        ),
        _re(r"提问(技巧|指南|建议|建議)|提問(技巧|指南|建議)"),
    ),
    answer_zh_hans="""## 直接结论

把问题写成：**场景 + 对象 + 约束 + 期望产出**。越具体，路由与检索越稳；越空泛，越容易只命中相关但不够用的段落。

## 推荐句式

**「在【Buildings/Civil】项目里，按【港标/BD/LandsD/DEVB】，在 ACC/Docs 里如何【具体动作】？需要【清单/步骤/区别】。」**

### 好例子
- 「Civil 项目里，按 LandsD 要求，Shared 下提交包文件夹最少要有什么？」  
- 「Buildings 九段命名里 Revision 能不能写进文件名？」  
- 「如何按港标在 ACC 配置 WIP 专业文件夹与权限？」

### 弱例子（可再补信息）
- 「ACC 怎么配？」→ 补：Buildings 还是 Civil？配文件夹还是审批？  
- 「港标有什么要求？」→ 补：针对 WIP、命名还是提交？

## 轨道怎么选（界面 corpus）

| 选择 | 适合 |
|------|------|
| **auto** | 不确定时默认 |
| **hybrid** | 既要标准又要 ACC 操作 / 落地 |
| **hk_cde** | 只要标准定义与条款 |
| **playbook** | 只要项目 Spec / 推荐配置 |
| **docs** | 只要产品帮助步骤 |

## 多轮怎么用

- 先问开局/概念，再点「接下来可以问」里的具体问题。  
- 追问尽量带上对象：「那 **WIP 下** 权限呢？」比单独「那权限呢？」更稳。

## 接下来可以这样问
""",
    answer_zh_hant="""## 直接結論

把問題寫成：**場景 + 對象 + 約束 + 期望產出**。越具體，路由與檢索越穩。

## 推薦句式

**「在【Buildings/Civil】專案裡，按【港標/BD/LandsD/DEVB】，在 ACC/Docs 裡如何【具體動作】？」**

## 軌道怎麼選

**auto** 預設；**hybrid** 綜合；**hk_cde** 標準；**playbook** 落地；**docs** 產品步驟。

## 接下來可以這樣問
""",
    answer_en="""## Direct answer

Phrase questions as **context + object + constraint + desired output**. Specific questions route and retrieve better than vague ones.

## Suggested pattern

**“In a [Buildings/Civil] project, per [HK standard/BD/LandsD/DEVB], how do I [action] in ACC/Docs? I need [checklist/steps/difference].”**

## Corpus picker

**auto** default · **hybrid** standards+product+playbook · **hk_cde** standards only · **playbook** Spec landing · **docs** product help.

## Ask next
""",
    followups_zh_hans=(
        "答案里的 Standards / Playbook / Docs 分别代表什么？",
        "如何开始一个香港 BIM Project？",
        "如何按港标在 ACC Docs 搭建文件夹结构？",
    ),
    followups_zh_hant=(
        "答案裡的 Standards / Playbook / Docs 分別代表什麼？",
        "如何開始一個香港 BIM Project？",
        "如何按港標在 ACC Docs 搭建資料夾結構？",
    ),
    followups_en=(
        "What do Standards / Playbook / Docs mean in the answer?",
        "How do I start a Hong Kong BIM project?",
        "How do I set up ACC Docs folders for HK standards?",
    ),
)

_F_TRACK_MEANING = CannedAnswer(
    id="f_track_meaning",
    category="F",
    patterns=(
        _re(
            r"(Standards|Playbook|Docs|三轨|三軌|知识轨道|知識軌道).{0,20}"
            r"(代表|是什么|是什麼|什么意思|什麼意思|区别|區別|分别|分別)"
        ),
        _re(
            r"(什么是|什麼是|解释|解釋).{0,10}(Standards|Playbook|Product\s*Docs|三轨|三軌)"
        ),
        _re(
            r"(what\s+(do|does)|meaning\s+of|difference\s+between).{0,20}"
            r"(standards|playbook|docs).{0,20}(track|mean)"
        ),
        _re(r"(hybrid).{0,15}(四段|sections|标准要求|實施建議|实施建议)"),
    ),
    answer_zh_hans="""## 直接结论

界面上的三条 **Knowledge tracks** 是三套本地知识库；**hybrid** 回答常按四段把它们合在一起。它们不是「三种随机模型」，而是 **不同权威来源**。

## 三轨含义

| 轨道 | 本地资料 | 回答侧重点 |
|------|----------|------------|
| **Standards（hk_cde）** | CIC / DEVB / BD / LandsD 等港标语料 | 「标准要求什么」 |
| **Playbook** | HK CDE Spec（Buildings/Civil）落地说明书 | 「项目上建议怎么配」 |
| **Product Docs** | Autodesk Docs/ACC 帮助 | 「产品界面怎么操作」 |

## Hybrid 四段通常是

1. **标准要求** — 来自 Standards  
2. **实施建议** — 来自 Playbook  
3. **产品操作** — 来自 Docs  
4. **对齐与缺口** — 三者是否一致、缺什么

## 和界面数字的关系

轨道旁的数字是 **已索引检索块（chunks）数量**，表示库的规模，不是本轮引用条数。本轮实际用了哪几轨，看 Routing trace。

## 接下来可以这样问
""",
    answer_zh_hant="""## 直接結論

三條 **Knowledge tracks** 是三套本地知識庫；**hybrid** 常以四段綜合。它們代表不同權威來源，不是三種隨機模型。

| 軌道 | 側重 |
|------|------|
| Standards | 港標要求什麼 |
| Playbook | 專案建議怎麼配 |
| Docs | 產品怎麼操作 |

## 接下來可以這樣問
""",
    answer_en="""## Direct answer

The three **Knowledge tracks** are separate local corpora. **Hybrid** answers usually merge them into four sections. They are authority lanes—not three random models.

| Track | Focus |
|-------|--------|
| Standards (hk_cde) | What HK standards require |
| Playbook | How to land Specs on the project |
| Product Docs | How ACC/Docs UI works |

Hybrid sections: Standards → Playbook → Product steps → Alignment & gaps. Sidebar counts are indexed **chunk** totals, not citations for this turn.

## Ask next
""",
    followups_zh_hans=(
        "引用 [1][2] 是什么意思？会不会联网？",
        "符合 CIC 的 CDE 怎么在 ACC 落实？",
        "我该怎么提问才更容易得到有用答案？",
    ),
    followups_zh_hant=(
        "引用 [1][2] 是什麼意思？會不會聯網？",
        "符合 CIC 的 CDE 怎麼在 ACC 落實？",
        "我該怎麼提問才更容易得到有用答案？",
    ),
    followups_en=(
        "What do citations [1][2] mean? Does it go online?",
        "How can a CIC-aligned CDE be implemented in ACC?",
        "How should I phrase questions for better answers?",
    ),
)

_F_CITATIONS = CannedAnswer(
    id="f_citations_offline",
    category="F",
    patterns=(
        _re(
            r"(引用|出处|出處|\[1\]|来源|來源).{0,20}"
            r"(什么意思|什麼意思|是什么|是什麼|哪里|哪裡)"
        ),
        _re(r"(会不会|會不會|是否).{0,8}(联网|聯網|上网|上網|访问官网|訪問官網)"),
        _re(r"(资料|資料).{0,12}(从哪|從哪|来自|來自|本地|离线|離線)"),
        _re(
            r"(citation|reference|source).{0,20}(mean|from|offline|online|internet)"
        ),
        _re(r"(do\s+you|does\s+it).{0,15}(browse|access|online|internet|live\s+web)"),
    ),
    answer_zh_hans="""## 直接结论

答案里的 **[1][2]…** 是本轮检索命中的 **本地语料片段编号**，对应回答下方的来源列表（标题 + 原 Help/章节 URL 标记）。**运行时不联网**抓取 Autodesk 官网；URL 是入库时保存的出处，方便你对照，不是现场打开网页。

## 资料从哪来

1. 预先抓取 / 整理的 Markdown 语料（Docs 帮助、港标章节、Playbook Spec）。  
2. 切成 chunks 存进本机向量索引。  
3. 提问时只检索这些索引，再用本地 LLM 根据命中片段生成。

## 你应该怎么用引用

- 把 [n] 当作「这句话依据哪段资料」。  
- 若引用页看起来不相关，说明检索偏差——可换问法、换 corpus，或提高具体程度。  
- 「仅检索 / Retrieve only」模式可先看来源再决定是否生成。

## 接下来可以这样问
""",
    answer_zh_hant="""## 直接結論

**[1][2]…** 是本輪檢索命中的 **本地語料片段編號**。執行時 **不聯網**；URL 是入庫時的出處標記。

資料來自預先整理的 Markdown → chunks → 本機向量索引 → 本地 LLM 生成。

## 接下來可以這樣問
""",
    answer_en="""## Direct answer

Citations **[1][2]…** refer to **this turn’s retrieved local chunks**, listed under Sources. The assistant does **not** browse the live Autodesk Help site at runtime; URLs are provenance stored at ingest time.

Flow: curated Markdown → chunks → local vector index → local LLM grounded on hits.

## Ask next
""",
    followups_zh_hans=(
        "为什么有时会说「根据现有资料无法确认」？",
        "答案里的 Standards / Playbook / Docs 分别代表什么？",
        "Autodesk Docs 中单个文件最大可以多大？",
    ),
    followups_zh_hant=(
        "為什麼有時會說「根據現有資料無法確認」？",
        "答案裡的 Standards / Playbook / Docs 分別代表什麼？",
        "Autodesk Docs 中單個檔案最大可以多大？",
    ),
    followups_en=(
        "Why does it sometimes say it cannot confirm from materials?",
        "What do Standards / Playbook / Docs mean in answers?",
        "What is the maximum file size in Autodesk Docs?",
    ),
)

_F_CANNOT_CONFIRM = CannedAnswer(
    id="f_cannot_confirm",
    category="F",
    patterns=(
        _re(
            r"(为什么|為什麼|为何|為何).{0,12}"
            r"(无法确认|無法確認|不能确认|不能確認)"
        ),
        _re(r"(根据现有资料无法确认|根據現有資料無法確認).{0,20}(意思|原因|什么|什麼)"),
        _re(
            r"(cannot\s+confirm|unable\s+to\s+confirm).{0,30}(why|mean|meaning)"
        ),
        _re(r"(检索|檢索).{0,10}(太低|失败|失敗|没有资料|沒有資料)"),
    ),
    answer_zh_hans="""## 直接结论

出现 **「根据现有资料无法确认」**，表示：**本轮检索到的片段相似度不足，或与问题明显不对题**，系统按设定拒绝硬编，而不是「助手坏了」。

## 常见原因

1. 问题超出本地语料（未入库的产品功能、未收录条款）。  
2. 问法过短/过泛，向量没命中关键段。  
3. 选错轨道（例如要港标却锁在 docs）。  
4. 阈值限制：Docs 默认最低相似度约 0.55，过低会拒答。

## 你可以怎么做

- 补全场景与对象（Buildings/Civil、WIP/Shared、具体功能名）。  
- 改用 `hybrid` 或对应单轨再问。  
- 先问开局类标准问题，再问细则。  
- 用「仅检索」查看命中了哪些标题，再改写问题。

## 接下来可以这样问
""",
    answer_zh_hant="""## 直接結論

出現 **「根據現有資料無法確認」**，表示本輪檢索相似度不足或不對題，系統拒絕硬編。

可補全場景、換軌道（hybrid/單軌）、先開局再细则，或用僅檢索查看命中標題。

## 接下來可以這樣問
""",
    answer_en="""## Direct answer

**“Cannot confirm from available materials”** means retrieval similarity was too low or off-topic, so the system refused to invent an answer.

Common causes: out-of-corpus topics, vague wording, wrong track, or min-similarity threshold.

Try: add Buildings/Civil + object; switch corpus; ask a starter roadmap first; or retrieve-only to inspect hit titles.

## Ask next
""",
    followups_zh_hans=(
        "我该怎么提问才更容易得到有用答案？",
        "如何开始一个香港 BIM Project？",
        "WIP 是什么？",
    ),
    followups_zh_hant=(
        "我該怎麼提問才更容易得到有用答案？",
        "如何開始一個香港 BIM Project？",
        "WIP 是什麼？",
    ),
    followups_en=(
        "How should I phrase questions for better answers?",
        "How do I start a Hong Kong BIM project?",
        "What is WIP in the Hong Kong CDE?",
    ),
)


CANNED_ANSWERS: tuple[CannedAnswer, ...] = (
    # A — more specific patterns first
    _A_ACC_FIRST_STEP,
    _A_CDE_ROLLOUT_ORDER,
    _A_HK_VS_PLAIN,
    _A_KICKOFF_PREP,
    _A_START_PROJECT,
    # F
    _F_HOW_TO_ASK,
    _F_TRACK_MEANING,
    _F_CITATIONS,
    _F_CANNOT_CONFIRM,
    _F_CAPABILITIES,
)


def _render(entry: CannedAnswer, lang: str) -> tuple[str, list[str]]:
    if lang == "en":
        body, tips = entry.answer_en, entry.followups_en
    elif lang == "zh-Hant":
        body, tips = entry.answer_zh_hant, entry.followups_zh_hant
    else:
        body, tips = entry.answer_zh_hans, entry.followups_zh_hans

    lines = [body.rstrip(), ""]
    for index, tip in enumerate(tips, start=1):
        lines.append(f"{index}. {tip}")
    return "\n".join(lines).strip(), list(tips)


def match_canned_answer(
    question: str,
    *,
    answer_lang: str = "auto",
) -> CannedMatch | None:
    text = (question or "").strip()
    if not text:
        return None

    from rag.orchestrator.classify import (
        has_industry_signal,
        has_playbook_signal,
        has_product_signal,
    )

    for entry in CANNED_ANSWERS:
        if entry.max_chars and len(text) > entry.max_chars:
            # Keep long how-tos out of short meta intents (esp. capabilities).
            if entry.id == "f_capabilities":
                continue

        if entry.id == "f_capabilities" and (
            has_product_signal(text)
            or has_industry_signal(text)
            or has_playbook_signal(text)
        ):
            continue

        if any(ex.search(text) for ex in entry.exclude):
            continue

        if not any(p.search(text) for p in entry.patterns):
            continue

        lang = resolve_answer_language(text, answer_lang)
        answer, followups = _render(entry, lang)
        return CannedMatch(entry=entry, answer=answer, followups=followups)

    return None


def is_canned_question(question: str) -> bool:
    return match_canned_answer(question) is not None


def list_canned_catalog(*, lang: str = "zh-Hans") -> list[dict[str, str]]:
    """For UI / docs: id, category, sample follow-up tip."""
    rows: list[dict[str, str]] = []
    for entry in CANNED_ANSWERS:
        tip = {
            "en": entry.followups_en[0] if entry.followups_en else entry.id,
            "zh-Hant": (
                entry.followups_zh_hant[0]
                if entry.followups_zh_hant
                else entry.id
            ),
            "zh-Hans": (
                entry.followups_zh_hans[0]
                if entry.followups_zh_hans
                else entry.id
            ),
        }.get(lang, entry.id)
        rows.append(
            {
                "id": entry.id,
                "category": entry.category,
                "sample_next": tip,
            }
        )
    return rows
