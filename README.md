# HK BIM CDE Standard × ACC RAG

A local three-source RAG system that keeps **Hong Kong BIM / CDE standards**, an **ACC × HK implementation playbook**, and **Forma Data Management** product help (formerly Autodesk Docs) in separate indexes, then orchestrates single-track or hybrid answers by question intent.

Default CLI is `--corpus auto` (intent routing). Use `--corpus hybrid` to force all three tracks. Hybrid answers follow:

**Standards Requirements → Implementation Guidance → Product Steps → Alignment & Gaps**

## Demo

Watch a short walkthrough of the hybrid RAG in action:

https://github.com/user-attachments/assets/a55a3dec-eee8-4c38-9aef-855a1023afbc

If the player does not render in your GitHub client, open the file directly: [`assets/rag-demo.mp4`](assets/rag-demo.mp4).


## New

Based on the RAG, I created ACC skill to create CDE folder structure based on RAG result


https://github.com/user-attachments/assets/d215a582-a9a2-4c7a-a03b-119628a65bca




## Three source RAGs

The three tracks are **physically isolated** (separate Chroma collections / chunk stores). Embeddings are never merged into one collection. Hybrid mode only combines retrieved chunks after retrieval, with numbered citations.

| Track | ID | What it covers | Corpus / index |
|-------|------|----------------|----------------|
| **1. Standards** | `hk_cde` | Hong Kong industry standards (expanded CIC BIM corpus: General, MEP, UU, Object Guide, Statutory Plans, Dictionary, AM/FM & ZCP case studies, software appendices, BD ADM-19 / ADV-34, LandsD BIM-GIS) with chapter Markdown, authority metadata and alias routing. Production ingest scope=`high`; optional shadow `substantive` | `knowledge/industry/hk_cde/` → `.rag_data/industry_hk_cde/` |
| **2. Playbook** | `playbook` | ACC × HK implementation handbook: four-container CDE, naming, permissions, approvals, design collaboration, information requirements, and ACC Project Template (GC / Buildings) guidance | `knowledge/playbook/acc_hk_bim/` → `.rag_data/playbook_acc_hk/` |
| **3. Product (Forma Data Management)** | `docs` | Forma Data Management official help (formerly Autodesk Docs): folder organization, Naming Standard, permissions, Workflow, Project Template, Model Browser, and related product steps | crawled help → ingest → `.rag_data/` (docs main store) |

Each track also has its own **Query KB (route dictionary)**: maps colloquial / alias terms to preferred sections or URLs for pinning and query rewriting **before** vector search. Route entries themselves **do not** enter the LLM prompt.

```text
Source knowledge (Markdown / help docs)
        │
        ├─ ingest + chunk + embed ──► Chroma (content store)
        └─ build_query_kb ──────────► Route KB (routing only)
```

## System architecture

### Data plane (offline)

```mermaid
flowchart LR
  subgraph Sources["Source corpora"]
    HK["HK standards PDFs<br/>→ knowledge/industry/hk_cde"]
    PB["Playbook Markdown<br/>→ knowledge/playbook/acc_hk_bim"]
    DOCS["Forma Data Management help<br/>→ ingest corpus"]
  end

  subgraph Indexes["Isolated indexes (.rag_data)"]
    HK_C["hk_cde Chroma + chunks"]
    PB_C["playbook Chroma + chunks"]
    DOC_C["docs Chroma + chunks"]
    HK_R["hk_cde Route KB"]
    PB_R["playbook Route KB"]
    DOC_R["docs Route KB"]
  end

  HK --> HK_C
  HK --> HK_R
  PB --> PB_C
  PB --> PB_R
  DOCS --> DOC_C
  DOCS --> DOC_R
```

### Ask plane (online)

Entry points: `./start` / `ask.py` (CLI), `./start-ui` → `python -m web_hybrid.app` (primary Web UI), `./start-api` → protocol API on 8788, optional `streamlit_demo.py` → `HybridOrchestrator` (`rag/orchestrator/pipeline.py`).

Multi-turn (CLI / Web UI session memory only): recent turns rewrite the
follow-up into a **standalone retrieval query**, then classify + retrieve again.
Prior answers are untrusted context for wording only — facts come from this-turn chunks.

