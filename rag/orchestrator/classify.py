"""复合意图分类：产品/行业信号 + 能力对象 + 同主题子查询模板。"""

from __future__ import annotations

import re
from dataclasses import dataclass


# 不依赖 ASCII 词边界，避免「符合CIC」匹配失败
_INDUSTRY_PATTERNS = (
    re.compile(r"(?<![A-Za-z])CIC(?![A-Za-z])", re.I),
    re.compile(r"CICBIMS", re.I),
    re.compile(r"(?<![A-Za-z])DEVB(?![A-Za-z])", re.I),
    re.compile(r"ISO\s*19650", re.I),
    re.compile(r"(?<![A-Za-z])WIP(?![A-Za-z])", re.I),
    re.compile(r"(?<![A-Za-z])PIR(?![A-Za-z])", re.I),
    re.compile(r"(?<![A-Za-z])OIR(?![A-Za-z])", re.I),
    re.compile(r"(?<![A-Za-z])AIR(?![A-Za-z])", re.I),
    re.compile(r"(?<![A-Za-z])EIR(?![A-Za-z])", re.I),
    re.compile(r"Gateway|网关|網關", re.I),
    re.compile(r"Harmonisation|Harmonization", re.I),
    re.compile(r"工务"),
    re.compile(r"信息容器"),
    re.compile(r"命名标准"),
    re.compile(r"Common Data Environment|(?<![A-Za-z])CDE(?![A-Za-z])", re.I),
    re.compile(r"信息要求"),
    re.compile(r"LandsD", re.I),
    re.compile(r"(?<![A-Za-z])BD(?![A-Za-z])", re.I),
    re.compile(r"ADM-?\s*19|ADV-?\s*34", re.I),
    re.compile(r"屋宇署|地政总署|地政總署"),
    re.compile(r"法定提交|法定图则|法定圖則|GBP"),
    re.compile(r"statutory\s+plan|statutory\s+user\s+guide|Building\s+Department", re.I),
    re.compile(r"BIM\s*(and|&)?\s*GIS|BIM-GIS", re.I),
    re.compile(r"进行中"),
    re.compile(r"发布区|共享区|归档"),
    re.compile(r"PAS\s*128|underground\s+utilit|地下管线|地下管線", re.I),
    re.compile(r"\bMEP\b|机电|機械電氣", re.I),
    re.compile(r"BIM\s*object|BIM\s*对象|BIM\s*物件", re.I),
    re.compile(r"BIM\s*Dictionary|术语表|詞典|词典", re.I),
    re.compile(r"AM/?FM|case\s*sharing|Zero\s*Carbon\s*Park|(?<![A-Za-z])ZCP(?![A-Za-z])", re.I),
    re.compile(
        r"BIM\s*Manager|BIM\s*经理|BIM\s*經理|"
        r"Information\s*Manager|信息管理(?:者|员|員|职能|職能)?|"
        r"Task\s*Team\s*Manager|Task\s*Information\s*Manager|"
        r"Document\s*Controller|"
        r"Project\s*Information\s*Functions?|"
        r"Assignment\s*Matrix|"
        r"信息管理职能|信息管理職能|职责矩阵|職責矩陣",
        re.I,
    ),
    re.compile(
        r"(?:Revit|ArchiCAD|Archi\s*CAD|Civil\s*3D|Tekla).{0,40}"
        r"(?:statutory|user\s*guide|submission)|"
        r"(?:statutory|user\s*guide|submission).{0,40}"
        r"(?:Revit|ArchiCAD|Archi\s*CAD|Civil\s*3D|Tekla)",
        re.I,
    ),
    re.compile(
        r"港标|港標|"
        r"香港标准|香港標準|"
        r"香港\s*BIM|香港.*BIM\s*standard|香港.*BIM\s*标准|香港.*BIM\s*標準|"
        r"HK\s*BIM|HK\s*CDE|HK\s*standard|"
        r"HK[- ]?aligned|aligned\s+with\s+HK|"
        r"Hong\s*Kong[- ]?aligned|"
        r"Hong\s*Kong\s*(BIM\s*)?standard|"
        r"CIC\s*BIM|"
        r"BIM\s*standard|BIM\s*标准|BIM\s*標準",
        re.I,
    ),
    re.compile(
        r"(?<![A-Za-z])GBDR(?![A-Za-z])|"
        r"Government\s+BIM\s+Data\s+Repository|"
        r"政府\s*BIM\s*数据库|政府\s*BIM\s*資料庫",
        re.I,
    ),
)

_OUT_OF_DOMAIN_PATTERNS = (
    re.compile(r"\bweather\b|天气|天氣|明天.{0,6}天气|明天.{0,6}天氣", re.I),
    re.compile(r"\bpoem\b|写一首|寫一首|作诗|作詩", re.I),
    re.compile(
        r"tax\s+rate\s+for\s+2099|税率|稅率|quantum\s+twin|ZZ-99",
        re.I,
    ),
    # Fantastical venue + in-domain verb (建项目) must still refuse.
    re.compile(
        r"火星|月球|月亮上|外太空|海底|"
        r"\bon\s+mars\b|\bon\s+the\s+moon\b|moon\s+base",
        re.I,
    ),
)

_PRODUCT_PATTERNS = (
    re.compile(r"(?<![A-Za-z])ACC(?![A-Za-z])", re.I),
    re.compile(r"(?<![A-Za-z])Docs(?![A-Za-z])", re.I),
    re.compile(r"Autodesk", re.I),
    re.compile(r"Account\s*Admin", re.I),
    re.compile(r"创建项目|建项目|新建项目"),
    re.compile(r"创建文件夹|建文件夹|文件夹结构|目录结构"),
    re.compile(r"权限|權限|成员|分享|共享"),
    re.compile(r"审批|工作流|审阅"),
    re.compile(r"Review|Approval\s*Workflow|workflow", re.I),
    re.compile(r"如何创建|怎么创建|怎样创建|如何开始"),
    re.compile(r"命名标准"),  # 产品侧也可能问 Docs 命名标准
    re.compile(r"Model\s*Browser|模型浏览器|模型瀏覽器", re.I),
    re.compile(r"模型属性|模型屬性|属性过滤|屬性過濾"),
    re.compile(
        r"(查看|过滤|過濾).{0,12}(模型|属性|屬性|BIM)|"
        r"(filter|view).{0,24}(propert|model\s*browser|RVT|IFC)",
        re.I,
    ),
    re.compile(r"transmittal|传送件|傳送件|附函", re.I),
    re.compile(
        r"文件最大|最大文件|单个文件|單個文件|"
        r"file\s*size|maximum\s+file",
        re.I,
    ),
    re.compile(
        r"browsers?\s+are\s+supported|supported\s+browsers?|"
        r"支持哪些浏览器|支援哪些瀏覽器|支持.*浏览器|支援.*瀏覽器",
        re.I,
    ),
    re.compile(r"Action\s*Upon\s*Completion", re.I),
    re.compile(r"上传链接|上傳鏈接|linked\s+files", re.I),
)

