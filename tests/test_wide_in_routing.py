"""Wide-in / strict-out routing contracts (Phase 1–2)."""

from __future__ import annotations

from rag.orchestrator.capabilities_help import is_capabilities_help_question
from rag.orchestrator.classify import classify_intent_legacy, has_out_of_domain_signal


def test_meta_not_emsd_how_to() -> None:
    assert is_capabilities_help_question("怎么用")
    assert is_capabilities_help_question("你能做什么")
    assert not is_capabilities_help_question("EMSD_Code 怎么用")
    assert not is_capabilities_help_question("ACC Docs 怎么用")


def test_uncertain_falls_to_hybrid_not_docs_default() -> None:
    decision = classify_intent_legacy("Information Container ID")
    assert decision.track == "hybrid"
    assert "hybrid_uncertain" in decision.reason
    assert decision.track != "docs"


def test_product_only_still_docs() -> None:
    decision = classify_intent_legacy("如何设置文件夹权限")
    assert decision.track == "docs"
    assert decision.capability == "permissions"


def test_ood_patterns() -> None:
    assert has_out_of_domain_signal("明天香港天气")
    assert has_out_of_domain_signal("ZZ-99")
    assert classify_intent_legacy("明天香港天气").track == "out_of_domain"


def test_hybrid_uncertain_does_not_use_docs_template_as_sole_query() -> None:
    decision = classify_intent_legacy("Information Container ID")
    assert decision.track == "hybrid"
    # Standalone-led: product query should still contain the user terms
    assert "Information Container" in (decision.product_query or "")
    assert "Folder Permissions" not in (decision.product_query or "")