```mermaid
flowchart TD
  Q[User question] --> META{Capabilities help?}
  META -->|yes| HELP[capabilities_help<br/>no retrieve / no LLM]
  META -->|no| HIST{Session history?}
  HIST -->|yes follow-up| RW[rewrite_followup_query<br/>standalone query]
  HIST -->|no / standalone| CL
  RW --> CL[classify_intent<br/>capability + track signals]

  CL --> OOD{out_of_domain?}
  OOD -->|yes| REFUSE[Refuse in ask<br/>no Docs RAG]
  OOD -->|no| CORPUS

  CORPUS{--corpus}
  CORPUS -->|docs / hk_cde / playbook| SINGLE[Single-track retrieve<br/>+ capability rewrite / soft prefer]
  CORPUS -->|auto| ROUTE{Classifier track}
  CORPUS -->|hybrid| PARA
  ROUTE -->|docs / hk_cde / playbook| SINGLE
  ROUTE -->|hybrid / uncertain| PARA

  PARA[Parallel retrieve on 3 tracks] --> NLP[Optional NLP coarse + feature rerank]
  NLP --> PIN[Chunk pin / Docs prefer<br/>by capability]
  PIN --> MERGE[merge_triple_contexts<br/>numbered Docs / HK / Playbook]

  MERGE --> COMPOSE{structured_compose?}
  COMPOSE -->|folder / workflow| RULE[Rule-based 4-section answer]
  COMPOSE -->|other capabilities| LLM[generate_hybrid_answer<br/>4-section prompt + cites]

  RULE --> POLISH[Localized headers + polish]
  LLM --> VAL[validate_hybrid_answer]
  VAL -->|soft fail may retry| LLM
  POLISH --> OUT[Answer + citations]
  VAL --> OUT

  SINGLE --> GEN[generate_answer]
  GEN --> OUT
  HELP --> OUT
  REFUSE --> OUT
```

### Multi-turn follow-ups (session memory)

Interactive CLI (`./start` / `python ask.py` with no question) and the hybrid Web UI (`./start-ui`) keep an in-memory `ConversationSession` (not persisted across process restarts).

| Step | Behavior |
|------|----------|
| Rewrite | Recent ≤4 turns → standalone retrieval query (`rag/orchestrator/followup.py`) |
| Retrieve | Always re-run classify + RAG this turn; prior URLs are soft hints only (no hard lock) |
| Generate | Prior answers sit in `<conversation_context_untrusted>`; **facts only from this-turn chunks** |
| Reset | CLI `/clear`; Web UI **New conversation** |

History answers may be wrong: they resolve deixis (“那子文件夹呢？”) only and must not be cited as evidence. Eval: `python scripts/eval_conversation.py`.

### Retrieval path per track

```text
Query (capability-rewritten when available)
  → Query KB rewrite / boost (routing only)
  → Optional NLP coarse (BM25 candidate pool)
  → Vector + BM25 hybrid (RRF)
  → Optional NLP feature rerank
  → Top-K + token budget
  → Merge (hybrid) or generate (single-track)
```

### 1. Intent and meta Q&A

- **Capabilities help** (whole-utterance only, e.g. “what can you do” / bare “怎么用”): returns capability text only; `track=meta`; no retrieve, no Ollama. Business questions that merely contain “怎么用” (e.g. EMSD_Code) are **not** meta.
- **`classify_intent`**: detects a primary **capability** and track bias (`docs` / `hk_cde` / `playbook` / `hybrid` / `out_of_domain`), then drives retrieval budgets, conditional pinning, and Docs relevance filters. **Uncertain** intents default to **`hybrid`** (never `docs_default`). Capability alone does not force Docs-only retrieval for naming-style glossary questions.
- **Out of domain**: structural OOD (weather / invented codes like ZZ-99 / tax jokes) terminates in `ask()` with a refuse answer — never falls through to Docs RAG.
- **Semantic routing** (`RAG_SEMANTIC_ROUTER=on|shadow|off`, default **`on`**): local embedding index over multilingual route exemplars in `knowledge/orchestrator_routes.jsonl`. Semantic track scores are authoritative when confident; low confidence → hybrid. Regex remains a high-precision structural gate (product UI markers, small OOD list, Spec operational tokens such as `EMSD_Code`) — **not** an expanding BIM glossary. Prefer adding exemplars over `_INDUSTRY_PATTERNS` (see [`docs/adr-exemplar-not-regex.md`](docs/adr-exemplar-not-regex.md)). Use `shadow` only for A/B logging against legacy.
- **Retrieval-led queries**: hybrid / single-track search uses the user’s standalone question (+ optional lightweight semantic hint), not fixed English templates. Template text is reserved for true product+standards hybrid or low-score pin / retry paths.