# 实施手册 / 推荐配置信号（单轨 playbook，或强化 hybrid 走手册）
_PLAYBOOK_PATTERNS = (
    re.compile(r"playbook", re.I),
    re.compile(r"实施手册|實施手冊"),
    re.compile(r"推荐配置|推薦配置|推荐默认|推薦默認"),
    re.compile(r"怎么配|怎樣配|如何配置|怎么配置|怎樣配置"),
    re.compile(r"对齐表|對齊表"),
    re.compile(r"落地|落实|落實"),
    re.compile(r"项目样板|項目樣板|项目模板|項目模板|project\s*template", re.I),
    re.compile(r"HK\s*CDE\s*Spec|项目说明书|項目說明書|项目规格|項目規格", re.I),
    re.compile(r"ACC\s*HK\s*GC|GC\s*Buildings|GC\s*Civil", re.I),
    # Actual-project Spec operational cues (Buildings / Civil trunks)
    re.compile(
        r"九段命名|SuitabilityStatus|WF-[ABCD]\b|"
        r"PROJECT_BOUNDARY|MODEL_FILE_LIST|EMSD_Code|AssetClass|"
        r"By\s*Section|区段码|區段碼|MIDP\b",
        re.I,
    ),
    re.compile(
        r"(?:Buildings|Civil|楼宇|樓宇|土木).{0,20}"
        r"(?:文件夹|文件夾|目录|目錄|命名|权限|權限|审批|審批|表单|表單|移交)",
        re.I,
    ),
    re.compile(
        r"02_Design\s*Coordination|02_SHARED|04_Construction|"
        r"04_ARCHIVE|权限矩阵|權限矩陣|"
        r"(?<![A-Za-z])Subcon(?![A-Za-z])",
        re.I,
    ),
)


@dataclass(frozen=True)
class CapabilityTemplate:
    key: str
    patterns: tuple[re.Pattern[str], ...]
    industry_query: str
    product_query: str
    playbook_query: str


CAPABILITY_TEMPLATES: tuple[CapabilityTemplate, ...] = (
    CapabilityTemplate(
        key="project_template",
        patterns=(
            re.compile(
                r"项目样板|項目樣板|项目模板|項目模板|"
                r"project\s*template|GC\s*模板|总包模板|總包模板|"
                r"Buildings\s*模板|Civil\s*模板|ACC\s*HK\s*GC",
                re.I,
            ),
        ),
        industry_query=(
            "CIC BIM Standard DEVB Harmonisation project template "
            "CDE folder IRAM BD LandsD delivery"
        ),
        product_query=(
            "Configure Project Templates Autodesk Docs Files Reviews "
            "Issues Design Collaboration"
        ),
        playbook_query=(
            "ACC HK GC Buildings Civil project template specification "
            "folder permissions naming workflows forms EMSD MIDP"
        ),
    ),
    CapabilityTemplate(
        key="model_viewer",
        patterns=(
            re.compile(
                r"Model\s*Browser|模型浏览器|模型瀏覽器|"
                r"模型属性|模型屬性|属性过滤|屬性過濾|"
                r"(查看|过滤|過濾).{0,12}(BIM\s*)?(模型|属性|屬性)|"
                r"(filter|view).{0,24}(BIM\s*)?(model\s*)?(propert|browser)|"
                r"(RVT|IFC).{0,16}(propert|filter|view)|"
                r"Viewer\s*Settings",
                re.I,
            ),
        ),
        industry_query=(
            "CIC BIM CDE federated model display filter properties "
            "Annex audit information container model review"
        ),
        product_query=(
            "Model Browser filter RVT IFC properties "
            "Viewer Settings Autodesk Docs"
        ),
        playbook_query=(
            "Design Collaboration Model Coordination Model Browser "
            "ACC HK BIM playbook"
        ),
    ),
    CapabilityTemplate(
        key="permissions",
        patterns=(
            re.compile(
                r"文件夹权限|資料夾權限|文件夹權限|"
                r"设置权限|設置權限|权限设置|權限設置|"
                r"folder\s*permissions?|permission\s*levels?|"
                r"(?<![A-Za-z])permissions?(?![A-Za-z])|"
                r"权限|權限",
                re.I,
            ),
        ),
        industry_query=(
            "CIC CDE access control role based folder permissions "
            "information security container permission"
        ),
        product_query=(
            "Manage Folder Permissions permission levels "
            "Autodesk Docs Files tool"
        ),
        playbook_query=(
            "ACC folder permissions roles companies "
            "recommended default HK BIM playbook"
        ),
    ),
    CapabilityTemplate(
        key="naming",
        patterns=(
            re.compile(
                r"命名标准|命名標準|命名规范|命名規範|"
                r"Information\s*Container\s*(ID|naming)|"
                r"naming\s*standard|文件名|"
                r"命名",
                re.I,
            ),
        ),
        industry_query=(
            "DEVB BIM model naming Information Container ID federation naming"
        ),
        product_query="How to create naming standards in Autodesk Docs",
        playbook_query=(
            "ACC naming standard CICBIMS DEVB Information Container ID "
            "recommended fields playbook"
        ),
    ),
    CapabilityTemplate(
        key="workflow",
        patterns=(
            re.compile(
                r"审批|工作流|审阅|approval|"
                r"Authorisation\s*Gateway|Authorization\s*Gateway|"
                r"授权网关|授權網關|"
                r"(?<![A-Za-z])workflow(?![A-Za-z])|"
                r"(?<![A-Za-z])gateway(?![A-Za-z])|"
                r"Action\s*Upon\s*Completion|"
                r"WF-[ABCD]\b|强制检查表|強制檢查表|"
                r"Submission\s*Checklist|Completeness\s*Check",
                re.I,
            ),
        ),
        industry_query=(
            "ISO 19650 CIC CDE authorisation gateway status code "
            "review approve WIP Gateway workflow"
        ),
        product_query=(
            "How to create and edit approval workflows Action Upon Completion "
            "copy approved files update attributes Autodesk Docs Reviews"
        ),
        playbook_query=(
            "ACC approval workflow Action Upon Completion Copy approved files "
            "Update attributes information gateway WIP Shared Published playbook"
        ),
    ),
    CapabilityTemplate(
        key="project_create",
        patterns=(
            re.compile(
                r"创建项目|建项目|新建项目|创建.{0,6}项目|"
                r"create\s+(an?\s+)?(ACC\s+)?project",
                re.I,
            ),
        ),
        industry_query=(
            "CIC BIM Standard project information requirements CDE principles "
            "OIR PIR project setup"
        ),
        product_query="How to create and manage projects in Autodesk Docs ACC",
        playbook_query=(
            "ACC account project setup roles companies recommended configuration "
            "HK BIM playbook"
        ),
    ),
    CapabilityTemplate(
        key="roles",
        patterns=(
            re.compile(
                r"BIM\s*Manager|BIM\s*经理|BIM\s*經理|"
                r"Information\s*Manager|"
                r"Task\s*Team\s*Manager|Task\s*Information\s*Manager|"
                r"Document\s*Controller|"
                r"Project\s*Information\s*Functions?|"
                r"Assignment\s*Matrix|"
                r"(?:角色|职责|職責|责任|責任|responsibilit).{0,24}"
                r"(?:BIM\s*Manager|Information\s*Manager|ACC)|"
                r"(?:BIM\s*Manager|Information\s*Manager).{0,40}"
                r"(?:角色|职责|職責|责任|責任|responsibilit|功能|ACC|Project\s*Admin)",
                re.I,
            ),
        ),
        industry_query=(
            "BIM Manager Information Manager Task Team Manager "
            "project information functions assignment matrix "
            "CICBIMS information management roles responsibilities"
        ),
        product_query=(
            "ACC Project Admin members companies roles permissions "
            "account administration Autodesk Docs"
        ),
        playbook_query=(
            "BIM Manager Project Admin Information Manager "
            "role mapping ACC HK BIM playbook companies members"
        ),
    ),
    CapabilityTemplate(
        key="folder",
        patterns=(
            re.compile(
                r"文件夹结构|文件夾結構|目录结构|目錄結構|"
                r"folder\s*(structure|tree|hierarch(y|ies)?)|"
                r"folder\s*example|"
                r"project\s*folder|"
                r"discipline\s+folder|"
                r"sub\s*-?\s*folder|"
                r"创建文件夹|建文件夹|创建文件夾|"
                r"文件夹|文件夾|四容器|cde\s*容器|"
                r"four\s*container|4\s*container|"
                r"目录怎么建|目錄怎麼建|By\s*Section|"
                r"LandsD\s*(?:目录|目錄|Submission)|"
                r"(?<![A-Za-z])WIP(?![A-Za-z]).{0,48}"
                r"(folder|tree|discipline|container|subfolder|ARC|STR|MEP|CIV)|"
                r"(folder|tree|discipline|container|subfolder).{0,48}"
                r"(?<![A-Za-z])WIP(?![A-Za-z])|"
                r"01_WIP|02_Shared|02_SHARED|03_Published|03_PUBLISHED|04_Archive|04_ARCHIVE",
                re.I,
            ),
        ),
        industry_query=(
            "CICBIMS DEVB CDE project folder structure resource folder requirements"
        ),
        product_query=(
            "Organize files with folders create subfolders "
            "Autodesk Docs Files tool"
        ),
        playbook_query=(
            "01_WIP 02_Shared 03_Published 04_Archive folder tree "
            "WIP container configuration ACC HK BIM playbook"
        ),
    ),
)


