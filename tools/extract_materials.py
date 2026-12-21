"""把团队底层资料抽取成可检索的片段库（N114 / 资料库）。

设计原则（与 TSRL 主线一致）：
1. **只做忠实抽取**：段落、表格、标准 Markdown 原样切块，不改写、不生成；
2. **来源可回溯**：每个片段带 source_id / 书名/文件名 / 章节路径 / 片段序号；
3. **可重建**：不把 10MB 级原始 docx/pdf 复制进仓库，只提交本脚本与派生的
   `data/materials/sources.json`、`data/materials/chunks.jsonl`；
4. **PDF 走 MinerU**（用户偏好），产物放在 `outputs/mineru/`（不入 git），
   构建时从那里读取；docx 用 python-docx 直接读正文段落与表格。

用法（项目根）：
    $env:PYTHONUTF8="1"
    python tools\\extract_materials.py
可指定源目录与 MinerU 输出目录：
    python tools\\extract_materials.py --source-dir <团队资料目录> --mineru-dir outputs\\mineru
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE_DIR = Path(r"D:\360MoveData\Users\李宇航\Desktop\博士方向相关\系列参考资料\团队")
DEFAULT_OUT_DIR = ROOT / "data" / "materials"

#: 片段上限与单段切分粒度（字符数）。片段太大检索会稀释，太小上下文不足。
MAX_CHARS = 460
MIN_CHARS = 24
PDF_MAX_CHARS = 420

_CJK_SPACE = re.compile(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])")
_DOT_LEADER = re.compile(r"(?:\.{4,}|…{3,}|·{4,}|\.{2,}\s*\d+\s*$|\t\d+\s*$)")
_TOC_STYLE = ("toc", "table of figures", "table of tables")
_HEADING_STYLES = {
    "heading 1", "heading 2", "heading 3", "heading 4", "heading 5",
    "标题 1", "标题 2", "标题 3", "标题 4", "标题 5",
    "1级标题", "2级标题", "3级标题", "4级标题",
    "标题名", "标题名（不入目录）", "标题（非目录）",
}
_SKIP_SECTIONS = (
    "参考文献", "references", "致谢", "acknowledg", "作者简历", "攻读学位期间",
    "独创性声明", "版权使用授权", "学位论文版权使用授权书", "学位论文数据集", "插图清单", "表格清单",
    "图目录", "表目录", "插图目录", "表格目录",
)
_FRONT_TITLES = ("硕士学位论文", "内容简介", "目录", "摘要", "abstract")


def _clean_ws(text: str) -> str:
    t = str(text or "").replace("\u3000", " ").replace("\xa0", " ")
    t = re.sub(r"[ \t]+", " ", t)
    return t.strip()


def _norm_line(text: str) -> str:
    t = _clean_ws(text)
    # MinerU 会把标题/术语里的汉字逐字加空格（「交 通 语 义」），拼回去。
    for _ in range(3):
        t2 = _CJK_SPACE.sub("", t)
        if t2 == t:
            break
        t = t2
    return t.strip()


def _is_heading_text(text: str) -> bool:
    t = text.strip()
    if not t or len(t) > 70:
        return False
    if _DOT_LEADER.search(t):
        return False
    if re.match(r"^(第[一二三四五六七八九十百零\d]+[章节篇]|附录\s*[A-Za-z0-9一二三四五六七八九十]|"
                r"参考文献|References|致谢|摘要|Abstract|关键词|Key ?words|前\s*言|目\s*录|"
                r"插图清单|表格清单|图目录|表目录|缩略语表|内容简介|学位论文数据集)", t):
        return True
    if re.match(r"^\d+(?:\.\d+){0,3}\s*[\u4e00-\u9fffA-Za-z]", t) and len(t) <= 48:
        return True
    if re.match(r"^[一二三四五六七八九十]+、\s*\S", t) and len(t) <= 40:
        return True
    return False


def _skip_section(title: str) -> bool:
    low = title.strip().lower()
    if any(k in low for k in _SKIP_SECTIONS):
        return True
    if title.strip() in ("目录", "目 录", "目次", "目 次", "插图清单", "表格清单"):
        return True
    return False


def _split_paragraphs(paras: list[str], limit: int) -> list[str]:
    """把同一章节的若干段落合成 <=limit 的片段；超长单段按句切。"""
    out: list[str] = []
    buf: list[str] = []
    size = 0

    def flush():
        nonlocal buf, size
        if buf:
            text = "\n".join(x for x in buf if x).strip()
            if len(text) >= MIN_CHARS:
                out.append(text)
        buf, size = [], 0

    def add_text(text: str):
        nonlocal size
        if size and size + len(text) + 1 > limit:
            flush()
        buf.append(text)
        size += len(text) + 1

    for raw in paras:
        p = raw.strip()
        if not p or len(p) < 2:
            continue
        if len(p) <= limit:
            add_text(p)
            continue
        # 超长段落：按句末标点切，再按 limit 聚合
        pieces = [s.strip() for s in re.split(r"(?<=[。；！？!?;])", p) if s.strip()]
        if not pieces:
            pieces = [p]
        for piece in pieces:
            if len(piece) > limit:
                if buf:
                    flush()
                # 仍超长：硬切，保留完整字符
                for i in range(0, len(piece), limit):
                    seg = piece[i:i + limit].strip()
                    if len(seg) >= MIN_CHARS:
                        out.append(seg)
                continue
            add_text(piece)
    flush()
    return out


@dataclass
class Section:
    title: str = ""
    paras: list[str] = field(default_factory=list)


@dataclass
class SourceSpec:
    id: str
    title: str
    kind: str
    filename: str
    short: str
    format: str  # docx / pdf_md


SOURCES: list[SourceSpec] = [
    SourceSpec("book_tsrl", "《交通语义表示语言：知识表达、交互与推理》（初发出版社）", "专著手册",
               "（初发出版社）《交通语义表示语言：知识表达、交互与推理》.docx", "专著手册", "docx"),
    SourceSpec("std_0293_1", "T/ITS 0293.1-2025 交通语义表示语言 第1部分：通用定义", "团体标准",
               "T_ITS 0293.1-2025 自主式交通系统 交通语义表示语言 第1部分：通用定义.pdf", "0293.1", "pdf_md"),
    SourceSpec("std_0293_2", "T/ITS 0293.2-2025 交通语义表示语言 第2部分：语法规范", "团体标准",
               "T_ITS 0293.2-2025 自主式交通系统 交通语义表示语言 第2部分：语法规范.pdf", "0293.2", "pdf_md"),
    SourceSpec("std_0293_3", "T/ITS 0293.3-2025 交通语义表示语言 第3部分：语义信息交互", "团体标准",
               "T_ITS 0293.3-2025 自主式交通系统 交通语义表示语言 第3部分：语义信息交互.pdf", "0293.3", "pdf_md"),
    SourceSpec("std_0293_4", "T/ITS 0293.4-2025 交通语义表示语言 第4部分：推理框架", "团体标准",
               "T_ITS 0293.4-2025 自主式交通系统 交通语义表示语言 第4部分：推理框架.pdf", "0293.4", "pdf_md"),
    SourceSpec("std_0293_5", "T/ITS 0293.5-2025 交通语义表示语言 第5部分：互操作", "团体标准",
               "T_ITS 0293.5-2025 自主式交通系统 交通语义表示语言 第5部分：互操作.pdf", "0293.5", "pdf_md"),
    SourceSpec("thesis_oufan", "基于语义表示的多交通主体协同方法研究（欧帆硕士论文）", "硕士学位论文",
               "欧帆大论文（最终-无签字）.docx", "欧帆论文", "docx"),
    SourceSpec("thesis_wangjiajia", "基于隐性－显性语义融合的交通语义表示方法（王佳佳硕士论文）", "硕士学位论文",
               "王佳佳-基于隐性-显性语义融合的交通语义表示方法.docx", "王佳佳论文", "docx"),
    SourceSpec("report_tech", "科技报告（12.2 版）", "科技报告",
               "科技报告12.2.docx", "科技报告", "docx"),
]


def _docx_style_name(p) -> str:
    try:
        return (p.style.name or "").strip()
    except Exception:
        return ""


def _docx_heading_level(text: str, style: str) -> int:
    st = style.strip().lower()
    if st.startswith("toc") or "table of figures" in st:
        return 0
    if st in ("heading 1", "标题 1", "1级标题"):
        return 1
    if st in ("heading 2", "标题 2", "2级标题"):
        return 2
    if st in ("heading 3", "标题 3", "3级标题"):
        return 3
    if st in ("heading 4", "标题 4", "4级标题"):
        return 4
    if st in _HEADING_STYLES or "标题名" in st or "标题（" in st:
        if len(text) <= 70 and not _DOT_LEADER.search(text):
            return 1
    if text and _is_heading_text(text) and (st in ("normal", "") or st.startswith("正文")):
        # 保险：有些 docx 标题用了 Normal 样式（如前言/参考文献）
        return 2
    return 0


def read_docx_sections(path: Path) -> tuple[list[tuple[str, list[str]]], str]:
    """按正文顺序读 docx：标题 + 段落 + 表格。返回 [(section_title, paras)] 与原始哈希。"""
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = docx.Document(str(path))
    raw_hash = hashlib.sha256(path.read_bytes()).hexdigest()[:16]
    sections: list[tuple[str, list[str]]] = []
    heading_path: list[str] = []
    current_title = ""
    paras: list[str] = []
    skipping = False
    title_locked = False
    doc_title = ""

    def flush():
        nonlocal paras, current_title
        if paras and current_title and not skipping:
            sections.append((current_title, paras))
        elif paras and not current_title and not skipping:
            sections.append((doc_title or path.stem, paras))
        paras = []

    body = doc.element.body
    for child in body.iterchildren():
        tag = child.tag.split("}")[-1]
        if tag == "p":
            p = Paragraph(child, doc)
            text = _clean_ws(p.text)
            if not text:
                continue
            style = _docx_style_name(p)
            stl = style.lower()
            if stl.startswith("toc") or "table of figures" in stl:
                continue
            if not doc_title and len(text) <= 90 and ("《" in text or "基于" in text or "报告" in text or "研究" in text):
                doc_title = text.strip("《》") if not text.startswith("《") else text
            if _DOT_LEADER.search(text):
                continue
            level = _docx_heading_level(text, style)
            if level and not re.match(r"^(图|表|Figure|Table)\s*[\d一二三四五六七八九十]", text):
                clean_t = text.strip()
                # 跳过前置的封面/目录类标题，但保留「前言」「摘要」
                if clean_t in ("目录", "目 录", "内容简介", "插图清单", "表格清单"):
                    flush()
                    skipping = True
                    continue
                if _skip_section(clean_t):
                    flush()
                    skipping = True
                    heading_path = [clean_t]
                    current_title = clean_t
                    continue
                if skipping and clean_t not in ("目录",):
                    skipping = False
                # 新的标题：更新路径
                flush()
                is_top = (level == 1 or
                          bool(re.match(r"^(第[一二三四五六七八九十\d]+[章节篇]|\d+\s+\S)", clean_t)) or
                          clean_t in ("引言", "绪论", "前言", "前 言", "总结与展望", "总结", "结论", "摘要", "ABSTRACT", "Abstract"))
                if is_top:
                    heading_path = [clean_t]
                elif level == 2:
                    heading_path = heading_path[:1] + [clean_t]
                else:
                    heading_path = heading_path[:2] + [clean_t]
                heading_path = [h for h in heading_path if h][-3:]
                current_title = " > ".join(heading_path)
                continue
            if skipping:
                continue
            # 跳过封面信息/授权页等非正文段
            if style in ("标题名（不入目录）", "标题名"):
                continue
            if len(text) <= 30 and style in ("Caption", "自定图标题", "图注1", "表注1", "表注2"):
                continue
            paras.append(text)
        elif tag == "tbl":
            if skipping:
                continue
            try:
                table = Table(child, doc)
                rows = []
                for row in table.rows:
                    cells = [_clean_ws(c.text) for c in row.cells]
                    # 合并单元格会重复文本，去掉连续重复
                    dedup = []
                    for c in cells:
                        if not dedup or dedup[-1] != c:
                            dedup.append(c)
                    if any(dedup):
                        rows.append(" | ".join(dedup))
                if rows:
                    paras.append("[表] " + "\n".join(rows))
            except Exception:
                continue
    flush()
    return sections, raw_hash


def _pdf_heading(line: str) -> tuple[int, str]:
    m = re.match(r"^(#{1,4})\s*(.+?)\s*$", line)
    if not m:
        return 0, ""
    text = _norm_line(m.group(2)).strip()
    if not text:
        return 0, ""
    # 只把像标题的行当标题；# 开头的封面大标题也算一级标题
    if len(text) > 80:
        return 0, ""
    return len(m.group(1)), text


def read_pdf_markdown_sections(md_text: str, fallback_title: str) -> list[tuple[str, list[str]]]:
    lines = md_text.splitlines()
    sections: list[tuple[str, list[str]]] = []
    current_title = fallback_title
    paras: list[str] = []
    skipping = True  # 跳过封面与目次，等「前言/范围/第 1 章」开始
    in_toc = False
    top_heading = ""
    parent_heading = ""

    def flush():
        nonlocal paras
        if paras and current_title:
            sections.append((current_title, paras))
        paras = []

    for raw in lines:
        line = _norm_line(raw)
        if not line:
            continue
        if re.match(r"^T\s*/\s*ITS\s*0293\.\d", line):
            continue
        lvl, text = _pdf_heading(raw)
        if lvl:
            if any(k in text for k in ("目 次", "目录", "目 录")):
                flush()
                in_toc = True
                continue
            if in_toc and (any(k in text for k in ("前 言", "前言", "引言", "范围")) or
                           re.match(r"^1\s+", text)):
                in_toc = False
                skipping = False
            if in_toc:
                continue
            if _skip_section(text):
                flush()
                skipping = True
                continue
            # 封面标题（自主式交通系统…）不单独成为章节，只记为书名
            if skipping and not any(k in text for k in ("前 言", "前言", "引言", "范围")):
                continue
            if skipping:
                skipping = False
            flush()
            # 章节号深度决定路径：顶层「1 范围 / 前 言 / 附录 A」重置；子条款挂到最近上级
            mnum = re.match(r"^(\d+(?:\.\d+)*)\s*", text)
            if mnum:
                depth = len(mnum.group(1).split("."))
                if depth == 1:
                    top_heading, parent_heading = text, ""
                    heading_path = [fallback_title, text]
                elif depth == 2:
                    parent_heading = text
                    heading_path = [fallback_title, top_heading or text, text]
                else:
                    heading_path = [fallback_title, top_heading or text,
                                    parent_heading or top_heading or text, text]
            elif any(k in text for k in ("前 言", "前言", "引 言", "引言", "范围")) or \
                    text.startswith("附录") or re.match(r"^[A-Z]\s*[\.、]", text):
                top_heading, parent_heading = text, ""
                heading_path = [fallback_title, text]
            else:
                # 其他二三级标题：挂在最近顶层下
                heading_path = [fallback_title, top_heading or text, text]
            heading_path = [h for h in heading_path if h][-3:]
            current_title = " > ".join(heading_path)
            continue
        if skipping or in_toc:
            continue
        if _DOT_LEADER.search(line):
            continue
        # 去掉纯页码行、纯图号行
        if re.fullmatch(r"[-—]?\s*\d{1,3}\s*[-—]?", line):
            continue
        paras.append(line)
    flush()
    return sections


def chunk_source(spec: SourceSpec, sections: Iterable[tuple[str, list[str]]],
                 max_chars: int) -> list[dict]:
    chunks: list[dict] = []
    seq = 0
    for title, paras in sections:
        parts = _split_paragraphs(paras, max_chars)
        for text in parts:
            seq += 1
            cid = f"{spec.id}-{seq:04d}"
            chunks.append({
                "id": cid, "source": spec.id, "title": spec.title, "short": spec.short,
                "kind": spec.kind, "section": title, "seq": seq,
                "text": text, "chars": len(text),
            })
    return chunks


def build(source_dir: Path, mineru_dir: Path, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    all_chunks: list[dict] = []
    sources_meta: list[dict] = []
    for spec in SOURCES:
        src = source_dir / spec.filename
        if spec.format == "docx":
            if not src.is_file():
                raise FileNotFoundError(f"缺少源文件：{src}")
            sections, sha = read_docx_sections(src)
            max_chars = MAX_CHARS
            size = src.stat().st_size
            mtime = src.stat().st_mtime
        else:
            md_path = mineru_dir / src.stem / f"{src.stem}.md"
            if not md_path.is_file():
                # 容忍目录名去掉 .pdf
                cand = [p for p in mineru_dir.glob(f"{src.stem[:18]}*/*.md") if "0293" in p.name]
                if not cand:
                    raise FileNotFoundError(f"缺少 MinerU 解析产物：{md_path}（先运行 MinerU）")
                md_path = cand[0]
            text = md_path.read_text(encoding="utf-8")
            sections = read_pdf_markdown_sections(text, spec.short)
            sha = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
            max_chars = PDF_MAX_CHARS
            size = src.stat().st_size if src.is_file() else 0
            mtime = src.stat().st_mtime if src.is_file() else 0.0
        chunks = chunk_source(spec, sections, max_chars)
        if not chunks:
            raise RuntimeError(f"没有抽到片段：{spec.filename}")
        all_chunks.extend(chunks)
        sources_meta.append({
            "id": spec.id, "title": spec.title, "short": spec.short, "kind": spec.kind,
            "filename": spec.filename, "sections": len(sections), "chunks": len(chunks),
            "chars": sum(c["chars"] for c in chunks), "sha256_16": sha,
            "source_bytes": size,
        })
        print(f"  {spec.id:16s} sections={len(sections):3d} chunks={len(chunks):4d} chars={sum(c['chars'] for c in chunks):7d}")

    chunks_path = out_dir / "chunks.jsonl"
    with chunks_path.open("w", encoding="utf-8", newline="\n") as f:
        for c in all_chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    meta = {
        "version": "v1",
        "built_by": "tools/extract_materials.py",
        "n_sources": len(sources_meta),
        "n_chunks": len(all_chunks),
        "total_chars": sum(c["chars"] for c in all_chunks),
        "sources": sources_meta,
    }
    (out_dir / "sources.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"总来源 {meta['n_sources']} 份，片段 {meta['n_chunks']} 条，字符 {meta['total_chars']}")
    return meta


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="抽取团队底层资料为可检索片段库")
    ap.add_argument("--source-dir", default=str(DEFAULT_SOURCE_DIR))
    ap.add_argument("--mineru-dir", default=str(ROOT / "outputs" / "mineru"))
    ap.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR))
    args = ap.parse_args(argv)
    try:
        build(Path(args.source_dir), Path(args.mineru_dir), Path(args.out_dir))
    except Exception as exc:
        print(f"[extract_materials] 失败：{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())