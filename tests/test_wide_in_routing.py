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


def test_ood_absurd_venue_beats_product_verb() -> None:
    from rag.orchestrator.classify import classify_intent

    assert has_out_of_domain_signal("火星上怎么建项目")
    assert classify_intent_legacy("火星上怎么建项目").track == "out_of_domain"
    assert classify_intent("火星上怎么建项目").track == "out_of_domain"
    # Real product create must not be swept into OOD.
    assert classify_intent("如何在ACC创建项目").track == "docs"


def test_folder_structure_not_stolen_by_semantic_permissions() -> None:
    from rag.orchestrator.classify import classify_intent

    decision = classify_intent("怎么按港标在 ACC 配置文件夹结构")
    assert decision.track == "hybrid"
    assert decision.capability == "folder"


def test_industry_howto_not_product_from_bare_zenmezuo() -> None:
    from rag.orchestrator.classify import classify_intent

    decision = classify_intent("地下管线 BIM 标准怎么做现场核实")
    assert decision.track == "hk_cde"
    assert decision.track != "hybrid"


def test_hybrid_uncertain_does_not_use_docs_template_as_sole_query() -> None:
    decision = classify_intent_legacy("Information Container ID")
    assert decision.track == "hybrid"
    # Standalone-led: product query should still contain the user terms
    assert "Information Container" in (decision.product_query or "")
    assert "Folder Permissions" not in (decision.product_query or "")


def test_docs_product_not_stolen_by_semantic_playbook() -> None:
    from rag.orchestrator.classify import classify_intent

    transmittal = classify_intent("How to create a transmittal in ACC Docs")
    assert transmittal.track == "docs"
    browsers = classify_intent(
        "What browsers are supported for Autodesk Construction Cloud?"
    )
    assert browsers.track == "docs"
    filesize = classify_intent("文件最大可以多大")
    assert filesize.track == "docs"
    auc = classify_intent("Action Upon Completion 怎么设")
    assert auc.track == "docs"


def test_housing_harmonisation_review_is_hybrid() -> None:
    from rag.orchestrator.classify import classify_intent

    decision = classify_intent(
        "我是房屋署的BIM经理，我负责审核BIM模型，"
        "我需要满足BIM Harmonization Guideline的要求，"
        "我要如何开始审核这些模型。"
    )
    assert decision.track == "hybrid"
    assert decision.has_industry_signal


def test_playbook_emsd_not_pulled_to_docs() -> None:
    from rag.orchestrator.classify import classify_intent

    decision = classify_intent("EMSD_Code 怎么用")
    assert decision.track == "playbook"


def test_iso_workflow_still_hybrid() -> None:
    from rag.orchestrator.classify import classify_intent

    decision = classify_intent("怎么做一个符合ISO 19650要求的审批流")
    assert decision.track == "hybrid"


def test_gbdr_government_repo_stays_hk_cde() -> None:
    from rag.orchestrator.classify import classify_intent

    modes = classify_intent(
        "GBDR 提交模式：向政府 BIM 数据库（GBDR）提交设计和竣工 BIM 模型时，"
        "支持哪两种提交模式？"
    )
    assert modes.track == "hk_cde"
    folders = classify_intent(
        "文件夹层级结构：GBDR 实施的标准化文件夹结构共有几层（Level）？"
    )
    assert folders.track == "hk_cde"
    code = classify_intent(
        "JSON 格式的项目特定代码文件（`1_8 PROJECT_SPECIFIC_CODE`）"
        "在什么情况下必须提交？"
    )
    assert code.track == "hk_cde"
    shared = classify_intent(
        "模型上传至 `01 SHARED` 文件夹后，GBDR 后端会自动触发什么检查机制？"
    )
    assert shared.track == "hk_cde"


def test_docs_issues_viewer_not_hybrid_or_playbook() -> None:
    from rag.orchestrator.classify import classify_intent

    place = classify_intent("如何在 3D 模型视图中放置与定位问题？")
    assert place.track == "docs"
    move = classify_intent("在查看器中放置问题后，如何随时更改问题的放置位置？")
    assert move.track == "docs"
    reviews = classify_intent(
        "如何通过 Docs 审查与批注功能落实查看器内的问题协同？"
    )
    assert reviews.track == "docs"


def test_playbook_org_permissions_not_stolen_by_docs() -> None:
    from rag.orchestrator.classify import classify_intent

    shared = classify_intent(
        "在 Buildings 项目中，如何确保 `02_Design Coordination/02_SHARED` "
        "文件夹在启用 Forma Design Collaboration 后，能够通过权限矩阵实现"
        "跨团队的 S1 模型协同，且不被 Owner 误操作？"
    )
    assert shared.track == "playbook"
    subcon = classify_intent(
        "在处理 `04_Construction & Subcontractors` 目录时，如何配置 Subcon "
        "的权限，使其既能响应 Site Quality/Safety Issue，又无法修改已发布的 "
        "Published 成果？"
    )
    assert subcon.track == "playbook"
    # Generic Docs permission UI must stay docs.
    generic = classify_intent("如何设置文件夹权限")
    assert generic.track == "docs"


def test_numbered_cde_tree_is_playbook_not_hk_cde() -> None:
    from rag.orchestrator.classify import classify_intent

    decision = classify_intent(
        "CDE 目录树结构：港标推荐的 `Project Files/` 下 01–08 业务主目录树"
        "具体包含哪些文件夹，以及 `02_Design Coordination` 下的四级状态"
        "子目录（`01_WIP` 到 `04_ARCHIVE`）应如何搭建？"
    )
    assert decision.track == "playbook"