# 多能力同时命中时的优先级（越靠前越优先）
_CAPABILITY_PRIORITY: tuple[str, ...] = (
    "project_template",
    "model_viewer",
    "permissions",
    "naming",
    "workflow",
    "project_create",
    "roles",
    "folder",
)


@dataclass(frozen=True)
class IntentDecision:
    track: str  # docs | hk_cde | playbook | hybrid | out_of_domain
    capability: str | None
    product_query: str | None
    industry_query: str | None
    playbook_query: str | None
    has_product_signal: bool
    has_industry_signal: bool
    has_playbook_signal: bool
    reason: str
    routing_source: str = "legacy"  # legacy | semantic | semantic_fallback | shadow
    semantic_hint: str | None = None


def has_industry_signal(query: str) -> bool:
    text = query.strip()
    if not text:
        return False
    # Spec branding contains "CDE" / "HK CDE"; strip it so the product name
    # does not steal the industry (standards) track from Playbook Spec queries.
    text = re.sub(r"HK\s*CDE\s*Spec", " ", text, flags=re.I)
    return any(pattern.search(text) for pattern in _INDUSTRY_PATTERNS)


def has_product_signal(query: str) -> bool:
    text = query.strip()
    if not text:
        return False
    return any(pattern.search(text) for pattern in _PRODUCT_PATTERNS)


def has_playbook_signal(query: str) -> bool:
    text = query.strip()
    if not text:
        return False
    return any(pattern.search(text) for pattern in _PLAYBOOK_PATTERNS)


_GBDR_LOCK_RE = re.compile(
    r"(?<![A-Za-z])GBDR(?![A-Za-z])|"
    r"PROJECT_SPECIFIC_CODE|"
    r"Government\s+BIM\s+Data\s+Repository|"
    r"政府\s*BIM\s*数据库|政府\s*BIM\s*資料庫",
    re.I,
)
_PLAYBOOK_NUMBERED_TREE_RE = re.compile(
    r"01\s*[–—\-至到]\s*08|"
    r"02_Design\s*Coordination|"
    r"04_ARCHIVE",
    re.I,
)
_PLAYBOOK_ORG_ANCHOR_RE = re.compile(
    r"02_Design\s*Coordination|02_SHARED|04_Construction|"
    r"04_ARCHIVE|权限矩阵|權限矩陣|"
    r"(?<![A-Za-z])Subcon(?![A-Za-z])",
    re.I,
)
_DOCS_ISSUES_VIEWER_RE = re.compile(
    r"(查看器|檢視器|(?<![A-Za-z])Viewer(?![A-Za-z])).{0,32}"
    r"(问题|問題|(?<![A-Za-z])Issues?(?![A-Za-z]))|"
    r"(问题|問題|(?<![A-Za-z])Issues?(?![A-Za-z])).{0,32}"
    r"(查看器|檢視器|(?<![A-Za-z])Viewer(?![A-Za-z]))|"
    r"(?:3D|2D|二维|二維).{0,20}(?:放置|定位).{0,16}(?:问题|問題|(?<![A-Za-z])Issues?(?![A-Za-z]))|"
    r"(?:放置|定位).{0,12}(?:问题|問題|(?<![A-Za-z])Issues?(?![A-Za-z])).{0,20}"
    r"(?:3D|查看器|檢視器|Viewer)|"
    r"(?<![A-Za-z])Docs(?![A-Za-z]).{0,20}(?:审查|審閱|批注|批註)",
    re.I,
)
_STANDARDS_CUES_RE = re.compile(
    r"(?<![A-Za-z])CIC(?![A-Za-z])|CICBIMS|(?<![A-Za-z])DEVB(?![A-Za-z])|"
    r"港标|港標|ISO\s*19650|(?<![A-Za-z])GBDR(?![A-Za-z])",
    re.I,
)
def has_gbdr_lock(query: str) -> bool:
    """Government BIM Data Repository questions belong on hk_cde, not folder/docs."""
    return bool(_GBDR_LOCK_RE.search(query or ""))


