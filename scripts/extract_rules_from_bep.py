#!/usr/bin/env python3
"""Extract BEP rules into rules_yaml (MVP).

For MVP, rules extraction can be done by:
1) user providing `--rules-yaml` directly (fast path), or
2) user providing `--bep-text` / `--bep-file`, then we ask local ollama to
   extract a YAML rules draft that follows the expected shape.

This script is intended for *read-only* use cases; it only prints rules.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from rag.config import get_config


def _read_bep_text_from_file(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        # MVP: join first N pages to control token usage.
        pages_text: list[str] = []
        # Avoid extremely large payloads.
        max_total_chars = 250_000
        total = 0
        for page_idx in range(min(len(reader.pages), 60)):
            text = reader.pages[page_idx].extract_text() or ""
            if not text.strip():
                continue
            if total >= max_total_chars:
                break
            pages_text.append(text)
            total += len(text)
        return "\n\n".join(pages_text)

    # For non-PDF types, treat as plain text.
    return path.read_text(encoding="utf-8", errors="ignore")


def _extract_yaml_block(text: str) -> str:
    # Try to recover YAML if the model wraps it in a code block.
    code_fence = re.search(r"```(?:yaml)?\s*(.*?)```", text, flags=re.S | re.I)
    if code_fence:
        return code_fence.group(1).strip()
    return text.strip()


def _extract_rules_via_ollama(*, bep_text: str, answer_lang: str) -> str:
    # Local ollama integration reused from rag/generation.py patterns.
    import ollama

    config = get_config()
    client = ollama.Client(
        host=config.models.ollama_host,
        timeout=config.models.request_timeout_seconds,
        trust_env=False,
    )

    if answer_lang == "en":
        system = (
            "You are an ACC × HK CDE BEP rules extractor. "
            "Convert BEP requirements into a single YAML document called rules_yaml. "
            "Follow this schema shape when applicable; omit layers that BEP does not mention. "
            "Rules must include `source` fields pointing to BEP sections/chapters if possible. "
            "Return ONLY the YAML document, without markdown fences or explanations."
        )
        user = (
            "Extract rules_yaml from the following BEP text.\n\n"
            "Expected schema (MVP):\n"
            "project_rules:\n"
            "  folder_structure:\n"
            "    required_paths: [string, ...]\n"
            "    source: string\n"
            "  naming_standard:\n"
            "    require_conforming: boolean\n"
            "    source: string\n"
            "  file_metadata:\n"
            "    required_fields: [string, ...]\n"
            "    source: string\n"
            "  model_element_properties:\n"
            "    required_by_category:\n"
            "      CategoryName: [PropertyName, ...]\n"
            "    source: string\n\n"
            f"BEP text:\n{bep_text[:120_000]}"
        )
    else:
        system = (
            "你是 ACC × HK CDE 的 BEP 规则抽取器。"
            "请把 BEP 的要求转换为一个单独的 YAML 文档 rules_yaml。"
            "当 BEP 未提及时，必须省略对应层级（不要用默认模板补齐）。"
            "尽量在每条规则上提供 `source`（例如 BEP 第几节/附录/条款）。"
            "只输出 YAML 文档本身，不要输出 Markdown 代码块或解释。"
        )
        user = (
            "请从下述 BEP 文本抽取 rules_yaml。\n\n"
            "预期 schema（MVP）：\n"
            "project_rules:\n"
            "  folder_structure:\n"
            "    required_paths: [string, ...]\n"
            "    source: string\n"
            "  naming_standard:\n"
            "    require_conforming: boolean\n"
            "    source: string\n"
            "  file_metadata:\n"
            "    required_fields: [string, ...]\n"
            "    source: string\n"
            "  model_element_properties:\n"
            "    required_by_category:\n"
            "      CategoryName: [PropertyName, ...]\n"
            "    source: string\n\n"
            f"BEP 文本（已截断以控制 token）：\n{bep_text[:120_000]}"
        )

    resp = client.chat(
        model=config.models.generation_model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        think=False,
        options={"temperature": 0.0, "num_predict": 900},
    )
    content = resp.get("message", {}).get("content") or resp.get("content") or ""
    return _extract_yaml_block(str(content))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Extract BEP rules into rules_yaml")
    parser.add_argument("--bep-text", help="Paste BEP text")
    parser.add_argument("--bep-file", help="Path to BEP file (PDF or text)")
    parser.add_argument("--rules-yaml", help="Provide rules_yaml directly (skip extraction)")
    parser.add_argument("--lang", choices=["auto", "en", "zh-Hans", "zh-Hant"], default="auto")
    args = parser.parse_args(argv)

    answer_lang = "en" if args.lang in {"auto", "en"} else "zh"
    if args.lang == "zh-Hant":
        answer_lang = "zh"

    if args.rules_yaml and (args.bep_text or args.bep_file):
        print(
            "Error: provide either --rules-yaml OR (bep-text/bep-file), not both.",
            file=sys.stderr,
        )
        return 2

    if args.rules_yaml:
        rules_text = args.rules_yaml.strip()
    else:
        bep_text = args.bep_text or ""
        if args.bep_file:
            path = Path(args.bep_file).expanduser().resolve()
            if not path.is_file():
                print(f"Error: BEP file not found: {path}", file=sys.stderr)
                return 2
            bep_text = _read_bep_text_from_file(path)
        if not bep_text.strip():
            print("Error: provide --bep-text or --bep-file (or --rules-yaml).", file=sys.stderr)
            return 2

        rules_text = _extract_rules_via_ollama(bep_text=bep_text, answer_lang=answer_lang)

    # Validate it parses as YAML; do not enforce full schema in MVP.
    try:
        loaded = yaml.safe_load(rules_text)
    except Exception as exc:
        print(f"Error: extracted rules_yaml is not valid YAML: {exc}", file=sys.stderr)
        return 1

    # Print the normalized YAML back to stdout.
    print(yaml.safe_dump(loaded, sort_keys=False, allow_unicode=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