Supported capabilities (single primary label; conflicts use priority order):

| Capability | Typical questions | Docs preference / pin |
|------------|-------------------|------------------------|
| `project_template` | ACC HK GC / project template | prefer `Configure_Templates_Docs` |
| `model_viewer` | Model Browser, filter RVT/IFC properties | hard pin `Model_Browser` + `Viewer_Settings_Files` |
| `permissions` | folder permissions | prefer `Folder_Permissions` |
| `naming` | naming standard / Information Container ID | Docs Naming Standard + HK / Playbook naming pins |
| `workflow` | approval workflow / Authorisation Gateway / HK-aligned workflows | prefer `Reviews_Create_Edit`; **rule compose** covers Action Upon Completion |
| `project_create` | create ACC project | prefer `Create_Project` |
| `folder` | folder structure / four CDE containers | conditional pin when retrieval weak or concept chunk; **rule compose** |

Notes:

- Bare glossary questions like “What is WIP?” stay on `hk_cde` and **do not** trigger folder pinning or structured compose.
- Multi-signal phrases prefer the more specific capability (e.g. “folder permissions” → `permissions`, “folder naming standard” → `naming`).
- Forced `--corpus docs|hk_cde|playbook|hybrid` **keeps** the detected capability and uses its template sub-queries on that track.

### 2. Single-track vs hybrid

| `--corpus` | Behavior |
|------------|----------|
| `auto` (**default**) | Pick track from classifier (product- vs standards- vs playbook-leaning; compound → hybrid) |
| `docs` / `hk_cde` / `playbook` | Retrieve only that content store + its Query KB; still applies capability rewrite / soft Docs prefer when detected |
| `hybrid` | Force parallel 3-track retrieve → merge → 4-section answer |

### 3. Hybrid merge and answer writing

1. **Parallel retrieval**: Docs / HK CDE / Playbook each run embedding + BM25 hybrid search with capability-specific queries when available.
2. **Capability pin / prefer** (conditional):
   - Pins (`folder`, `naming`, `model_viewer`): only when top-1 similarity is low or the wrong overview/concept chunk was retrieved.
   - Soft prefer (`permissions`, `project_create`, `project_template`, `workflow`): reorder known Docs GUIDs when retrieval is weak.
   - Folder Playbook fallback only accepts explicit WIP tree evidence; otherwise it falls back to normal retrieval (no arbitrary first hit).
3. **`merge_triple_contexts`**: builds a shared numbered context list (`[1]`…) and records which track each chunk came from for later validation.
4. **Answer priority**:
   - `folder` and `workflow` use **`structured_compose`**: rule-based four sections (reduces small-model drift; workflow answers correctly describe Docs **Action Upon Completion → Copy approved files / Update attributes**).
   - Otherwise **`generate_hybrid_answer`**: enforces the four-section structure; **Route KB never enters the prompt**.
5. **Validation (strict-out)**: Docs capability keyword prefilter drops overview / Power BI / “What’s New” noise; citation ownership is enforced (Standards→HK, Implementation→Playbook, Product→Docs). Authority overclaim and cross-track cites are **hard** fails; soft warnings may trigger one regenerate retry. Weak tracks are hedged to “cannot confirm” rather than invented steps. Chunks are labeled with `source_track` in the partitioned context.
6. **Language**: section headers follow the question language (EN / zh-Hans / zh-Hant).

### 4. Optional NLP coarse filter + feature rerank

Each track’s `HybridRetriever` can run a lightweight NLP layer **before/after** the usual vector + BM25 RRF path (enabled by default via env / CLI):

| Control | Default | Meaning |
|---------|---------|---------|
| `RAG_NLP_COARSE` / `--no-nlp-coarse` | on | BM25 pool before mixing |
| `RAG_NLP_RERANK` / `--no-nlp-rerank` | on | Feature re-score after RRF |