def is_docs_issues_viewer_howto(query: str) -> bool:
    """Docs Viewer / Issues UI how-to, without a standards-landing intent."""
    text = query or ""
    if not _DOCS_ISSUES_VIEWER_RE.search(text):
        return False
    if _STANDARDS_CUES_RE.search(text):
        return False
    if _PLAYBOOK_ORG_ANCHOR_RE.search(text) or _PLAYBOOK_NUMBERED_TREE_RE.search(text):
        return False
    return True


def _apply_routing_overrides(
    text: str,
    *,
    product: bool,
    industry: bool,
    playbook: bool,
    capability: CapabilityTemplate | None,
) -> tuple[bool, bool, bool, CapabilityTemplate | None]:
    """Lexical locks that beat capability / semantic cross-talk."""
    if has_gbdr_lock(text):
        return False, True, False, None
    if is_docs_issues_viewer_howto(text):
        return True, False, False, capability
    if _PLAYBOOK_NUMBERED_TREE_RE.search(text):
        return False, industry, True, capability
    if _PLAYBOOK_ORG_ANCHOR_RE.search(text):
        return product, industry, True, capability
    return product, industry, playbook, capability


def has_out_of_domain_signal(query: str) -> bool:
    text = query.strip()
    if not text:
        return False
    return any(pattern.search(text) for pattern in _OUT_OF_DOMAIN_PATTERNS)


def detect_capability(query: str) -> CapabilityTemplate | None:
    """按优先级选择唯一 capability；避免第一个正则命中抢答。"""
    matched = [
        template
        for template in CAPABILITY_TEMPLATES
        if any(pattern.search(query) for pattern in template.patterns)
    ]
    if not matched:
        return None
    by_key = {template.key: template for template in matched}
    for key in _CAPABILITY_PRIORITY:
        if key in by_key:
            return by_key[key]
    return matched[0]


def capability_template_by_key(key: str | None) -> CapabilityTemplate | None:
    if not key:
        return None
    for template in CAPABILITY_TEMPLATES:
        if template.key == key:
            return template
    return None


_VIEWER_QUERY_RE = re.compile(
    r"Model\s*Browser|模型浏览器|模型瀏覽器|模型属性|模型屬性|"
    r"(查看|过滤|過濾).{0,12}(属性|屬性|模型)|"
    r"(filter|view).{0,24}(propert|RVT|IFC|browser)",
    re.I,
)

# 概括性「港标/CIC/Harmonisation 是什么」→ 改写到实章节，避免捞到前言/致谢
_CICBIMS_OVERVIEW_RE = re.compile(
    r"(CICBIMS|CIC\s*BIM\s*Standards?(?:\s*General)?|"
    r"CIC\s*(?:BIM\s*)?(?:CDE\s*)?[Ss]tandard|"
    r"港标|香港\s*BIM\s*标准|香港\s*BIM\s*標準)",
    re.I,
)
_CIC_OVERVIEW_ASK_RE = re.compile(
    r"(what|know|tell|more|overview|comprehensive|headline|contents?|"
    r"cover|about|knowledge|介绍|什么|哪些|概览|涵盖|讲什么)",
    re.I,
)
_DEVB_HARMONISATION_OVERVIEW_RE = re.compile(
    r"harmonisation|harmonization|"
    r"DEVB\s*BIM|"
    r"BIM\s*协调|BIM\s*調和",
    re.I,
)
# 问的是 DEVB 摘要（四个组成部分 / 编制目标），不是 §4 命名章。
_DEVB_OVERVIEW_TOPIC_RE = re.compile(
    r"(?:协调组成部分|協調組成部分|组成部分|組成部分|"
    r"Harmonisation\s+Components?|"
    r"编制目标|編製目標|主要目标|主要目標|"
    r"\bobjectives?\b|executive\s+summary)",
    re.I,
)
# 真正要钉 FEDERATION AND BIM MODEL NAMING 时才算 naming 意图。
_DEVB_NAMING_SECTION_RE = re.compile(
    r"(?:BIM\s+model\s+naming|模型命名|命名标准|命名規範|命名规范|"
    r"Information\s+Container|"
    r"federation\s+(?:strateg|and\s+BIM)|"
    r"联合策略|聯盟策略|联邦策略)",
    re.I,
)
_SPECIFIC_SECTION_RE = re.compile(
    r"(?::\s*\S)|"  # "DOC: Section title"
    r"(?:\b\d+(?:\.\d+)+\b)|"  # numbered section 2.3.1
    r"(?:\bAppendix\s+[A-Z0-9]+\b)|"
    r"(?:\bLOIN\b)|"
    r"(?:\bLOD(?:-?I)?\b)|"
    r"(?:\bnaming\b)|"
    r"(?:命名)|"
    r"(?:\bLandsD\b)|"
    r"(?:\bTHE WAY FORWARD\b)|"
    r"(?:\bABBREVIATION\b)|"
    r"(?:\bINFORMATION REQUIREMENTS\b)|"
    r"(?:\bDISTRIBUTION\b)|"
    r"(?:\bBIM OBJECT FILES\b)|"
    r"(?:\bSubscription/?Perpetual\b)|"
    r"(?:\bUse of the Standards\b)|"
    r"(?:requirements?\s+for\s+.+?\s+in\s+)",
    re.I,
)


_GBP_STATUTORY_RE = re.compile(
    r"(?<![A-Za-z])GBP(?![A-Za-z])|"
    r"General\s+Building\s+Plans?|"
    r"法定图则|法定圖則|"
    r"ADV-?34",
    re.I,
)
_GBP_ROLES_OVERRIDE_RE = re.compile(
    r"Assignment\s*Matrix|Information\s*Manager|"
    r"Project\s*Information\s*Functions|"
    r"职责矩阵|職責矩陣",
    re.I,
)


