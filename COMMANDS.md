# ACC × 港标 RAG — 指令手册

本地三轨 RAG（Docs / 香港 CDE / Playbook）的全部常用命令。  
项目根目录：任意含 `ask.py` 的路径（下文以 `<项目根>` 表示）。

---

## 0. 环境准备（每次开始）

```bash
cd <项目根>
source .venv/bin/activate          # Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt    # 首次或依赖变更时
```

检查 Ollama、依赖与三轨索引：

```bash
ollama serve                       # 若服务未启动
ollama pull qwen3-embedding:0.6b
ollama pull qwen3.5:4b
bash scripts/bootstrap_indexes.sh  # 首次：构建 HK + Playbook（无需 Docs）
python -m rag.preflight            # Docs 可选；hybrid/docs 加 --require-docs
```

---

## 1. 问答（最常用）

入口：`ask.py`  
**默认** `--corpus auto`**（按意图分流；复合问会进 hybrid）**。

```bash
# 默认 auto：编排分流（产品+港标 → hybrid 三轨）
python ask.py "怎么按港标在 ACC 配置文件夹结构"
# 强制三轨：
# python ask.py --corpus hybrid "…"

# 能力说明（不检索）
python ask.py "你可以做什么"

# 交互模式（不传问题）——支持多轮追问
python ask.py
# 输入问题；空行 / exit / quit / q 退出
# /clear 清空会话历史（下一问作为独立首轮）
# 追问时：历史只用于理解指代；每轮重新检索；事实只来自本轮来源
```

### 1.0 Streamlit 演示界面

```bash
source .venv/bin/activate
pip install -r requirements.txt   # 需含 streamlit
streamlit run streamlit_demo.py
```

浏览器打开后：可切换 English / 中文界面；侧栏可选 Answer language；支持多轮聊天追问。  
点示例或输入问题；侧栏 **New conversation** 清空会话。  
hybrid 答案按四段卡片展示；每轮展示独立检索问题与本轮来源。  
证据边界：历史答案不可信，仅用于指代；每轮重新检索。  

### 1.0b HK CDE Assistant Web UI（独立于 Streamlit）

浅色三轨 routing 界面：

```bash
# 推荐：一键启动（有别于 ./start 的 CLI）
./start-ui

# 或手动：
source .venv/bin/activate
pip install -r requirements.txt   # 需含 fastapi / uvicorn
python -m web_hybrid.app
```

浏览器打开：http://127.0.0.1:8787  
左侧展示三轨 chunk 规模；「试试这些问题」每次显示 3 条，可点「换一批」从问题库抽样。  
问题库：`knowledge/demo_question_bank.json`（中英双语）。  
与 Streamlit 共用同一套 `HybridOrchestrator`，互不影响。  
端口占用时可设：`HYBRID_UI_PORT=8790 ./start-ui`

### 1.0c 本地检索协议 API（与 UI 分开）

```bash
# 推荐：一键入口（有别于 ./start 的 CLI、./start-ui 的演示界面）
./start-api                         # 启动 http://127.0.0.1:8788
./start-api retrieve "WIP 是什么"   # 只检索（写 SQLite 日志）
./start-api ask "如何设置文件夹权限"
./start-api gold                    # gold：headline 路由 / Recall@k / MRR（不含追问）
./start-api harvest                 # 未标注问法写入 SQLite（生产日志侧）
./start-api logs-analyze            # 挖空召回 / 长尾 / 延迟，提出回灌候选
./start-api logs                    # 最近请求日志
./start-api health

# 或手动：
uvicorn api.app:app --host 127.0.0.1 --port 8788
# python -m api retrieve "WIP 是什么"
```

`GET /health` · `POST /v1/retrieve`（只检索）· `POST /v1/ask`（检索+生成）· `GET /v1/logs?limit=20`（本地请求日志）。端口 8788，避免与 UI 的 8787 冲突。日志写入 `.rag_data/query_logs.sqlite`。换端口：`RAG_API_PORT=8791 ./start-api`。

评测多轮改写与重检索：

```bash
python scripts/eval_conversation.py
pytest tests/test_conversation.py -q
```

生成质量门禁（默认无 LLM，仅 fixture）：

```bash
python scripts/eval_generation_gate.py
# 可选：需要 Ollama
# python scripts/eval_generation_gate.py --live
```

---

### 1.1 `--corpus` 语料轨


| 值          | 含义                                                 |
| ---------- | -------------------------------------------------- |
| `auto`     | **默认**。意图分流：产品→docs / 港标→hk_cde / 实施→playbook / 复合→hybrid |
| `hybrid`   | 强制三轨并行检索并作四段答                               |
| `docs`     | 仅 Forma Data Management 帮助（原 Autodesk Docs）      |
| `hk_cde`   | 仅香港 CDE / CIC / DEVB / BD / LandsD                 |
| `playbook` | 仅 ACC×港标实施手册                                       |


