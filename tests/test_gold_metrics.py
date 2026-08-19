"""Pure metrics for gold eval — routing / Recall@k / MRR (no index)."""

from __future__ import annotations

from eval.gold_metrics import (
    evidence_hit_rate,
    evidence_hits,
    evidence_mrr,
    evidence_ranks,
    first_relevant_rank,
    is_headline_case,
    recall_at_k,
    reciprocal_rank,
    suggest_failure_mode,
    track_ok,
)


def _chunk(track: str, url: str, score: float = 0.5) -> dict:
    return {
        "track": track,
        "source_url": url,
        "source_file": "",
        "score": score,
    }


def test_recall_and_mrr_first_rank():
    chunks = [
        _chunk("docs", "https://help.autodesk.com/view/DOCS/ENU/?guid=Share_files"),
        _chunk("docs", "https://help.autodesk.com/view/DOCS/ENU/?guid=Folder_Permissions"),
    ]
    expect = [{"track": "docs", "match": "Folder_Permissions"}]
    ranks = evidence_ranks(chunks, expect)
    assert ranks == [2]
    assert recall_at_k(ranks)
    assert first_relevant_rank(ranks) == 2
    assert reciprocal_rank(2) == 0.5
    assert evidence_mrr(ranks) == 0.5


def test_recall_miss_zero_mrr():
    chunks = [_chunk("playbook", "playbook://acc_hk_bim/11_buildings_folders_permissions")]
    expect = [{"track": "docs", "match": "Organize"}]
    ranks = evidence_ranks(chunks, expect)
    assert ranks == [None]
    assert not recall_at_k(ranks)
    assert reciprocal_rank(first_relevant_rank(ranks)) == 0.0


def test_hybrid_partial_evidence():
    chunks = [
        _chunk("playbook", "playbook://acc_hk_bim/11_buildings_folders_permissions"),
        _chunk("docs", "https://help.autodesk.com/view/DOCS/ENU/?guid=Folder_Permission_Report"),
    ]
    expect = [
        {"track": "playbook", "match": "folders_permissions"},
        {"track": "docs", "match": "Organize"},
    ]
    ranks = evidence_ranks(chunks, expect)
    assert ranks == [1, None]
    assert not recall_at_k(ranks)
    assert evidence_hits(ranks) == (1, 2)
    assert evidence_hit_rate(ranks) == 0.5
    assert first_relevant_rank(ranks) == 1
    assert evidence_mrr(ranks) == 0.5


def test_match_any_or_within_one_expect():
    chunks = [
        _chunk(
            "hk_cde",
            "hk_cde://devb_harmonisation_v3/devb_harmonisation_v3_federation_and_bim_model_naming",
        )
    ]
    expect = [
        {
            "track": "hk_cde",
            "match": "devb_harmonisation",
            "match_any": ["federation", "loin", "naming"],
        }
    ]
    assert recall_at_k(evidence_ranks(chunks, expect))
    intro = [
        _chunk(
            "hk_cde",
            "hk_cde://devb_harmonisation_v3/devb_harmonisation_v3_executive_summary",
        )
    ]
    assert not recall_at_k(evidence_ranks(intro, expect))


def test_suggest_routing_error():
    mode = suggest_failure_mode(
        query="How to create a transmittal in ACC Docs",
        expect_track="docs",
        predicted_track="playbook",
        expect_recall=[{"track": "docs", "match": "Transmittal"}],
        chunks=[_chunk("playbook", "playbook://x")],
        ranks=[None],
    )
    assert mode == "routing_error"


def test_headline_excludes_conversation():
    assert is_headline_case("retrieval")
    assert is_headline_case("lang_swap")
    assert is_headline_case(None)
    assert not is_headline_case("conversation")


def test_accept_tracks_counts_hybrid_as_routing_ok():
    assert track_ok("hybrid", "hk_cde", ["hybrid"])
    assert not track_ok("docs", "hk_cde", ["hybrid"])
    assert track_ok("hk_cde", "hk_cde", ["hybrid"])
    mode = suggest_failure_mode(
        query="港标权限条款",
        expect_track="hk_cde",
        predicted_track="hybrid",
        expect_recall=[{"track": "hk_cde", "match": "4_5_cde_security"}],
        chunks=[
            {
                "track": "hk_cde",
                "source_url": "hk_cde://cicbims_2024/cicbims_2024_4_5_cde_security",
                "source_file": "",
            }
        ],
        ranks=[1],
        accept_tracks=["hybrid"],
    )
    assert mode is None