**When it helps:** noisier / colloquial / mixed questions, where keyword expand + rerank can surface the right annex-style pages.

**When it rarely changes anything:** clean capability-pinned questions (naming / folder permissions). Capability rewrite and GUID pins already dominate ranking.

```bash
python ask.py --corpus hybrid --show-retrieval-debug "your question"
python ask.py --corpus hybrid --no-nlp-coarse --no-nlp-rerank --show-retrieval-debug "your question"
```

`ask.py` also prints token usage (`context | prompt | completion | total`) to make context-budget A/B easier.

### Four-section answer contract

| Section (EN) | Localized aliases | Primary source |
|--------------|-------------------|----------------|
| Standards Requirements | 标准要求 / 標準要求 | `hk_cde` |
| Implementation Guidance | 实施建议 / 實施建議 | `playbook` |
| Product Steps | 产品操作 / 產品操作 | `docs` |
| Alignment & Gaps | 对齐与缺口 / 對齊與缺口 | Combined (fits + remaining gaps) |

## Evaluation

Frozen baseline comparison suite: [`eval/RESULTS.md`](eval/RESULTS.md).

`scripts/eval_hybrid.py` also asserts `expect_capability` from [`eval/hybrid_cases.jsonl`](eval/hybrid_cases.jsonl). Latest hybrid orchestration run:

| Metric | Result |
|--------|--------|
| Cases | 14 |
| Intent accuracy | **100%** (14/14) |
| Capability accuracy | **100%** (14/14) |
| DualRecall (Docs+HK) | **100%** (7/7 hybrid expects) |
| TripleRecall (+Playbook) | **100%** (7/7) |
| False hybrid (pure track stolen) | **0** |

HK coverage (SectionRecall) gate: R@1 ≥85%, R@3 ≥95%, DocumentRecall@1 = 100%, DEVB family R@1 ≥60%. Latest run: **106/106** SectionRecall@1.

```bash
python scripts/run_eval_suite.py
# pieces:
python scripts/eval_query_kb.py
python scripts/eval_conversation.py
python scripts/eval_generation_gate.py
python scripts/eval_docs.py
python scripts/eval_hk_cde.py
python scripts/eval_hk_cde_coverage.py
python scripts/eval_playbook_acc_hk.py
python scripts/eval_hybrid.py
python scripts/eval_hybrid_vs_single.py
# ask()-level routing contract (wide-in / OOD / meta):
python scripts/eval_ask_track.py
# latency (retrieve-only):
python scripts/benchmark_ask.py --corpus hk_cde
```

## Quick start

### Dependencies

