"""把「大模型存储的信息」导出成可托管、可浏览的静态数据包（N72 / D-87）。

为什么要做这一步：
    这套系统的"知识"不在权重里，而在四张表里——标准条款库、谓词对齐台账、可验证题库、
    冻结样本集。它们本来就是纯文本，天生适合放到联网可读的位置（GitHub Pages / raw）。
    一旦托管出去，终端就不需要任何预训练或本地语料，只要一个几十行的 HTTP 客户端。

产物：
    web/data/standards.json    条款库（53 条）
    web/data/knowledge.json    谓词视图 + 对齐台账（17 条）
    web/data/bench.json        题库（116 题）+ 六项指标 + 分族统计
    web/data/samples.json      冻结样本（90 条，输入 + 金标）
    web/data/meta.json         概览、哈希、已知边界
    web/data/manifest.json     清单：文件、字节数、行数、sha256、入口
    web/index.html             单文件可视化界面（数据内联，双击即开）

用法：
    python tools/export_web.py            # 导出并内联
    python tools/export_web.py --no-html   # 只出 JSON（给 CI 用）
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "web"
DATA = OUT / "data"

SCHEMA = "tfm-web/1"


def _read_jsonl(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def _json_text(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=False)


def standards() -> list[dict]:
    rows = _read_jsonl(ROOT / "bench" / "standards" / "its0293_1_rail.jsonl")
    return rows


def predicates(clauses: list[dict], entries: list[dict] = ()) -> list[dict]:
    """条款库按谓词聚合；再把「标准里没有、本地自造」的谓词补进来（origin=local）。

    不补的话，谓词视图会漏掉 12 条 absent —— 而那批恰恰是没有标准依据、最该被看见的部分。
    """
    book: dict[str, dict] = {}
    for c in clauses:
        p = c.get("pred")
        if not p:
            continue
        item = book.setdefault(p, {"pred": p, "arity": c.get("arity"), "clauses": [],
                                   "desc": c.get("desc", ""), "args": c.get("args", []),
                                   "origin": "standard"})
        item["clauses"].append({"clause": c.get("clause"), "line": c.get("line"),
                                "part": c.get("part")})
    for e in entries:
        p = e.get("local")
        if p and p not in book:
            book[p] = {"pred": p, "arity": e.get("arity"), "clauses": [],
                       "desc": e.get("note", ""), "args": [], "origin": "local"}
    return sorted(book.values(), key=lambda x: (x["origin"] != "standard", x["pred"]))


def knowledge(clauses: list[dict]) -> dict:
    al = json.loads((ROOT / "bench" / "standards" / "alignment.json").read_text(encoding="utf-8"))
    entries = al.get("entries", [])
    tally: dict[str, int] = {}
    for e in entries:
        tally[e.get("verdict", "?")] = tally.get(e.get("verdict", "?"), 0) + 1
    return {
        "predicates": predicates(clauses, entries),
        "alignment": {
            "doc": al.get("_doc", ""),
            "source": al.get("_source", ""),
            "verdicts": al.get("_verdicts", {}),
            "tally": tally,
            "entries": entries,
        },
    }


def bench() -> dict:
    snap = json.loads((ROOT / "bench" / "verifiable_snapshot.json").read_text(encoding="utf-8"))
    rows = {r["id"]: r for r in snap.get("rows", [])}
    try:
        sys.path.insert(0, str(ROOT / "src"))
        from tfm.bench.verifiable import CASES  # noqa: PLC0415
    except Exception as exc:  # pragma: no cover - 缺 pytest 时不致命
        CASES = []
        print(f"[warn] 读不到 CASES（{exc}），题库只剩判定结果", file=sys.stderr)

    cases = []
    for c in CASES:
        r = rows.get(c.get("id"), {})
        cases.append({
            "id": c.get("id"),
            "family": c.get("family"),
            "question": c.get("question"),
            "facts": c.get("facts", []),
            "expect": c.get("expect"),
            "why": c.get("why", ""),
            "verdict": r.get("verdict"),
            "action": r.get("action"),
            "actionable": r.get("actionable"),
            "resolved": r.get("resolved"),
            "slots": r.get("slots", []),
            "proof_keys": r.get("proof_keys", []),
        })
    # by_family 里只有可判/不可判两个数，补一个总数给界面直接用
    by_fam = snap.get("by_family", {}) or {}
    for v in by_fam.values():
        if isinstance(v, dict) and "n" not in v:
            v["n"] = (v.get("n_answerable") or 0) + (v.get("n_unanswerable") or 0)
    return {
        "n_cases": snap.get("n_cases", len(cases)),
        "schema": snap.get("schema"),
        "metrics": snap.get("metrics", {}),
        "by_family": by_fam,
        "cases": cases,
    }


def terms() -> dict:
    """术语表（N74 / D-89）：49 条，来源分 clause / project 两种。

    这一份是「释义模式」的全部底料——界面上能查到什么，取决于这张表里有什么，
    所以它必须和 `data/terms/terms.jsonl` 逐字一致，不能在这里加工。
    """
    rows = _read_jsonl(ROOT / "data" / "terms" / "terms.jsonl")
    items = []
    for r in rows:
        src = r.get("source") or {}
        items.append({
            "term": r.get("term"),
            "aliases": r.get("aliases") or [],
            "def": r.get("def"),
            "kind": src.get("kind"),
            "ref": src.get("ref"),
            "line": src.get("line"),
            "quote": src.get("quote"),
            "pred": r.get("pred"),
            "note": r.get("note"),
        })
    n_clause = sum(1 for i in items if i["kind"] == "clause")
    return {"n": len(items), "n_clause": n_clause,
            "n_project": len(items) - n_clause, "items": items}


def handoff() -> dict:
    """转交四族（N77 / D-92）。同样**从代码生成**：四族的 need / from_where / why_not /
    instead 只有一份真相，界面上不许手抄一份。
    """
    try:
        sys.path.insert(0, str(ROOT / "src"))
        from tfm.modes.handoff import FAMILIES, handoff_payload  # noqa: PLC0415
    except Exception as exc:  # pragma: no cover
        print(f"[warn] 转交数据生成失败（{exc}）", file=sys.stderr)
        return {"n": 0, "items": []}
    items = [handoff_payload(k) for k in FAMILIES]
    for it, k in zip(items, FAMILIES):
        it["cues"] = list(FAMILIES[k]["cues"])
    return {"n": len(items), "items": items}


def capability_text() -> str:
    """能力自述正文（N76）。**从代码里生成**，不在这里另写一份，避免两处说法打架。"""
    try:
        sys.path.insert(0, str(ROOT / "src"))
        from tfm.modes.capability import render  # noqa: PLC0415
        return render()
    except Exception as exc:  # pragma: no cover
        print(f"[warn] 能力自述生成失败（{exc}）", file=sys.stderr)
        return ""


def samples() -> dict:
    inp = _read_jsonl(ROOT / "bench" / "samples" / "input.jsonl")
    gold = {g["sample_id"]: g for g in _read_jsonl(ROOT / "bench" / "samples" / "gold.jsonl")}
    items = []
    for s in inp:
        g = gold.get(s.get("sample_id"), {})
        items.append({
            "sample_id": s.get("sample_id"),
            "task": s.get("task"),
            "family_id": s.get("family_id"),
            "domain": s.get("domain"),
            "split": s.get("split"),
            "input": s.get("input"),
            "gold_status": g.get("gold_status"),
            "gold_claims": g.get("gold_claims", []),
            "gold_note": g.get("gold_note", ""),
            "labeler": g.get("labeler"),
        })
    return {"n": len(items), "items": items}


_LIMIT_RE = re.compile(r"^(\d+)\. (.+)$", re.M)


def limits() -> list[dict]:
    """HANDOFF 第 7 节的「已知边界」——展示页必须把不能吹的地方一起摆出来。"""
    p = ROOT / "HANDOFF.md"
    if not p.exists():
        return []
    text = p.read_text(encoding="utf-8")
    try:
        i = text.index("## 7 已知缺陷与未完成项")
        j = text.index("## 8 ", i)
    except ValueError:
        return []
    body = text[i:j]
    out = []
    for m in _LIMIT_RE.finditer(body):
        t = m.group(2)
        done = "~~" in t or "已做" in t or "已完成" in t
        t = t.replace("~~", "").replace("**", "").strip()
        out.append({"n": int(m.group(1)), "text": t, "done": done})
    return out


def meta(clauses, know, bch, smp, lim) -> dict:
    frozen = json.loads((ROOT / "bench" / "FROZEN.json").read_text(encoding="utf-8"))
    try:
        import tomllib
        ver = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        version = ver.get("project", {}).get("version", "0.0.0")
    except Exception:
        version = "0.0.0"
    return {
        "schema": SCHEMA,
        "project": "基于TSRL的交通领域大模型",
        "version": version,
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "counts": {
            "clauses": len(clauses),
            "predicates": len(know["predicates"]),
            "alignment": len(know["alignment"]["entries"]),
            "cases": len(bch["cases"]),
            "samples": smp["n"],
            "limits": len(lim),
        },
        "metrics": bch["metrics"],
        "frozen": frozen,
        "snapshot_schema": bch["schema"],
        "limits": lim,
        "sources": {
            "clauses": "bench/standards/its0293_1_rail.jsonl",
            "alignment": "bench/standards/alignment.json",
            "cases": "bench/verifiable_snapshot.json + src/tfm/bench/verifiable.py",
            "samples": "bench/samples/{input,gold}.jsonl",
        },
    }


def write_json(name: str, obj) -> dict:
    DATA.mkdir(parents=True, exist_ok=True)
    text = _json_text(obj)
    p = DATA / name
    # 必须写字节：write_text 在 Windows 上会把 \n 翻成 \r\n，算出来的 sha256 立刻对不上
    p.write_bytes(text.encode("utf-8"))
    rows = len(obj) if isinstance(obj, list) else None
    if isinstance(obj, dict):
        for key in ("cases", "items", "predicates", "entries"):
            if isinstance(obj.get(key), list):
                rows = len(obj[key])
                break
        if rows is None:
            rows = 1
    return {
        "path": f"data/{name}",
        "bytes": len(text.encode("utf-8")),
        "rows": rows,
        "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
    }


def render_html(files: dict[str, dict]) -> Path:
    """把数据内联进模板 —— 单文件，file:// 双击也能开，不依赖 fetch。"""
    tpl = (ROOT / "tools" / "web_template.html").read_text(encoding="utf-8")
    payload = {k: json.loads((DATA / Path(v["path"]).name).read_text(encoding="utf-8"))
               for k, v in files.items() if k != "materials"}
    blob = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    blob = blob.replace("</", "<\\/")  # 防止 </script> 提前闭合
    html = tpl.replace("/*__TFM_DATA__*/null", blob)
    out = OUT / "index.html"
    out.write_text(html, encoding="utf-8")
    return out