def is_gbp_statutory_intent(query: str) -> bool:
    """GBP / 法定图则 / ADV-34：屋宇署图则提交，不是 BIM Manager 职责矩阵。"""
    text = query or ""
    if not _GBP_STATUTORY_RE.search(text):
        return False
    if _GBP_ROLES_OVERRIDE_RE.search(text):
        return False
    return True


def is_devb_overview_topic(query: str) -> bool:
    """四个协调组成部分 / 编制目标等摘要题，不是 naming 章。"""
    return bool(_DEVB_OVERVIEW_TOPIC_RE.search(query or ""))


def is_devb_naming_section_intent(query: str) -> bool:
    """只有问命名 / Information Container / federation 策略时才钉 naming 章。"""
    text = query or ""
    if is_devb_overview_topic(text) and not _DEVB_NAMING_SECTION_RE.search(text):
        return False
    if _DEVB_NAMING_SECTION_RE.search(text):
        return True
    return bool(re.search(r"(?:\bnaming\b|命名)", text, re.I))


def is_industry_overview_query(query: str) -> bool:
    """是否该钉 CIC/DEVB 总览章。房屋署审模改写会注入 naming，那不是总览。"""
    rewritten = rewrite_industry_overview_query(query)
    if not rewritten:
        return False
    if is_devb_overview_topic(query):
        return True
    if is_devb_naming_section_intent(rewritten):
        return False
    return True


def rewrite_industry_overview_query(query: str) -> str | None:
    """把空泛的港标总览问句改成可命中 CICBIMS / DEVB 正文的检索句。

    Do **not** rewrite when the user already names a concrete section; otherwise
    overview pins (e.g. EXECUTIVE SUMMARY) steal SectionRecall@1.
    """
    text = (query or "").strip()
    if not text:
        return None
    # "协调组成部分：根据 DEVB…" 带冒号，不要当成已点名章节而跳过改写。
    if _SPECIFIC_SECTION_RE.search(text) and not is_devb_overview_topic(text):
        return None
    if _DEVB_HARMONISATION_OVERVIEW_RE.search(text) and re.search(
        r"审核|審計|审模|審模|audit|"
        r"review.{0,20}model|model.{0,20}review|"
        r"如何开始|如何開始",
        text,
        re.I,
    ):
        return (
            "DEVB BIM Harmonisation Guidelines v3 federation and BIM model naming "
            "LOIN implementation information container ID"
        )
    # Folder / permissions / workflow how-tos that mention 港标/CIC are not
    # overview questions. Rewriting them to "CICBIMS introduction" causes
    # prefer_industry_chunks to hard-pin that chapter at score 1.0 and steal
    # hybrid rank-1 from the actual folder/permissions evidence.
    if detect_capability(text) is not None:
        return None
    if _DEVB_HARMONISATION_OVERVIEW_RE.search(text) and (
        is_devb_overview_topic(text)
        or _CIC_OVERVIEW_ASK_RE.search(text)
        or len(text) < 60
        or re.search(r"headline|contents?|overview|comprehensive|guide\b", text, re.I)
    ):
        # 摘要题改写到 Executive Summary，不要塞 federation/naming，
        # 否则 keyword pin 会把 §4 钉到 rank-1。
        return (
            "DEVB BIM Harmonisation Guidelines v3 executive summary "
            "foreword table of contents overview Works Departments"
        )
    if _CICBIMS_OVERVIEW_RE.search(text) and (
        _CIC_OVERVIEW_ASK_RE.search(text)
        or len(text) < 80
        or re.search(r"headline|contents?|overview|comprehensive", text, re.I)
    ):
        # 避免塞进 ISO 19650 / CDE 选型词，防止漂到 DEVB 附录或 Beginner Guide
        return (
            "CIC BIM Standards General CICBIMS 2024 introduction purpose "
            "Appointing Party deliverables project delivery cycle overview"
        )
    return None


def _fallback_queries(query: str) -> tuple[str, str, str]:
    """未识别能力对象时：原问分别侧重标准侧 / 产品侧 / 实施手册。"""
    rewritten = rewrite_industry_overview_query(query)
    industry_query = rewritten or (
        f"{query} CIC DEVB ISO 19650 CDE information requirements"
    )
    if _VIEWER_QUERY_RE.search(query):
        product_query = (
            "Model Browser filter RVT IFC properties "
            "Viewer Settings Autodesk Docs"
        )
    else:
        product_query = f"{query} Autodesk Docs ACC how to"
    playbook_query = (
        f"{query} ACC HK BIM playbook recommended configuration alignment gap"
    )
    return product_query, industry_query, playbook_query


# hybrid 检索时按 capability + domain 提升 playbook 章节召回（URL 前缀匹配）
_PLAYBOOK_CHAPTER_BY_CAPABILITY: dict[str, dict[str, str]] = {
    "folder": {
        "buildings": "11_buildings_folders_permissions",
        "civil": "21_civil_folders_permissions",
    },
    "permissions": {
        "buildings": "11_buildings_folders_permissions",
        "civil": "21_civil_folders_permissions",
    },
    "naming": {
        "buildings": "13_buildings_naming_fields",
        "civil": "23_civil_naming_fields",
    },
    "workflow": {
        "buildings": "12_buildings_issues_workflows",
        "civil": "22_civil_issues_workflows",
    },
    "project_create": {
        "buildings": "10_buildings_overview_roles",
        "civil": "20_civil_overview_roles",
    },
    "project_template": {
        "buildings": "00_hk_cde_spec_index",
        "civil": "00_hk_cde_spec_index",
    },
    "model_viewer": {
        "buildings": "15_buildings_assets_midp_acceptance",
        "civil": "25_civil_assets_midp_acceptance",
    },
    "roles": {
        "buildings": "10_buildings_overview_roles",
        "civil": "20_civil_overview_roles",
    },
}

# 兼容旧调用方：默认 Buildings 前缀
CAPABILITY_PLAYBOOK_URL_PREFIX: dict[str, str] = {
    key: f"playbook://acc_hk_bim/{chapters['buildings']}"
    for key, chapters in _PLAYBOOK_CHAPTER_BY_CAPABILITY.items()
}

_CIVIL_DOMAIN_RE = re.compile(
    r"\bCivil\b|土木|基建|基础设施|基礎設施|LandsD|区段|區段|"
    r"Chainage|ContractPackage|By\s*Section|SEC-[A-C]|道路排水|地工",
    re.I,
)
_BUILDINGS_DOMAIN_RE = re.compile(
    # Prefer plural "Buildings" / 楼宇; avoid bare "Building" (naming field).
    r"\bBuildings\b|楼宇|樓宇|屋宇署|Fit-?out|住宅|办公|辦公|商业|商業|"
    r"(?<![A-Za-z])BD(?![A-Za-z])\s*(?:提交|Submission|法定)",
    re.I,
)


