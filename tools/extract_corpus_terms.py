"""从本地 9 份资料原文中抽取词条（严格原文，不生成、不改写）。

原则（用户要求，N117）：
1. **只搬运，不创作**：每条词条的 `def` / `quote` 都是原文里的字句（逐字子串），
   不调用任何大模型、不联网、不做同义改写；`quote` 必须能在对应 `chunk` 的 `text`
   里逐字找到（测试钉死）。
2. **抽不到定义就如实标注**：作者关键词只有词、原文没给定义时 `def` 为 null，
   `status="keyword_only"`，不替它编一条。
3. **不冒充标准条文**：只有 5 份团体标准「3 术语和定义」「4 缩略语」与 0293.1 的
   谓词条款算 A 级（`grade="A"`）；专著/论文/报告的摘录标 `grade="Q"`（quoted，原文摘录，
   非标准条文），并标 `status="needs_review"` 供人工复核。
4. **输出独立文件**：写 `data/terms/terms_corpus.jsonl`，不改动人工维护的 80 条
   `data/terms/terms.jsonl`（它的条数被测试钉死，合并需走人工复核）。

用法：`python tools/extract_corpus_terms.py`
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CHUNKS = ROOT / "data" / "materials" / "chunks.jsonl"
SOURCES = ROOT / "data" / "materials" / "sources.json"
CURATED = ROOT / "data" / "terms" / "terms.jsonl"
OUT_JSONL = ROOT / "data" / "terms" / "terms_corpus.jsonl"
OUT_KW = ROOT / "data" / "terms" / "thesis_keywords.json"
OUT_REPORT_JSON = ROOT / "outputs" / "terms_corpus_report.json"
OUT_REPORT_MD = ROOT / "outputs" / "terms_corpus_report.md"
TEAM_DIR = Path(r"D:\360MoveData\Users\李宇航\Desktop\博士方向相关\系列参考资料\团队")

STD_NAME = {
    "std_0293_1": "T/ITS 0293.1-2025",
    "std_0293_2": "T/ITS 0293.2-2025",
    "std_0293_3": "T/ITS 0293.3-2025",
    "std_0293_4": "T/ITS 0293.4-2025",
    "std_0293_5": "T/ITS 0293.5-2025",
}

#: 标准「3 术语和定义」里术语条目的头部：中文术语 + 英文对照（可能紧跟中文释义）
_STD_HEAD = re.compile(
    r"^(?P<zh>[\u4e00-\u9fff][\u4e00-\u9fff0-9（）()\-—/、]{1,30})\s+"
    r"(?P<en>[A-Za-z][A-Za-z0-9 ,\-\(\)/—]*?)(?=\s*$|\s*[\u4e00-\u9fff])"
)


# --------------------------------------------------------------------- 基础工具
def _load_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def _short(sid: str, sources: dict[str, dict]) -> str:
    return sources[sid]["short"]


def _src_block(sid: str, sources: dict[str, dict], *, ref: str, chunk: str, quote: str,
               section: str = "") -> dict[str, Any]:
    s = sources[sid]
    return {
        "source_id": sid,
        "short": s["short"],
        "kind": s["kind"],
        "title": s["title"],
        "filename": s["filename"],
        "ref": ref,
        "section": section,
        "chunk": chunk,
        "quote": quote,
    }


# ------------------------------------------------------- 1) 标准「3 术语和定义」
def _parse_std_terms(rows: list[dict], sources: dict[str, dict]) -> list[dict]:
    out: list[dict] = []
    for r in rows:
        if not r["source"].startswith("std_"):
            continue
        if "3 术语和定义" not in r["section"]:
            continue
        lines = r["text"].split("\n")
        items: list[dict] = []
        cur: dict | None = None
        for ln in lines:
            s = ln.strip()
            if not s or re.fullmatch(r"\d+(\.\d+)*", s) or s.startswith("[来源"):
                continue
            m = _STD_HEAD.match(s)
            if m:
                if cur:
                    items.append(cur)
                rest = s[m.end():].strip()
                cur = {"zh": m.group("zh").strip(), "en": m.group("en").strip(),
                       "def": [rest] if rest else [], "raw": [ln]}
            elif cur is not None:
                cur["def"].append(s)
                cur["raw"].append(ln)
        if cur:
            items.append(cur)

        tail = r["section"].split(">")[-1].strip()
        # 个别条目把「中文 英文」写进了小节标题，正文只剩释义
        if not items:
            ms = re.match(r"^(?P<zh>[\u4e00-\u9fff][^A-Za-z]*?)\s+(?P<en>[A-Za-z][A-Za-z \-]*)$", tail)
            if ms:
                body = [ln for ln in lines
                        if ln.strip() and not ln.strip().startswith(("[来源", "T/ITS"))
                        and "适用于本文件" not in ln]
                items = [{"zh": ms.group("zh").strip(), "en": ms.group("en").strip(),
                          "def": [x.strip() for x in body], "raw": body}]
        num = tail if re.fullmatch(r"\d+(\.\d+)+", tail) else ""
        base = STD_NAME[r["source"]]
        ref = f"{base} {num}".strip() if num else f"{base} 3 术语和定义"
        for it in items:
            d = "".join(it["def"]).strip()
            out.append({
                "ns": "term", "kind": "standard_term", "term": it["zh"],
                "aliases": [it["en"]] if it["en"] else [],
                "def": d or None, "english": it["en"],
                "source": _src_block(r["source"], sources, ref=ref, chunk=r["id"],
                                     quote="\n".join(it["raw"]), section=r["section"]),
                "grade": "A", "status": "verbatim" if d else "heading_only",
                "extract_rule": "std_term_section",
            })
    return out


# ----------------------------------------------------------- 2) 标准「4 缩略语」
_ABBR_RE = re.compile(
    r"^(?P<a>[A-Za-z][A-Za-z0-9\-/ ]{0,18}?)\s*[：:]\s*(?P<zh>[^（(]+?)\s*[（(](?P<en>[^）)]+)[）)]\s*$"
)


def _parse_std_abbrev(rows: list[dict], sources: dict[str, dict]) -> list[dict]:
    out: list[dict] = []
    for r in rows:
        if not r["source"].startswith("std_") or "4 缩略语" not in r["section"]:
            continue
        base = STD_NAME[r["source"]]
        for ln in r["text"].split("\n"):
            s = ln.strip()
            if not s:
                continue
            m = _ABBR_RE.match(s)
            if m:
                out.append({
                    "ns": "abbr", "kind": "standard_abbrev", "term": m.group("a").strip(),
                    "aliases": [m.group("zh").strip()], "def": m.group("zh").strip(),
                    "english": m.group("en").strip(),
                    "source": _src_block(r["source"], sources, ref=f"{base} 4 缩略语",
                                         chunk=r["id"], quote=ln, section=r["section"]),
                    "grade": "A", "status": "verbatim", "extract_rule": "std_abbrev_section",
                })
            else:
                # 没给出英文全称的缩写也照原文收录（def 为原文该行）
                m2 = re.match(r"^(?P<a>[A-Za-z][A-Za-z0-9\-/]{1,18})\s*[：:]\s*(?P<rest>.+)$", s)
                if m2:
                    out.append({
                        "ns": "abbr", "kind": "standard_abbrev", "term": m2.group("a"),
                        "aliases": [], "def": m2.group("rest").strip(), "english": None,
                        "source": _src_block(r["source"], sources, ref=f"{base} 4 缩略语",
                                             chunk=r["id"], quote=ln, section=r["section"]),
                        "grade": "A", "status": "verbatim", "extract_rule": "std_abbrev_section",
                    })
    return out


# ------------------------------------------------- 3) 0293.1 谓词条款（a) P(x)，表示…）
_PRED_RE = re.compile(
    r"^[a-zA-Z0-9 ]{1,4}\)\s*(?P<name>[A-Za-z][A-Za-z0-9]*)\s*[（(][^）)\n]{0,80}[）)]"
    r"\s*[，,]?\s*(?P<gloss>表示[^；;。\n]+)[；;。]?\s*$",
    re.M,
)


def _parse_std_predicates(rows: list[dict], sources: dict[str, dict]) -> list[dict]:
    out: list[dict] = []
    for r in rows:
        if r["source"] != "std_0293_1":
            continue
        sec_name = r["section"].split(">")[-1].strip()
        mnum = re.match(r"^([A-Za-z]?\d+(?:\.\d+)*)\s*(.*)$", sec_name)
        clause = mnum.group(1) if mnum else ""
        # 遍历整行，保留原行作为 quote
        offset = 0
        for ln in r["text"].split("\n"):
            m = _PRED_RE.match(ln)
            if m:
                ref = f"{STD_NAME[r['source']]} {clause}".strip()
                out.append({
                    "ns": "predicate", "kind": "standard_predicate", "term": m.group("name"),
                    "aliases": [], "def": m.group("gloss").strip(), "english": None,
                    "source": _src_block(r["source"], sources, ref=ref, chunk=r["id"],
                                         quote=ln, section=r["section"]),
                    "grade": "A", "status": "verbatim", "extract_rule": "std_predicate_clause",
                })
            offset += len(ln) + 1
    return out


# ------------------------------------------- 4) 专著「缩略语表」（跨 chunk 连续拼接）
def _parse_book_abbrev(rows: list[dict], sources: dict[str, dict]) -> list[dict]:
    b = [r for r in rows if r["source"] == "book_tsrl" and r["section"] == "缩略语表"]
    if not b:
        return []
    text = "".join(r["text"] for r in b).replace(
        "[表] 缩略语 | 英文全称 | 中文释义 | 首次出现位置\n", "")
    # 有两个 chunk 边界没换行，两行粘在了一起：在「…第二节」+「ATO | 」之间补换行
    text = re.sub(r"(?<=[\u4e00-\u9fff])(?=[A-Za-z0-9][A-Za-z0-9\-/ ]{0,15} \| )", "\n", text)
    out: list[dict] = []
    # 有 4 行在表格内部被换行截断（如「前车」+「1 | 第七章 第四节」），按列数是否凑齐来拼回
    raw_lines = [x for x in text.split("\n") if x.strip()]
    rows_txt: list[str] = []
    buf = ""
    for ln in raw_lines:
        buf = buf + ln
        parts = [x.strip() for x in buf.split("|")]
        if len(parts) >= 4 and any(k in parts[3] for k in ("第", "章", "节", "附件", "前言")):
            rows_txt.append(buf)
            buf = ""
    if buf.strip():
        rows_txt.append(buf)
    for ln in rows_txt:
        parts = [x.strip() for x in ln.split("|")]
        if len(parts) < 4:
            continue
        abbr, en, zh, first = parts[0], parts[1], parts[2], parts[3]
        if not abbr or not zh:
            continue
        out.append({
            "ns": "abbr", "kind": "book_abbrev", "term": abbr,
            "aliases": [zh], "def": zh, "english": en,
            "source": _src_block("book_tsrl", sources, ref="专著手册 缩略语表",
                                 chunk="book_tsrl#abbrev_table", quote=ln, section="缩略语表"),
            "grade": "Q", "status": "verbatim", "extract_rule": "book_abbrev_table",
            "first_seen": first,
        })
    return out


# --------------------------------------- 5) 专著/论文/报告：显式定义句（原文摘录）
_T = r"[\u4e00-\u9fffA-Za-z0-9][\u4e00-\u9fffA-Za-z0-9\-－·]{1,14}"
_D = r"(?P<d>[^。！？\n]{4,240}[。]?)"
_DEF_RULES: list[tuple[str, re.Pattern]] = [
    ("suowei", re.compile(r"所谓(?P<t>" + _T + r")[，,：:\s]*(?:是指|是|即)" + _D)),
    ("shizhi", re.compile(r"(?P<t>" + _T + r")[，,]?\s*(?:通常|一般|可以|可)?(?:是指|指的是|定义为)" + _D)),
    ("bei", re.compile(r"(?P<t>" + _T + r")(?:通常|一般|可以|可)?被(?:定义|理解|视为)为" + _D)),
    ("jiang", re.compile(r"(?:将|把)(?P<t>" + _T + r")(?:定义为|理解为)" + _D)),
    ("ping", re.compile(r"(?P<t>" + _T + r")\s*[（(][A-Za-z][A-Za-z0-9 \-]{1,40}[）)]\s*"
                        r"(?:通常|一般|可以|可)?(?:是|是指)" + _D)),
    ("chengwei", re.compile(r"称为[“\"「]?(?P<t>" + _T + r")[”\"」]?")),
]

_BAD_CHARS = set("和与等所被将把这该其此而就也都很是为在中有对或并但则者把到从于及若如即之么呢吧啊吗嘛")
_BAD_HEAD = ("且", "由于", "因此", "同时", "其中", "作为", "随着", "如果", "若", "当", "在", "对",
             "与", "和", "及", "或", "是", "有", "为", "以", "于", "从", "到", "把", "被", "将",
             "这", "该", "其", "此", "而", "就", "也", "都", "很", "所", "者", "第", "每", "各",
             "某", "任", "何", "一个", "一种", "这个", "那个", "这些", "那些", "上述", "以下",
             "如下", "本文", "我们", "本研究", "作者", "本方法", "本专题", "本解析器", "本系统",
             "本节", "本章", "这种", "那种", "它的", "他们的", "提出", "提出的")
_GENERIC = {"过程", "方法", "技术", "问题", "系统", "结果", "内容", "方面", "部分", "情况",
            "时候", "方式", "概念", "定义", "含义", "特征", "特点", "条件", "模型", "框架",
            "结构", "集合", "要素", "能力", "功能", "关系", "属性", "状态", "对象", "实体",
            "主体", "规则", "知识", "语义", "数据", "信息", "本文", "我们", "作者", "其中",
            "以上", "以下", "如下", "上述", "这里", "那里", "它们", "他们", "一个", "一种",
            "这种", "那种", "这些", "那些", "这个", "那个", "所谓", "定义"}
_TAILS = ("可以", "通常", "一般", "也", "就", "被", "定义", "称为")


def _clean_term(t: str) -> str:
    t = t.strip("“”\"'「」 \t")
    changed = True
    while changed:
        changed = False
        for suf in _TAILS:
            if t.endswith(suf) and len(t) - len(suf) >= 2:
                t = t[: -len(suf)]
                changed = True
    return t


def _term_ok(t: str) -> bool:
    if not t or t in _GENERIC or not (2 <= len(t) <= 14):
        return False
    if any(c in _BAD_CHARS for c in t):
        return False
    if t.startswith(_BAD_HEAD) or t.endswith("的") or t.endswith("地") or "的机制" in t:
        return False
    if re.search(r"[^\u4e00-\u9fffA-Za-z0-9\-－·]", t):
        return False
    if re.fullmatch(r"[A-Za-z0-9\-]+", t):
        return False
    return True


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[。！？；])|\n", text)
    return [p.strip() for p in parts if p and len(p.strip()) >= 8]


def _parse_doc_definitions(rows: list[dict], sources: dict[str, dict]) -> list[dict]:
    out: list[dict] = []
    for r in rows:
        if r["source"] not in ("book_tsrl", "thesis_oufan", "thesis_wangjiajia", "report_tech"):
            continue
        for sent in _sentences(r["text"]):
            hit = None
            for rule, rx in _DEF_RULES:
                m = rx.search(sent)
                if m:
                    t = _clean_term(m.group("t"))
                    if _term_ok(t):
                        hit = (rule, t)
                        break
            if hit:
                rule, t = hit
                out.append({
                    "ns": "term", "kind": "doc_definition", "term": t, "aliases": [],
                    "def": sent, "english": None,
                    "source": _src_block(r["source"], sources,
                                         ref=f"{sources[r['source']]['short']} § {r['section']}",
                                         chunk=r["id"], quote=sent, section=r["section"]),
                    "grade": "Q", "status": "needs_review", "extract_rule": f"doc_def:{rule}",
                })
        # 报告里的列举式定义：「1）交通状态（T）。指…」
        if r["source"] == "report_tech":
            for m in re.finditer(
                r"^\s*(?P<no>\d+[）)])\s*(?P<t>[\u4e00-\u9fff]{2,12})\s*[（(][^）)\n]{0,12}[）)]"
                r"\s*[。：:]\s*(?P<d>(?:指|是|即)[^。\n]{4,240}。?)",
                r["text"], re.M,
            ):
                t = m.group("t").strip()
                if not _term_ok(t):
                    continue
                line = m.group(0).strip()
                out.append({
                    "ns": "term", "kind": "doc_definition", "term": t, "aliases": [],
                    "def": m.group("d").strip(), "english": None,
                    "source": _src_block(r["source"], sources,
                                         ref=f"{sources[r['source']]['short']} § {r['section']}",
                                         chunk=r["id"], quote=line, section=r["section"]),
                    "grade": "Q", "status": "needs_review", "extract_rule": "doc_def:enum",
                })
    return out


# ---------------------------------------------------- 6) 两篇硕士论文「作者关键词」
def _parse_thesis_keywords(sources: dict[str, dict]) -> tuple[list[dict], dict]:
    """直接从 Word 原文读「关键词：」段落（chunks 里没保留这两行）。"""
    cache: dict[str, Any] = {"paragraphs": {}}
    out: list[dict] = []
    try:
        import docx  # type: ignore
    except Exception:
        return out, cache
    files = {
        "thesis_oufan": "欧帆大论文（最终-无签字）.docx",
        "thesis_wangjiajia": "王佳佳-基于隐性-显性语义融合的交通语义表示方法.docx",
    }
    for sid, fn in files.items():
        p = TEAM_DIR / fn
        if not p.exists():
            continue
        d = docx.Document(str(p))
        for idx, para in enumerate(d.paragraphs):
            raw = para.text.strip()
            if not (raw.startswith("关键词") or raw.startswith("关键字")):
                continue
            if "：" in raw:
                kws = raw.split("：", 1)[1]
            elif ":" in raw:
                kws = raw.split(":", 1)[1]
            else:
                continue
            cache["paragraphs"][f"{sid}#para={idx}"] = raw
            for kw in re.split(r"[；;，,]", kws):
                kw = kw.strip()
                if not kw or len(kw) > 20:
                    continue
                out.append({
                    "ns": "term", "kind": "thesis_keyword", "term": kw, "aliases": [],
                    "def": None, "english": None,
                    "source": _src_block(sid, sources, ref=f"{sources[sid]['short']} 摘要·关键词",
                                         chunk=f"{sid}#para={idx}", quote=raw, section="摘要"),
                    "grade": "Q", "status": "keyword_only", "extract_rule": "thesis_keywords_line",
                })
            break
    return out, cache


# ----------------------------------------------------------------------- 合并与输出
def _merge(raw: list[dict]) -> list[dict]:
    """同名词条合并：保留第一条为主，其余进 `also_in`；不同命名空间（术语/缩写/谓词）不混。"""
    prio = {"standard_term": 0, "standard_abbrev": 1, "standard_predicate": 1,
            "book_abbrev": 2, "doc_definition": 3, "thesis_keyword": 4}
    raw = sorted(raw, key=lambda e: (prio.get(e["kind"], 9), e["source"]["source_id"], e["source"]["chunk"]))
    merged: dict[tuple[str, str, str], dict] = {}
    order: list[tuple[str, str, str]] = []
    for e in raw:
        # 缩略语把释义也放进 key：同一缩写在不同原文里是两个义项（如 SUMO、ATS），不能合并掉
        extra = (e.get("def") or "")[:12] if e["ns"] == "abbr" else ""
        key = (e["ns"], e["term"].strip().lower(), extra)
        if key not in merged:
            e = dict(e)
            e["also_in"] = []
            e.pop("ns")
            merged[key] = e
            order.append(key)
            continue
        cur = merged[key]
        # 如果主条目没有定义、另一条有，则用有定义的那条补上（仍为原文）
        if not cur.get("def") and e.get("def"):
            for f in ("def", "source", "grade", "status", "kind", "extract_rule"):
                cur[f] = e[f]
        if e["term"] != cur["term"] and e["term"] not in cur["aliases"]:
            cur["aliases"].append(e["term"])
        for a in e.get("aliases", []):
            if a and a != cur["term"] and a not in cur["aliases"]:
                cur["aliases"].append(a)
        loc = {"source_id": e["source"]["source_id"], "short": e["source"]["short"],
               "ref": e["source"]["ref"], "chunk": e["source"]["chunk"], "kind": e["kind"]}
        if loc not in cur["also_in"]:
            cur["also_in"].append(loc)
    return [merged[k] for k in order]


def build() -> tuple[list[dict], dict, dict]:
    rows = _load_jsonl(CHUNKS)
    meta = json.loads(SOURCES.read_text(encoding="utf-8"))
    sources = {s["id"]: s for s in meta["sources"]}
    raw: list[dict] = []
    raw += _parse_std_terms(rows, sources)
    raw += _parse_std_abbrev(rows, sources)
    raw += _parse_std_predicates(rows, sources)
    raw += _parse_book_abbrev(rows, sources)
    raw += _parse_doc_definitions(rows, sources)
    kw, kw_cache = _parse_thesis_keywords(sources)
    raw += kw
    entries = _merge(raw)

    curated = _load_jsonl(CURATED)
    curated_names: set[str] = set()
    for c in curated:
        curated_names.add(c["term"].strip().lower())
        for a in c.get("aliases", []):
            curated_names.add(a.strip().lower())
    for e in entries:
        names = [e["term"].strip().lower()] + [a.strip().lower() for a in e.get("aliases", [])]
        e["in_curated_terms"] = any(n in curated_names for n in names)
        e["id"] = f"ct-{len(entries):04d}"  # placeholder; renumbered below

    # 稳定编号（按 kind 优先级 + 来源 + chunk）
    prio = {"standard_term": 0, "standard_abbrev": 1, "standard_predicate": 1,
            "book_abbrev": 2, "doc_definition": 3, "thesis_keyword": 4}
    entries.sort(key=lambda e: (prio.get(e["kind"], 9), e["source"]["source_id"],
                                e["source"]["chunk"], e["term"]))
    for i, e in enumerate(entries, 1):
        e["id"] = f"ct-{i:04d}"
    # 字段顺序固定，便于逐字节比对
    fixed = []
    for e in entries:
        fixed.append({
            "id": e["id"], "term": e["term"], "aliases": e.get("aliases", []),
            "def": e.get("def"), "english": e.get("english"),
            "kind": e["kind"], "grade": e["grade"], "status": e["status"],
            "extract_rule": e["extract_rule"], "in_curated_terms": e["in_curated_terms"],
            "source": e["source"], "also_in": e.get("also_in", []),
        })
    return fixed, kw_cache, meta


def _summary(entries: list[dict], sources_meta: dict) -> dict:
    from collections import Counter
    kinds = Counter(e["kind"] for e in entries)
    grades = Counter(e["grade"] for e in entries)
    statuses = Counter(e["status"] for e in entries)
    per_source: dict[str, dict] = {}
    for s in sources_meta["sources"]:
        sid = s["id"]
        prim = [e for e in entries if e["source"]["source_id"] == sid]
        sec = [e for e in entries for a in e.get("also_in", []) if a["source_id"] == sid]
        per_source[sid] = {
            "short": s["short"], "kind": s["kind"], "title": s["title"],
            "as_primary": len(prim), "as_also_in": len(sec),
            "by_kind": dict(Counter(e["kind"] for e in prim)),
            "samples": [e["term"] for e in prim[:12]],
        }
    return {
        "total_entries": len(entries),
        "by_kind": dict(kinds), "by_grade": dict(grades), "by_status": dict(statuses),
        "in_curated_terms": sum(1 for e in entries if e["in_curated_terms"]),
        "per_source": per_source,
    }


def _write_report(entries: list[dict], summary: dict) -> None:
    lines = [
        "# TSRL 本地资料词条抽取报告（N117）",
        "",
        f"- 词条总数：**{summary['total_entries']}**",
        f"- 按类别：{json.dumps(summary['by_kind'], ensure_ascii=False)}",
        f"- 按等级：{json.dumps(summary['by_grade'], ensure_ascii=False)}（A=标准原文；Q=专著/论文/报告原文摘录，待人工复核）",
        f"- 按状态：{json.dumps(summary['by_status'], ensure_ascii=False)}",
        f"- 与人工维护的 80 条术语表重合：{summary['in_curated_terms']} 条（重合不代表可自动替换，需人工比对）",
        "",
        "## 抽取规则（全部为确定性文本规则，无大模型、无联网）",
        "",
        "| 类别 | 来源 | 抽取方式 | 等级 | 状态 |",
        "|---|---|---|---|---|",
        "| standard_term | 5 份标准「3 术语和定义」 | 逐条切分中文术语/英文对照/定义原文 | A | verbatim |",
        "| standard_abbrev | 5 份标准「4 缩略语」 | 按「缩写：中文（English）」逐行解析 | A | verbatim |",
        "| standard_predicate | T/ITS 0293.1 第 5/6/7 章 | 正则匹配「a) Pred(...)，表示…」 | A | verbatim |",
        "| book_abbrev | 专著「缩略语表」 | 四列原表逐行解析 | Q | verbatim |",
        "| doc_definition | 专著/两篇论文/科技报告 | 显式定义句式（所谓…是指 / X是指 / X定义为 / 称为X / X（英文）是 / 报告列举定义） | Q | needs_review |",
        "| thesis_keyword | 两篇硕士论文摘要 | 原文「关键词：」行逐词拆出（原文无定义） | Q | keyword_only |",
        "",
        "## 分文件统计",
        "",
        "| 来源 | 类型 | 作为主来源 | 被其他条目引用 | 主来源样例 |",
        "|---|---|---|---|---|",
    ]
    for sid, v in summary["per_source"].items():
        lines.append(f"| {v['short']} | {v['kind']} | {v['as_primary']} | {v['as_also_in']} | "
                     + "、".join(v["samples"][:8]) + " |")
    lines += ["", "## 各类词条样例", ""]
    for kind in summary["by_kind"]:
        sample = [e for e in entries if e["kind"] == kind][:6]
        lines.append(f"### {kind}")
        for e in sample:
            d = (e["def"] or "（原文未给定义）")
            d = d.replace("\n", " ")
            lines.append(f"- **{e['term']}**：{d} —— {e['source']['ref']}（{e['source']['chunk']}）")
        lines.append("")
    lines += [
        "## 复核与使用说明",
        "",
        "- 每条 `quote` 都是对应 `chunk` 原文的逐字子串（测试钉死）；`def` 只做字段搬运，不改写。",
        "- `grade=A` 的条目可追溯至团体标准章节；`grade=Q` 的条目来自专著/论文/报告，"
        "是作者表述，不等同于标准条文，合并进 `terms.jsonl` 前须人工复核。",
        "- `status=keyword_only` 的条目只有作者关键词、原文没有给出定义，不补写。",
        "- 人工维护的 `data/terms/terms.jsonl`（80 条，A 级 42 条）未改动；"
        "本文件是候选词库，供复核后分批并入。",
        "",
        "## 附录：按来源列出的全部主来源词条",
        "",
    ]
    meta_sources = json.loads(SOURCES.read_text(encoding="utf-8"))["sources"]
    for s in meta_sources:
        sid = s["id"]
        got = [e for e in entries if e["source"]["source_id"] == sid]
        lines.append(f"### {s['short']}（{s['kind']}，原文 {s['sections']} 节 / {s['chunks']} 片段 / {s['chars']} 字；"
                     f"抽出 {len(got)} 条）")
        lines.append("")
        for e in got:
            d = (e["def"] or "（原文未给定义，仅作者关键词）").replace("\n", " ")
            if len(d) > 90:
                d = d[:89] + "…"
            lines.append(f"- **{e['term']}**（{e['kind']}，{e['grade']}）：{d}")
        lines.append("")
    OUT_REPORT_MD.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    entries, kw_cache, meta = build()
    OUT_JSONL.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entries), encoding="utf-8")
    OUT_KW.write_text(json.dumps(kw_cache, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = _summary(entries, meta)
    OUT_REPORT_JSON.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    _write_report(entries, summary)
    print(f"entries={summary['total_entries']} by_kind={summary['by_kind']} grades={summary['by_grade']}")


if __name__ == "__main__":
    main()