def materials() -> tuple[dict, list[dict]]:
    """读取 N114 资料库抽取产物；不存在时返回空结构（导出仍可完成）。"""
    mp = ROOT / "data" / "materials"
    sp = mp / "sources.json"
    cp = mp / "chunks.jsonl"
    if not sp.exists() or not cp.exists():
        return {"version": "v1", "n_sources": 0, "n_chunks": 0, "total_chars": 0, "sources": []}, []
    meta = json.loads(sp.read_text(encoding="utf-8"))
    return meta, _read_jsonl(cp)


def api_contract() -> dict:
    """N120：接口契约（本机接口 + GitHub 静态接口），与 /api/contract 返回同一份。"""
    try:
        sys.path.insert(0, str(ROOT / "src"))
        from tfm.serve.cloud import contract  # noqa: PLC0415
        return contract()
    except Exception as exc:  # pragma: no cover
        print(f"[warn] 接口契约生成失败（{exc}）", file=sys.stderr)
        return {"schema": "tfm-api/1", "error": str(exc)}


def kb_terms() -> dict:
    """N118 语料知识库词条索引（421 条，含原文定义与出处），原样导出不加工。"""
    p = ROOT / "data" / "kb" / "term_index.jsonl"
    if not p.exists():
        return {"n": 0, "items": []}
    rows = _read_jsonl(p)
    return {"schema": "tfm-kb-terms/1", "version": "N118-v2-emb", "n": len(rows), "items": rows}