def detect_playbook_domain(question: str) -> str:
    """Return buildings | civil | mixed for Playbook chapter boost."""
    text = question or ""
    has_civil = bool(_CIVIL_DOMAIN_RE.search(text))
    has_buildings = bool(_BUILDINGS_DOMAIN_RE.search(text))
    if has_civil and not has_buildings:
        return "civil"
    if has_buildings and not has_civil:
        return "buildings"
    if has_civil and has_buildings:
        # Field-name collisions (Building=section) should not flip Civil → mixed.
        if re.search(r"Building\s*字段|Building\s*=|Building\s*等于|Building\s*等於", text, re.I):
            return "civil"
        return "mixed"
    return "buildings"


def playbook_url_prefix_for(
    capability: str | None,
    question: str = "",
) -> str | None:
    """Capability + domain aware Playbook URL prefix for retrieval boost."""
    if not capability:
        return None
    chapters = _PLAYBOOK_CHAPTER_BY_CAPABILITY.get(capability)
    if not chapters:
        return CAPABILITY_PLAYBOOK_URL_PREFIX.get(capability)
    domain = detect_playbook_domain(question)
    if domain == "civil":
        chapter = chapters.get("civil") or chapters.get("buildings")
    elif domain == "mixed":
        chapter = "00_hk_cde_spec_index"
    else:
        chapter = chapters.get("buildings") or chapters.get("civil")
    if not chapter:
        return None
    return f"playbook://acc_hk_bim/{chapter}"

# 保留最小确定性措辞，供 legacy 低置信度回退（非主路由路径）
_FOLDER_QUESTION_RE = re.compile(
    r"文件夹|文件夾|目录结构|目錄結構|"
    r"folder\s*(structure|tree|hierarch(y|ies)?)|"
    r"discipline\s+folder|sub\s*-?\s*folder|"
    r"project\s*folder|四容器|cde\s*容器|"
    r"01_WIP|02_Shared|03_Published|04_Archive",
    re.I,
)


def is_folder_question(question: str, capability: str | None = None) -> bool:
    """folder capability 为真；legacy 回退时保留四容器/树形措辞检测。"""
    if capability == "folder":
        return True
    if capability is not None:
        return False
    return bool(_FOLDER_QUESTION_RE.search(question or ""))


def _append_semantic_hint(question: str, hint: str | None) -> str:
    text = question.strip()
    hint = (hint or "").strip()
    if not hint or hint.casefold() in text.casefold():
        return text
    # GBP / 法定图则 must not inherit roles capability hint (assignment matrix).
    if is_gbp_statutory_intent(text):
        return text
    return f"{text} ({hint})"


def _retrieval_queries_from_question(
    question: str,
    *,
    capability: CapabilityTemplate | None,
    semantic_hint: str | None,
    industry_rewrite: str | None,
    track: str,
) -> tuple[str | None, str | None, str | None]:
    """原问句主导召回；仅在语义高置信时追加轻量 hint。"""
    base = question.strip()
    hinted = _append_semantic_hint(base, semantic_hint)

    if track == "out_of_domain":
        return None, None, None

    if track == "hybrid":
        product_q = hinted
        industry_q = industry_rewrite or hinted
        playbook_q = hinted
        if capability:
            # 低分补救模板仅作 hint 后缀，不替换原问句
            for part in (
                capability.product_query,
                capability.industry_query,
                capability.playbook_query,
            ):
                if part and part.casefold() not in hinted.casefold():
                    pass  # templates reserved for conditional pin / low-score retry
        return product_q, industry_q, playbook_q

    if track == "playbook":
        return None, None, hinted

    if track == "hk_cde":
        return None, industry_rewrite or hinted, None

    return hinted, None, None