```bash
python ask.py --corpus auto "WIP 是什么"
python ask.py --corpus docs "如何创建文件夹"
python ask.py --corpus hk_cde "ADM-19 关于从BIM模型提取信息的规定"
python ask.py --corpus playbook "Buildings九段命名 Revision 能不能写进文件名"
python ask.py --corpus playbook "Civil LandsD 提交包最少要有什么"
python ask.py --corpus hybrid "符合港标的审批流怎么在 ACC 做"
```



### 1.2 其他参数


| 参数                               | 说明                               |
| -------------------------------- | -------------------------------- |
| `--top-k N`                      | 每轨返回上下文条数（hybrid 默认 Docs=2、其它=1） |
| `--no-generate`                  | 只检索、不调用 LLM（预检来源）                |
| `--show-context`                 | 打印检索到的上下文摘要                      |
| `--show-retrieval-debug`         | 打印编排意图、检索路径、校验警告                 |
| `--lang auto|en|zh-Hans|zh-Hant` | 回答语言（默认 `auto` 跟提问）              |


```bash
python ask.py --no-generate "怎么按港标在 ACC 配置文件夹结构"
python ask.py --show-context --show-retrieval-debug "设置权限"
python ask.py --lang zh-Hans --top-k 3 "命名标准怎么配"
```

---



## 2. 重建索引（语料变更后）

按轨执行。改语料后至少重建受影响的轨。

### 2.1 Docs 产品轨

```bash
python ingest.py --rebuild          # 完整重建 Chroma
python ingest.py --dry-run          # 只切分，不写向量
python scripts/build_query_kb.py    # 生成 Docs 路由 KB 种子
python scripts/build_kb_index.py --rebuild
```



### 2.2 香港 CDE（行业轨）

```bash
# 从 PDF 抽章节（源在 output/HK Standard/）
python scripts/extract_hk_cde_pdfs.py
python scripts/extract_hk_cde_pdfs.py --force   # 忽略哈希强制重抽

# BD ADM-19 / ADV-34 / LandsD BIM-GIS 补充
python scripts/extract_hk_bd_landsd.py
python scripts/extract_hk_bd_landsd.py --dry-run

# CIC 模板字段 D1–D9
python scripts/extract_hk_templates.py

# 完整性门禁（ingest 前必须通过）
python scripts/validate_hk_extract_completeness.py
python scripts/validate_hk_extract_completeness.py --acknowledge-quality

# 向量索引（默认仅 priority=high）
python scripts/ingest_industry_hk_cde.py --rebuild
python scripts/ingest_industry_hk_cde.py --rebuild --all      # 含 normal
python scripts/ingest_industry_hk_cde.py --dry-run
python scripts/ingest_industry_hk_cde.py --skip-validation

# 路由 KB
python scripts/build_industry_query_kb.py
python scripts/build_industry_kb_index.py --rebuild
```



### 2.3 Playbook（实施手册轨）

```bash
python scripts/build_playbook_query_kb.py
python scripts/ingest_playbook_acc_hk.py --rebuild
python scripts/ingest_playbook_acc_hk.py --dry-run
python scripts/build_playbook_kb_index.py --rebuild
```



### 2.4 三轨一键重建（参考）

```bash
source .venv/bin/activate

python ingest.py --rebuild
python scripts/build_query_kb.py
python scripts/build_kb_index.py --rebuild

python scripts/extract_hk_cde_pdfs.py
python scripts/extract_hk_bd_landsd.py
python scripts/extract_hk_templates.py
python scripts/validate_hk_extract_completeness.py
python scripts/ingest_industry_hk_cde.py --rebuild
python scripts/build_industry_query_kb.py
python scripts/build_industry_kb_index.py --rebuild

python scripts/build_playbook_query_kb.py
python scripts/ingest_playbook_acc_hk.py --rebuild
python scripts/build_playbook_kb_index.py --rebuild
```

---



## 3. 评测

一键跑全套并写入 `eval/RESULTS.md`：

```bash
python scripts/run_eval_suite.py
```

分项：