- Python 3.11+
- [Ollama](https://ollama.com/) for local **embedding** (and default generation). Optional: [oMLX](https://omlx.ai/) for generation via `RAG_LLM_BACKEND=omlx`.
- Built indexes (HK + Playbook ship from committed Markdown; Docs requires your own help corpus)

```bash
cd /path/to/hk-bim-cde-standard-x-acc-rag
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Pull generation + embedding models
ollama pull qwen3.5:4b
ollama pull qwen3-embedding:0.6b

# First-time indexes for HK CDE + Playbook (no Docs crawl required)
bash scripts/bootstrap_indexes.sh
python -m rag.preflight
```

Fresh clones can answer Hong Kong standards questions immediately:

```bash
python ask.py --corpus hk_cde "What is WIP?"
```

Docs / full hybrid need Autodesk Docs help Markdown under `output/DOCS/` (copyright of Autodesk; obtain legally), then:

```bash
bash scripts/bootstrap_indexes.sh --with-docs
python -m rag.preflight --require-docs
```

### Ask questions

```bash
./start                                          # interactive multi-turn CLI; corpus=auto
./start-ui                                       # HK CDE Assistant Web UI → http://127.0.0.1:8787
./start-api                                      # retrieval protocol API → http://127.0.0.1:8788
./start-api retrieve "WIP 是什么"                # protocol retrieve (logs to SQLite)
./start-api gold                                 # labeled gold: track + recall@k
python ask.py "How should Hong Kong CDE folders be set up?"
python ask.py "file naming standard"
python ask.py "what can you do"
python ask.py "How to run HK-aligned approval workflows in ACC"
python ask.py "How do I view and filter BIM model properties in ACC against HK BIM review needs?"

# Interactive multi-turn REPL (session memory only; /clear resets)
python ask.py
# > 如何设置文件夹权限？
# > 那子文件夹呢？   # rewritten + re-retrieved; prior answer is not evidence

# Retrieval only + path debug
python ask.py --no-generate --show-retrieval-debug "permissions on folders"

# Single track (capability rewrite still applied when detected)
python ask.py --corpus hk_cde "WIP Shared Published"
python ask.py --corpus docs "Organize Files"
python ask.py --corpus playbook "01_WIP discipline folders"
python ask.py --corpus hybrid "How to configure ACC folder permissions for HK CDE"
```

Full CLI reference: [COMMANDS.md](COMMANDS.md). Default `--corpus` is **`auto`** (intent routing). Use `--corpus hybrid` to force all three tracks. Web UI port: `HYBRID_UI_PORT=8790 ./start-ui`.

### Rebuild indexes (summary)

```bash
# Fast path (committed HK + Playbook Markdown)
bash scripts/bootstrap_indexes.sh

# Docs product store (requires help HTML / corpus first)
python ingest.py --rebuild
python scripts/build_query_kb.py
python scripts/build_kb_index.py --rebuild

# Hong Kong standards store (production = high scope) — also covered by bootstrap
python scripts/inventory_hk_sources.py
python scripts/extract_hk_cde_pdfs.py
python scripts/extract_hk_bd_landsd.py
python scripts/ingest_industry_hk_cde.py --scope high --rebuild
python scripts/build_industry_query_kb.py
python scripts/build_industry_kb_index.py --rebuild
# Optional A/B: python scripts/compare_hk_indexes.py

# Playbook store — also covered by bootstrap
python scripts/ingest_playbook_acc_hk.py --rebuild
python scripts/build_playbook_query_kb.py
python scripts/build_playbook_kb_index.py --rebuild
```

PDF extraction and copyright notes: `knowledge/industry/hk_cde/README.md`. Official PDFs live under local `output/HK Standard/` (not committed by default).

## Repository layout

```text
ask.py / ingest.py / start / start-ui / start-api   CLI + Web UI + protocol API
web_hybrid/                  Primary Web UI (FastAPI + static) — ./start-ui
api/                         Retrieval protocol (FastAPI 8788 + CLI) — ./start-api
streamlit_demo.py            Optional Streamlit demo
rag/                         Retrieval, generation, track configs, orchestrator
knowledge/                   Versioned Markdown corpora + route KBs / exemplars
docs/                        Short ADRs (e.g. exemplar-not-regex)
scripts/                     Extract, ingest, eval, research scripts
eval/                        Evaluation cases (+ RESULTS.md baseline, ask_track)
tests/                       Unit tests (capability / pin / routing / corpus)
output/                      Crawl mirrors and official PDFs (local, gitignored)
.rag_data/                   Chroma / chunks (local, gitignored)
```

## Design principles

1. **Three separate stores**: standards, playbook, and product help have different semantics; one shared collection pollutes retrieval.
2. **Wide-in / strict-out**: rarely block the right corpus (uncertain → hybrid); enforce source separation after retrieval with labeled evidence + validation.
3. **Hybrid synthesizes after retrieve**: each track retrieves independently; then number-merge + four-section writing.
4. **Route ≠ context**: Query KB / route indexes only select chapters and rewrite queries; exemplars beat glossary regex growth.
5. **Capability-aware routing**: classify once, then rewrite, pin/prefer, and validate so Docs stays on actionable pages (not About / What’s New / Power BI drift). Capability ≠ track.
6. **Small-model friendly**: critical capabilities (`folder`, `workflow`) use structured compose / pinning to cut hallucination and outdated gap claims.
7. **Traceable**: `[n]` citations map to the merged chunk list so each claim can be checked by track.

## License / copyright

- **Software** (code, tests, eval scaffolding, self-authored playbook text): [MIT License](LICENSE).
- **Third-party standards and product help** (CIC / DEVB / BD / LandsD / Autodesk): **not** covered by MIT. Copyright remains with the original publishers. See [NOTICE](NOTICE).
- Extracted Markdown under `knowledge/industry/hk_cde/corpus/` is for local RAG use only; **do not redistribute official PDF packages** or treat extracted text as openly licensed unless you have separate permission from the rights holders.