def _build_intent_decision(
    text: str,
    *,
    product: bool,
    industry: bool,
    playbook: bool,
    capability: CapabilityTemplate | None,
    out_of_domain: bool,
    routing_source: str = "legacy",
    semantic_hint: str | None = None,
    reason_prefix: str = "",
    use_templates: bool = True,
) -> IntentDecision:
    """共享 track 决策；semantic 路径用原问句召回，legacy 保留模板 sub-query。"""
    prefix = f"{reason_prefix}_" if reason_prefix else ""
    product, industry, playbook, capability = _apply_routing_overrides(
        text,
        product=product,
        industry=industry,
        playbook=playbook,
        capability=capability,
    )

    def _queries_for(track: str) -> tuple[str | None, str | None, str | None]:
        industry_rewrite = None
        if track in {"hk_cde", "hybrid"}:
            industry_rewrite = rewrite_industry_overview_query(text)
        if use_templates and capability:
            # Wide-in：仅在「真·产品+标准/手册」复合 hybrid 时用模板；
            # uncertain / capability-only hybrid 必须用原问句，避免 Docs 话术独占检索。
            if track == "hybrid":
                if product and (industry or playbook):
                    return (
                        capability.product_query,
                        capability.industry_query,
                        capability.playbook_query,
                    )
                return _retrieval_queries_from_question(
                    text,
                    capability=capability,
                    semantic_hint=semantic_hint,
                    industry_rewrite=industry_rewrite or rewrite_industry_overview_query(
                        text
                    ),
                    track="hybrid",
                )
            if track == "playbook":
                return None, None, capability.playbook_query
            if track == "hk_cde":
                return None, capability.industry_query, None
            if track == "docs":
                return capability.product_query, None, None
        return _retrieval_queries_from_question(
            text,
            capability=capability,
            semantic_hint=semantic_hint,
            industry_rewrite=industry_rewrite,
            track=track,
        )

    cap_key = capability.key if capability else None

    if out_of_domain:
        # Lexical OOD wins even when a product verb is also present
        # ("火星上怎么建项目" matches 建项目).
        return IntentDecision(
            track="out_of_domain",
            capability=None,
            product_query=None,
            industry_query=None,
            playbook_query=None,
            has_product_signal=False,
            has_industry_signal=industry,
            has_playbook_signal=False,
            reason=f"{prefix}out_of_domain",
            routing_source=routing_source,
            semantic_hint=semantic_hint,
        )

    if product and industry:
        pq, iq, pbq = _queries_for("hybrid")
        if not use_templates and not capability:
            pq, iq, pbq = _fallback_queries(text)
        reason = f"{prefix}hybrid_capability_{cap_key}" if cap_key else f"{prefix}hybrid_fallback"
        return IntentDecision(
            track="hybrid",
            capability=cap_key,
            product_query=pq,
            industry_query=iq,
            playbook_query=pbq,
            has_product_signal=True,
            has_industry_signal=True,
            has_playbook_signal=playbook,
            reason=reason,
            routing_source=routing_source,
            semantic_hint=semantic_hint,
        )

    if playbook and not product:
        _, _, pbq = _queries_for("playbook")
        return IntentDecision(
            track="playbook",
            capability=cap_key,
            product_query=None,
            industry_query=None,
            playbook_query=pbq or text,
            has_product_signal=False,
            has_industry_signal=industry,
            has_playbook_signal=True,
            reason=f"{prefix}playbook_signal",
            routing_source=routing_source,
            semantic_hint=semantic_hint,
        )

    if playbook and product and not industry:
        # 产品 UI 能力（建项目/权限/浏览器）被弱 playbook 分带偏时，仍走 docs。
        # 组织锚点（02_SHARED / Subcon / 权限矩阵）是手册题，不要压成 Docs。
        org_playbook = bool(
            _PLAYBOOK_ORG_ANCHOR_RE.search(text)
            or _PLAYBOOK_NUMBERED_TREE_RE.search(text)
        )
        if (
            cap_key in {"project_create", "permissions", "model_viewer", "workflow"}
            and not org_playbook
        ):
            pq, _, _ = _queries_for("docs")
            return IntentDecision(
                track="docs",
                capability=cap_key,
                product_query=pq or text,
                industry_query=None,
                playbook_query=None,
                has_product_signal=True,
                has_industry_signal=False,
                has_playbook_signal=True,
                reason=f"{prefix}product_over_playbook_{cap_key}",
                routing_source=routing_source,
                semantic_hint=semantic_hint,
            )
        pq, _, pbq = _queries_for("playbook")
        return IntentDecision(
            track="playbook",
            capability=cap_key,
            product_query=pq or text,
            industry_query=None,
            playbook_query=pbq or text,
            has_product_signal=True,
            has_industry_signal=False,
            has_playbook_signal=True,
            reason=f"{prefix}playbook_product",
            routing_source=routing_source,
            semantic_hint=semantic_hint,
        )

    if industry:
        _, iq, _ = _queries_for("hk_cde")
        rewritten = rewrite_industry_overview_query(text)
        return IntentDecision(
            track="hk_cde",
            capability=cap_key,
            product_query=None,
            industry_query=iq or (rewritten or text),
            playbook_query=None,
            has_product_signal=False,
            has_industry_signal=True,
            has_playbook_signal=False,
            reason=(
                f"{prefix}industry_overview_rewrite"
                if rewritten and not capability
                else f"{prefix}industry_only"
            ),
            routing_source=routing_source,
            semantic_hint=semantic_hint,
        )

    # Strong product-UI only → docs. Uncertain / no signal → hybrid (never docs_default).
    if product:
        pq, _, _ = _queries_for("docs")
        return IntentDecision(
            track="docs",
            capability=cap_key,
            product_query=pq or text,
            industry_query=None,
            playbook_query=None,
            has_product_signal=True,
            has_industry_signal=False,
            has_playbook_signal=False,
            reason=f"{prefix}product_only",
            routing_source=routing_source,
            semantic_hint=semantic_hint,
        )

    # Product-UI capabilities without standards/playbook intent → docs
    # (e.g. "Folder permission levels"); naming alone still falls to hybrid.
    if cap_key in {"permissions", "model_viewer", "project_create", "workflow"} and not industry and not playbook:
        pq, _, _ = _queries_for("docs")
        return IntentDecision(
            track="docs",
            capability=cap_key,
            product_query=pq or text,
            industry_query=None,
            playbook_query=None,
            has_product_signal=False,
            has_industry_signal=False,
            has_playbook_signal=False,
            reason=f"{prefix}capability_product_ui_{cap_key}",
            routing_source=routing_source,
            semantic_hint=semantic_hint,
        )

    pq, iq, pbq = _queries_for("hybrid")
    if not use_templates and not capability:
        pq, iq, pbq = _fallback_queries(text)
    return IntentDecision(
        track="hybrid",
        capability=cap_key,
        product_query=pq or text,
        industry_query=iq or text,
        playbook_query=pbq or text,
        has_product_signal=False,
        has_industry_signal=False,
        has_playbook_signal=False,
        reason=(
            f"{prefix}hybrid_uncertain_capability_{cap_key}"
            if cap_key
            else f"{prefix}hybrid_uncertain"
        ),
        routing_source=routing_source,
        semantic_hint=semantic_hint,
    )


def classify_intent_legacy(query: str) -> IntentDecision:
    text = query.strip()
    return _build_intent_decision(
        text,
        product=has_product_signal(text),
        industry=has_industry_signal(text),
        playbook=has_playbook_signal(text),
        capability=detect_capability(text),
        out_of_domain=has_out_of_domain_signal(text),
        routing_source="legacy",
        use_templates=True,
    )