```bash
python scripts/eval_hk_cde.py
python scripts/eval_hk_cde.py --cases eval/hk_cde_cases.jsonl

python scripts/eval_hybrid.py
python scripts/eval_hybrid.py --generate   # 额外检查 hybrid 生成结构（慢）
python scripts/eval_hybrid.py --cases eval/hybrid_cases.jsonl

python scripts/eval_hybrid_vs_single.py    # hybrid vs 强制单轨覆盖率对比
python scripts/eval_playbook_acc_hk.py
python scripts/eval_playbook_acc_hk.py --cases eval/playbook_acc_hk_cases.jsonl

python scripts/eval_query_kb.py
python scripts/eval_query_kb.py --cases eval/query_kb_cases.jsonl

python scripts/eval_conversation.py   # 多轮追问改写 + 重检索证据边界
python scripts/eval_conversation.py --cases eval/conversation_cases.jsonl

python scripts/build_orchestrator_route_index.py --rebuild   # 语义路由索引
python scripts/eval_capability_routing.py   # semantic vs legacy A/B（需先 build 路由索引）
python scripts/eval_capability_routing.py --cases eval/capability_routing_cases.jsonl

python eval/eval_gold.py                         # gold：路由 + Recall@k + MRR
# 等价：./start-api gold
# GOLD_EVAL_URL=http://127.0.0.1:8788 python eval/eval_gold.py
# headline 不含 conversation（「那子文件夹呢？」这类无上文追问）
# hybrid 额外报 evidence hit-rate（0/2、1/2、2/2），不只看 AND pass/fail
# misses 分 [known_fail] / [new] / [conversation]，别把已知失败读成新退化
# eval_class=lang_swap：中文问 hk_cde、英文问 playbook，压测路由是否拿语言当捷径
python eval/harvest_unlabeled.py                 # 未标注流量 → SQLite
python eval/analyze_logs.py                      # 生产日志模式挖掘
# 等价：./start-api harvest && ./start-api logs-analyze
# RAG_SEMANTIC_ROUTER=on|shadow|off  切换语义路由模式（默认 shadow）
# RAG_SUGGEST_FOLLOWUPS=true|false   答后显示追问建议（默认 true）
```

结果摘要：[`eval/RESULTS.md`](eval/RESULTS.md)  
对比证明：跨域问题上单轨 Dual/TripleRecall=0%，hybrid=100%。

Pytest（切分 / 入库 / KB 等单元测试）：

```bash
pytest tests/ -q
```

---



## 4. 模型对比与调试

```bash
# 同一检索结果对比多个本地 LLM
python compare_models.py "怎么创建文件夹"
python compare_models.py --models "gemma3:1b,qwen3.5:4b" "设置权限"
python compare_models.py --file questions.txt --top-k 3 --show-retrieval-debug
```

Docs / 检索研究辅助：

```bash
python scripts/research_corpus.py
python scripts/research_corpus.py --output-dir knowledge/research

python scripts/research_retrieval.py
python scripts/research_retrieval.py --queries path/to/queries.txt --output out.jsonl

python scripts/research_external.py
python scripts/research_external.py --pages-index ... --output ...

python scripts/merge_kb_candidates.py
```

---



## 5. 爬虫（语料采集，非问答）

详见根目录原 `README.md`（爬虫教程）。简要：

```bash
# 通用 HTML 文档站
python download_help_docs.py "https://example.com/docs/"
python download_help_docs.py "URL" -n 50 -d 1 -f markdown --base "URL前缀"

# Autodesk Help（需 Playwright）
pip install playwright && playwright install chromium
python download_autodesk_help.py "https://help.autodesk.com/view/DOCS/ENU/"
```

Docs 语料默认来自 `output/DOCS/DOCS_help_*.md`（由 `RAG_FILE_GLOB` 控制）。

---



## 6. 常用环境变量

三轨共用（Docs / 行业 / Playbook 多数继承）：


| 变量                       | 默认                       | 含义                |
| ------------------------ | ------------------------ | ----------------- |
| `OLLAMA_HOST`            | `http://127.0.0.1:11434` | Ollama 地址（embedding 始终走这里） |
| `RAG_LLM_BACKEND`        | `ollama`                 | 生成后端：`ollama` 或 `omlx` |
| `RAG_OPENAI_BASE_URL`    | `http://127.0.0.1:8000/v1` | oMLX / OpenAI 兼容地址（仅生成） |
| `RAG_OPENAI_API_KEY`     | `omlx`                   | oMLX 占位 key，本机一般随意 |
| `RAG_EMBEDDING_MODEL`    | `qwen3-embedding:0.6b`   | 向量模型              |
| `RAG_LLM_MODEL`          | `qwen3.5:4b`             | 生成模型（oMLX 须改成它列表里的名字） |
| `RAG_CHUNK_TOKENS`       | `600`                    | 切块目标 token        |
| `RAG_CHUNK_OVERLAP`      | `100`                    | 切块重叠              |
| `RAG_TOP_K`              | `3`                      | 单轨默认 top-k        |
| `RAG_MAX_CONTEXT_TOKENS` | `2000`                   | 喂给 LLM 的上下文上限     |
| `RAG_MIN_SIMILARITY`     | Docs `0.55` / 其它轨或不同     | 最低向量相似度           |
| `RAG_DATA_DIR`           | `.rag_data`              | Docs 索引目录         |
| `RAG_COLLECTION`         | `autodesk_docs`          | Docs collection 名 |


