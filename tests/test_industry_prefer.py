"""Overview pins must not steal hybrid how-to rank-1."""

from __future__ import annotations

from rag.orchestrator.industry_prefer import prefer_industry_chunks
from rag.retrieval import RetrievedChunk


def _chunk(url: str, *, score: float) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=url,
        title=url.rsplit("/", 1)[-1],
        source_url=url,
        source_file="",
        page_index=0,
        line_start=0,
        product="hk_cde",
        chunk_index=0,
        chunk_count=1,
        token_count=500,
        text="body",
        score=score,
    )


def test_folder_howto_does_not_pin_cic_introduction() -> None:
    intro = _chunk("hk_cde://cicbims_2024/cicbims_2024_introduction", score=1.0)
    wip = _chunk(
        "hk_cde://cicbims_2024/cicbims_2024_4_2_1_work_in_progress_wip",
        score=0.4,
    )
    out = prefer_industry_chunks(
        "怎么按港标在 ACC 配置文件夹结构",
        [intro, wip],
        chunks_path=None,
    )
    assert out[0].source_url == wip.source_url
    assert intro.source_url in {chunk.source_url for chunk in out}


def test_true_cic_overview_still_prefers_introduction() -> None:
    intro = _chunk("hk_cde://cicbims_2024/cicbims_2024_introduction", score=0.2)
    other = _chunk("hk_cde://cic_uu_2021/cic_uu_2021_1_4_field_verification", score=0.9)
    out = prefer_industry_chunks(
        "I want to know more about CIC Standard, can you tell me",
        [other, intro],
        chunks_path=None,
    )
    assert out[0].source_url == intro.source_url


def test_devb_overview_pins_exclude_naming_chapter() -> None:
    from rag.orchestrator.industry_prefer import DEVB_OVERVIEW_URL_PARTS

    assert any("executive_summary" in part for part in DEVB_OVERVIEW_URL_PARTS)
    assert not any("federation_and_bim_model_naming" in part for part in DEVB_OVERVIEW_URL_PARTS)