def kb_embeddings_text() -> str | None:
    """N119 向量文件（422 词向量 + 1888 片段向量，128 维）；原样逐字节导出。"""
    p = ROOT / "data" / "kb" / "embeddings.json"
    if not p.exists():
        return None
    return p.read_text(encoding="utf-8")


def write_raw(name: str, text: str) -> dict:
    DATA.mkdir(parents=True, exist_ok=True)
    p = DATA / name
    p.write_bytes(text.encode("utf-8"))
    return {"path": f"data/{name}", "bytes": len(text.encode("utf-8")), "rows": 1,
            "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()}


def main() -> int:
    ap = argparse.ArgumentParser(description="导出 web 数据包与可视化界面")
    ap.add_argument("--no-html", action="store_true", help="只导出 JSON，不生成 index.html")
    args = ap.parse_args()

    clauses = standards()
    know = knowledge(clauses)
    bch = bench()
    smp = samples()
    trm = terms()
    hof = handoff()
    lim = limits()
    mt = meta(clauses, know, bch, smp, lim)
    mt["counts"]["terms"] = trm["n"]
    mt["counts"]["handoff"] = hof["n"]
    mt["capability"] = capability_text()

    # N114：底层资料库（专著/5 标准/两篇硕士论文/科技报告）。全文只进独立 materials.json，
    # index.html 只内联精简元信息（materials_meta），避免单页被 2MB 原文撑大。
    matmeta, matchunks = materials()
    mat_small = {k: matmeta.get(k) for k in ("version", "built_by", "n_sources", "n_chunks", "total_chars", "sources")}
    mat_full = {"version": matmeta.get("version"), "sources": matmeta.get("sources", []), "chunks": matchunks}
    mat_text = json.dumps(mat_full, ensure_ascii=False, separators=(",", ":"))
    (DATA / "materials.json").write_text(mat_text, encoding="utf-8")
    mat_file = {
        "path": "data/materials.json", "bytes": len(mat_text.encode("utf-8")),
        "rows": len(matchunks), "sha256": hashlib.sha256(mat_text.encode("utf-8")).hexdigest(),
    }
    files = {
        "meta": write_json("meta.json", mt),
        "standards": write_json("standards.json", clauses),
        "knowledge": write_json("knowledge.json", know),
        "bench": write_json("bench.json", bch),
        "samples": write_json("samples.json", smp),
        "terms": write_json("terms.json", trm),
        "handoff": write_json("handoff.json", hof),
        "materials_meta": write_json("materials_meta.json", mat_small),
        "materials": mat_file,
    }
    manifest = {
        "schema": SCHEMA,
        "generated_at": mt["generated_at"],
        "entry": "index.html",
        "files": {k: v for k, v in files.items() if k != "materials"},
    }
    manifest["files"]["materials_full"] = mat_file

    # N120：接口契约 web/api.json（GitHub Pages 上的静态接口说明；本机 /api/contract 同源）
    api_text = _json_text(api_contract())
    (OUT / "api.json").write_bytes(api_text.encode("utf-8"))
    api_file = {"path": "api.json", "bytes": len(api_text.encode("utf-8")),
                "rows": len(json.loads(api_text).get("endpoints") or []),
                "sha256": hashlib.sha256(api_text.encode("utf-8")).hexdigest()}

    # N117–N119：语料知识库词条索引与向量文件，原样导出供云端/本地核验
    kbt_obj = kb_terms()
    kb_t = write_json("kb_terms.json", kbt_obj)
    emb_text = kb_embeddings_text()
    kb_e = write_raw("kb_embeddings.json", emb_text) if emb_text is not None else None
    kb_manifest = ROOT / "data" / "kb" / "manifest.json"
    kb_counts = {}
    if kb_manifest.exists():
        try:
            kb_counts = json.loads(kb_manifest.read_text(encoding="utf-8")).get("counts", {}) or {}
        except Exception:
            kb_counts = {}
    mt["counts"]["kb_terms"] = kbt_obj["n"]
    mt["kb"] = {"terms": kbt_obj["n"], "embed_terms": kb_counts.get("embed_terms"),
                "embed_dims": kb_counts.get("embed_dim"), "embed_docs": kb_counts.get("embed_docs"),
                "version": kb_counts.get("kb_version", "N118-v2-emb")}
    files["meta"] = write_json("meta.json", mt)  # 重新写入，带上 kb 统计
    manifest["files"]["meta"] = files["meta"]  # 清单里的 sha256 同步为更新后的 meta.json
    manifest["api"] = api_file
    manifest["github"] = json.loads(api_text).get("github", {})
    manifest["kb"] = {"terms": kb_t, "embeddings": kb_e}
    mf = write_json("manifest.json", manifest)

    html = None if args.no_html else render_html(files)
    total = sum(v["bytes"] for v in files.values()) + mf["bytes"]
    print(f"[OK] web/data  {len(files) + 1} 个文件, {total / 1024:.1f} KB")
    for k, v in files.items():
        print(f"     {v['path']:<20} {v['rows']:>4} 行  {v['bytes'] / 1024:>7.1f} KB  {v['sha256'][:12]}")
    print(f"[OK] web/api.json  {api_file['bytes'] / 1024:.1f} KB  {api_file['sha256'][:12]}（接口契约）")
    kb_e_kb = (kb_e["bytes"] / 1024) if kb_e else 0
    print(f"[OK] web/data/kb_terms.json  {kb_t['rows']} 条 词条索引；kb_embeddings.json  {kb_e_kb:.1f} KB")
    if html:
        print(f"[OK] web/index.html  {html.stat().st_size / 1024:.1f} KB（数据已内联，双击即开）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