Playbook 专用示例：`PLAYBOOK_CORPUS_DIR`、`PLAYBOOK_DATA_DIR`、`PLAYBOOK_COLLECTION`、`PLAYBOOK_KB_*`。  
行业轨：`INDUSTRY_*` / 见 `rag/industry_hk/config.py`。

临时指定模型：

```bash
RAG_LLM_MODEL=qwen3.5:4b python ask.py "问题"

# 生成改走 oMLX（embedding 仍用 Ollama，不必重建索引）
# 先确认 oMLX 已启动，且 RAG_LLM_MODEL 是 oMLX 里的模型名（curl :8099/v1/models）
# Qwen 模型须关 thinking：代码已传 chat_template_kwargs.enable_thinking=false；
# 若 oMLX 模型设置里 enable_thinking 勾了 force，需在 app 里取消 force 锁。
RAG_LLM_BACKEND=omlx RAG_OPENAI_BASE_URL=http://127.0.0.1:8099/v1 RAG_LLM_MODEL='Qwen3.5-4B-MLX-4bit' python ask.py "WIP 是什么"
# 或：
# RAG_LLM_BACKEND=omlx RAG_LLM_MODEL='你的oMLX模型名' ./start-ui
```

---



## 7. 数据目录一览


| 路径                                      | 内容                       |
| --------------------------------------- | ------------------------ |
| `knowledge/query_kb.jsonl`              | Docs 路由 KB               |
| `knowledge/industry/hk_cde/corpus/`     | 港标 Markdown 语料           |
| `knowledge/playbook/acc_hk_bim/corpus/` | Playbook 语料（HK CDE Spec Buildings/Civil） |
| `output/HK CDE Spec/`                    | 实际项目说明书源（Buildings / Civil） |
| `.rag_data/`                            | Docs chunks + Chroma     |
| `.rag_data/industry_hk_cde/`            | 港标索引                     |
| `.rag_data/playbook_acc_hk/`            | Playbook 索引              |
| `output/HK Standard/`                   | 港标 PDF 源（含 `BD_LandsD/`） |
| `output/DOCS/`                          | Docs 爬取原文                |
| `eval/*.jsonl`                          | 评测用例                     |


---



## 8. 推荐日常用法

```bash
# 日常问答（默认 auto：意图分流；复合问会进 hybrid）
python ask.py "你的问题"

# 纯标准（更快、不凑产品页）
python ask.py --corpus hk_cde "香港 BIM standard 有什么要求"

# 答得怪时先看检索再决定
python ask.py --no-generate --show-retrieval-debug "问题"

# 改完 playbook MD 后
python scripts/build_playbook_query_kb.py
python scripts/ingest_playbook_acc_hk.py --rebuild
python scripts/build_playbook_kb_index.py --rebuild
```

---



## 9. 脚本索引（按文件）


| 脚本                                                 | 作用               |
| -------------------------------------------------- | ---------------- |
| `ask.py`                                           | 问答入口             |
| `ingest.py`                                        | Docs 向量索引        |
| `compare_models.py`                                | 多 LLM 对比         |
| `python -m rag.preflight`                          | 三轨语料/索引/Ollama 预检 |
| `scripts/bootstrap_indexes.sh`                     | 一键构建 HK+Playbook 索引 |
| `scripts/extract_hk_cde_pdfs.py`                   | 港标主 PDF 抽取       |
| `scripts/extract_hk_bd_landsd.py`                  | BD/LandsD PDF 抽取 |
| `scripts/extract_hk_templates.py`                  | D1–D9 模板字段       |
| `scripts/validate_hk_extract_completeness.py`      | 港标抽取门禁           |
| `scripts/ingest_industry_hk_cde.py`                | 港标向量索引           |
| `scripts/ingest_playbook_acc_hk.py`                | Playbook 向量索引    |
| `scripts/build_*_query_kb.py`                      | 生成路由种子 jsonl     |
| `scripts/build_*_kb_index.py`                      | 路由向量索引           |
| `scripts/eval_*.py`                                | 评测               |
| `scripts/research_*.py` / `merge_kb_candidates.py` | Docs/KB 研究辅助     |
| `download_help_docs.py`                            | 通用爬虫             |
| `download_autodesk_help.py`                        | Autodesk 爬虫      |


任意脚本可加 `-h` / `--help` 查看最新参数。