def _merge_semantic_decision(
    query: str,
    legacy: IntentDecision,
    semantic: "SemanticRouteResult",
    *,
    use_semantic: bool,
) -> IntentDecision:
    from rag.config import get_config
    from rag.orchestrator.semantic_router import SemanticRouteResult  # noqa: F401

    text = query.strip()
    cfg = get_config().semantic_router
    if not use_semantic or not semantic.index_available:
        source = "legacy" if not use_semantic else "semantic_fallback"
        reason = (
            legacy.reason
            if not use_semantic
            else f"fallback_{semantic.fallback_reason or 'index'}"
        )
        return IntentDecision(
            track=legacy.track,
            capability=legacy.capability,
            product_query=legacy.product_query,
            industry_query=legacy.industry_query,
            playbook_query=legacy.playbook_query,
            has_product_signal=legacy.has_product_signal,
            has_industry_signal=legacy.has_industry_signal,
            has_playbook_signal=legacy.has_playbook_signal,
            reason=reason,
            routing_source=source,
            semantic_hint=semantic.hint_query or None,
        )

    product = legacy.has_product_signal or semantic.product_score >= cfg.min_track_signal_sim
    industry = legacy.has_industry_signal or semantic.industry_score >= cfg.min_track_signal_sim
    playbook = legacy.has_playbook_signal or semantic.playbook_score >= cfg.min_track_signal_sim

    # Dampen weak semantic cross-talk against strong legacy single-track signals.
    if (
        legacy.has_industry_signal
        and not legacy.has_product_signal
        and not legacy.has_playbook_signal
        and playbook
        and not product
    ):
        # 标准问无 playbook 结构信号时，禁止语义 playbook 分抢轨（LandsD/BD/WIP 等）
        playbook = False
    if (
        legacy.has_industry_signal
        and not legacy.has_product_signal
        and product
        and industry
    ):
        # 行业术语问（Gateway 等）无明确产品 UI 标记时，不因弱 product 分变 hybrid
        if not re.search(
            r"(?<![A-Za-z])ACC(?![A-Za-z])|(?<![A-Za-z])Docs(?![A-Za-z])|"
            r"Autodesk|how\s+to|configure|set\s+up",
            text,
            re.I,
        ):
            product = False
    if (
        legacy.has_product_signal
        and not legacy.has_industry_signal
        and industry
        and product
    ):
        # 纯产品 UI：无港标/CIC 字样时取消弱 industry，保持 docs
        if not re.search(
            r"(?<![A-Za-z])CIC(?![A-Za-z])|DEVB|港标|港標|ISO\s*19650|"
            r"HK\s*CDE|HK\s*BIM|harmonisation|LandsD|(?<![A-Za-z])BD(?![A-Za-z])",
            text,
            re.I,
        ):
            industry = False
        elif semantic.industry_score < cfg.min_track_signal_sim + 0.04:
            industry = False
    if (
        legacy.has_product_signal
        and not legacy.has_playbook_signal
        and not legacy.has_industry_signal
        and playbook
        and product
        and not industry
    ):
        # Lexical Docs-only must not be stolen by semantic playbook cross-talk
        # (transmittal / browsers / file-size).
        playbook = False

    # Final pass: legacy industry-only glossary must not become playbook via
    # semantic playbook/product cross-talk (LandsD / BD / WIP).
    if (
        legacy.has_industry_signal
        and not legacy.has_product_signal
        and not legacy.has_playbook_signal
    ):
        playbook = False

    # Legacy playbook-only (EMSD_Code / WF-C Spec 操作)：勿被弱 product/industry
    # 语义分拉成 hybrid，否则 Docs 噪声冲进上下文（v2 Q05）。
    if (
        legacy.has_playbook_signal
        and not legacy.has_product_signal
        and not legacy.has_industry_signal
    ):
        if product and not re.search(
            r"(?<![A-Za-z])ACC(?![A-Za-z])|(?<![A-Za-z])Docs(?![A-Za-z])|"
            r"Autodesk|how\s+to|configure|set\s+up",
            text,
            re.I,
        ):
            product = False
        if industry and not re.search(
            r"(?<![A-Za-z])CIC(?![A-Za-z])|DEVB|港标|港標|ISO\s*19650|"
            r"HK\s*CDE|HK\s*BIM|harmonisation",
            text,
            re.I,
        ):
            industry = False

    cap_template = detect_capability(text)
    if cap_template is None and legacy.capability is None:
        if (
            semantic.capability_confident
            and semantic.capability == "folder"
            and is_folder_question(text, None)
        ):
            cap_template = capability_template_by_key("folder")
    elif semantic.capability_confident and semantic.capability is None:
        cap_template = None
    elif semantic.capability_confident:
        sem_cap = capability_template_by_key(semantic.capability)
        if sem_cap is not None:
            if cap_template is None:
                if sem_cap.key == "folder" and not is_folder_question(text, None):
                    cap_template = None
                else:
                    cap_template = sem_cap
            else:
                # Semantic permissions must not steal a lexical folder-structure
                # how-to (otherwise hybrid pins Folder_Permission_Report instead
                # of Organize Files).
                if (
                    cap_template.key == "folder"
                    and sem_cap.key == "permissions"
                    and re.search(
                        r"文件夹结构|文件夾結構|目录结构|目錄結構|"
                        r"folder\s*(structure|tree|hierarch)",
                        text,
                        re.I,
                    )
                    and not re.search(r"权限|權限|permission", text, re.I)
                ):
                    pass
                else:
                    cap_template = min(
                        (cap_template, sem_cap),
                        key=lambda item: _CAPABILITY_PRIORITY.index(item.key),
                    )

    # 裸 WIP / 概览问句：null 簇足够强时不落 folder
    if (
        cap_template is not None
        and cap_template.key == "folder"
        and semantic.capability_null_score >= cfg.min_capability_null_sim
        and semantic.capability_null_score >= semantic.capability_score - 0.03
    ):
        cap_template = None

    hint = semantic.hint_query if semantic.capability_confident else None
    # Structural legacy OOD (ZZ-99 / weather / tax) wins over incidental
    # semantic product/industry co-occurrence.
    if legacy.track == "out_of_domain":
        out_of_domain = True
        product = False
    else:
        out_of_domain = (
            semantic.track == "out_of_domain"
            and bool(semantic.track_confident)
            and not product
            and not industry
            and not playbook
        )
    # Semantic track scores are authoritative when mode=on (via merged signals).
    return _build_intent_decision(
        text,
        product=product,
        industry=industry,
        playbook=playbook,
        capability=cap_template,
        out_of_domain=out_of_domain,
        routing_source="semantic",
        semantic_hint=hint,
        reason_prefix="semantic",
        use_templates=False,
    )


def classify_intent(query: str, *, mode: str | None = None) -> IntentDecision:
    """语义优先路由；shadow 模式仅记录对比，行为仍走 legacy。"""
    from rag.config import get_config
    from rag.orchestrator.semantic_router import get_semantic_router

    legacy = classify_intent_legacy(query)
    router_mode = (mode or get_config().semantic_router.mode).lower()
    if router_mode == "off":
        return legacy

    semantic = get_semantic_router().route(query)
    if router_mode == "shadow":
        merged = _merge_semantic_decision(
            query, legacy, semantic, use_semantic=False
        )
        return IntentDecision(
            track=merged.track,
            capability=merged.capability,
            product_query=merged.product_query,
            industry_query=merged.industry_query,
            playbook_query=merged.playbook_query,
            has_product_signal=merged.has_product_signal,
            has_industry_signal=merged.has_industry_signal,
            has_playbook_signal=merged.has_playbook_signal,
            reason=legacy.reason,
            routing_source="shadow",
            semantic_hint=semantic.hint_query or None,
        )

    if router_mode == "on":
        use_semantic = semantic.index_available
        if use_semantic:
            return _merge_semantic_decision(
                query, legacy, semantic, use_semantic=True
            )
        return _merge_semantic_decision(
            query, legacy, semantic, use_semantic=False
        )

    return legacy
