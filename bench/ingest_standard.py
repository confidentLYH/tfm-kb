"""N11 抽取器：从 T/ITS 0293.1-2025 正文**逐条抽取**轨道交通谓词定义，产出可回溯的 JSONL。

原则：**不手写、不改写**。每条记录带 `source` + `line` + `text`（拼接后的原文），
任何一条都能回到标准文本核对。范围只取首域（轨道交通）：
§6.1–6.4（参与者/载运体/基础设施/管控）与 附录 B.2（道岔冲突场景术语）。

注意：标准里有多处定义跨行断开（如 `HasControlZone(center,` / `zone) ，…`），
所以先拼"逻辑行"再解析，行号记**起始行**。

用法：
    python bench/ingest_standard.py            # 写 bench/standards/its0293_1_rail.jsonl
    python bench/ingest_standard.py --stdout   # 只打印
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = (HERE.parent / "docs" / "_sources"
       / "T_ITS 0293.1-2025 自主式交通系统 交通语义表示语言 第1部分：通用定义.txt")
OUT = HERE / "standards" / "its0293_1_rail.jsonl"

#: 定义起点：行首一个大写开头的标识符 + 左括号
START = re.compile(r"^\s*([A-Z][A-Za-z]+)\s*[（(]")
#: 完整的 `Name(args)` + 可选标点 + 描述
PRED = re.compile(r"^\s*([A-Z][A-Za-z]+)\s*[（(]\s*([^）)]*?)\s*[）)]\s*(?:[，,：:]\s*)?(.*)$")
SEC = re.compile(r"^\s*(6\.[1-9]|B\.2)\s*$")
END = re.compile(r"[；;。]\s*$")


def _bounds(lines: list[str]) -> dict[str, tuple[int, int]]:
    """按标题文字定位范围，不硬编码行号——标准改版后仍可用。"""
    marks = {}
    for i, ln in enumerate(lines, 1):
        s = ln.strip()
        if s == "轨道交通语义表示术语定义":
            marks["rail"] = i
        elif s == "水运交通语义表示术语定义":
            marks["rail_end"] = i
        elif s == "轨道交通场景术语表示":
            marks["app"] = i
        elif s == "附录C":
            marks["app_end"] = i
    return {"rail": (marks["rail"], marks["rail_end"]),
            "appendix_b": (marks["app"], marks["app_end"])}


ITEM = re.compile(r"^\s*[a-z]\)\s*$")


def _is_noise(s: str) -> bool:
    """页眉页脚、孤立页码——拼接时必须跳过，否则会污染描述。"""
    return bool(re.match(r"^=====\s*PAGE\b", s)
                or re.match(r"^T\s*/\s*ITS\s*0293", s)
                or re.match(r"^\d{1,3}$", s))


def _logical(lines: list[str], lo: int, hi: int):
    """把跨行断开的定义拼成一条，返回 (起始行号, 拼接文本)。"""
    i = lo
    while i < hi:
        if not START.match(lines[i - 1]):
            i += 1
            continue
        buf, start = [], i
        while i < hi and len(buf) < 5:
            raw = lines[i - 1].strip()
            i += 1
            if _is_noise(raw):
                continue
            # 遇到新的定义起点或条目编号，说明上一条已经在语义上结束
            if buf and (START.match(raw) or ITEM.match(raw)):
                i -= 1
                break
            buf.append(raw)
            if END.search(raw):
                break
        if buf:
            yield start, " ".join(buf)


def extract(path: Path = SRC) -> list[dict]:
    lines = path.read_text(encoding="utf-8").splitlines()
    out: list[dict] = []
    for part, (lo, hi) in _bounds(lines).items():
        clause = ""
        # 逐行扫一遍只为记录当前小节号
        cur = {no: None for no in range(lo, hi)}
        tag = ""
        for no in range(lo, hi):
            m = SEC.match(lines[no - 1])
            if m:
                tag = m.group(1)
            cur[no] = tag
        for start, text in _logical(lines, lo, hi):
            m = PRED.match(text)
            if not m:
                continue
            name, args, desc = m.group(1), m.group(2), m.group(3).strip()
            arglist = [a.strip() for a in re.split(r"[,，]", args) if a.strip()]
            out.append({
                "source": path.name,
                "line": start,
                "clause": cur.get(start) or clause,
                "part": part,
                "pred": name,
                "arity": len(arglist),
                "args": arglist,
                "desc": desc.rstrip("；;。"),
                "text": text,
            })
    return out


def duplicates(terms: list[dict]) -> dict[str, list[int]]:
    seen: dict[str, list[int]] = {}
    for t in terms:
        seen.setdefault(t["pred"], []).append(t["line"])
    return {k: v for k, v in seen.items() if len(v) > 1}


def main(argv: list[str]) -> int:
    terms = extract()
    if "--stdout" in argv:
        for t in terms:
            print(f'{t["line"]:>4} {t["clause"] or "-":>4} {t["pred"]}/{t["arity"]}  {t["desc"][:44]}')
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(json.dumps(t, ensure_ascii=False) for t in terms) + "\n",
                   encoding="utf-8")
    dup = duplicates(terms)
    print(f"抽出 {len(terms)} 条，去重谓词 {len({t['pred'] for t in terms})} 个，"
          f"重复定义：{dup or '无'}")
    print(f"写入 {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
