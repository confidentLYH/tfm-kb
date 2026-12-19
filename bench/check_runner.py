"""N8 评测：结构约束检查器在 B2（15 条）与留出集（8 条）上的真实表现。

B2 是 G2 里唯一长期空白的家族，这个 runner 就是补洞的凭据：
in-bench 15/15 只能说明"能对上金标准"，留出集才能说明"能泛化"。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bench import heldout_check, schema  # noqa: E402
from tfm.check import check_capacity_kb, check_gap_kb, check_text  # noqa: E402

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "outputs"


def run_bench() -> list[dict]:
    inputs = schema.load_inputs(HERE / "samples" / "input.jsonl")
    gold = schema.load_gold(HERE / "samples" / "gold.jsonl")
    out = []
    for s in inputs:
        if s.task != "b2_constraint":
            continue
        got = check_text(s.input)
        g = gold[s.sample_id]
        ok_status = got.status == g["gold_status"]
        ok_diag = set(got.codes) == set(g["gold_diagnostics"])
        ok_value = True
        if g.get("gold_value") is not None:
            ok_value = got.value is not None and abs(got.value - g["gold_value"]) < 1e-6
        out.append({"sample_id": s.sample_id, "kind": got.kind,
                    "status": got.status, "gold": g["gold_status"],
                    "value": got.value, "gold_value": g.get("gold_value"),
                    "codes": list(got.codes), "gold_codes": g["gold_diagnostics"],
                    "ok": ok_status and ok_diag and ok_value,
                    "ok_status": ok_status, "ok_diag": ok_diag, "ok_value": ok_value,
                    "note": got.note})
    return out


def run_heldout() -> list[dict]:
    out = []
    for i, (text, kind, status, value, why) in enumerate(heldout_check.HELDOUT_CHECK, start=1):
        got = check_text(text)
        ok = got.kind == kind and got.status == status
        if value is not None:
            ok = ok and got.value is not None and abs(got.value - value) < 1e-6
        out.append({"case": f"H{i}", "text": text, "kind": got.kind, "want_kind": kind,
                    "status": got.status, "want": status, "value": got.value,
                    "want_value": value, "ok": ok, "why": why, "note": got.note})
    return out


def run_kb_compare() -> list[dict]:
    """N13：把 B2 容量/间隔样本的知识块入库，比对 KB 路径与文本路径。

    两条路径必须同结论；不同就说明又出现了一处"各说各话"。
    """
    from bench import seeds
    from tfm.knowledge.facts import Fact, FactStore
    from tfm.tsrl import parse

    rows = []
    for seed in seeds.SEEDS:
        rec, case = seed["input_record"], seed["case"]
        if rec["task"] != "b2_constraint" or case.get("kind") not in ("capacity", "gap"):
            continue
        store = FactStore()
        for line in rec["input"].splitlines():
            line = line.strip()
            if line.startswith("fact ") and line.endswith(";"):
                store.add(Fact.from_ast(parse(line)[0].atom))
        if case["kind"] == "capacity":
            kb = check_capacity_kb(store, section="Section_BC", capacity=case["capacity"])
        else:
            kb = check_gap_kb(store, section="Section_BC", min_gap=case["min_gap"])
        txt = check_text(rec["input"])
        rows.append({"sample_id": rec["sample_id"], "kind": case["kind"],
                     "text": txt.status, "kb": kb.status,
                     "gold": seed["gold"]["gold_status"],
                     "same": txt.status == kb.status,
                     "note": kb.note})
    return rows


def run_kb_open_probe() -> dict:
    """端点未知的样本：KB 路径必须拒判，不得按"无上限"放行。"""
    from tfm.knowledge.facts import Fact, FactStore
    from tfm.tsrl import parse

    store = FactStore()
    for f in ("Occupancy(T1, Section_BC, 10, 20)",
              'Occupancy(T2, Section_BC, 20, "open")'):
        store.add(Fact.from_ast(parse(f"fact {f};")[0].atom))
    r = check_capacity_kb(store, section="Section_BC", capacity=1)
    return {"status": r.status, "codes": list(r.codes), "note": r.note,
            "open": r.proof.get("open_end_windows")}


def run_projection_probe() -> list[dict]:
    """N15 时点投影探针：同一条占用窗在三个时刻分别投影成什么。

    用**规则真的触发**作为判据，而不是直接看投影函数返回值——投影是给规则语言
    补"当前时刻"的，若规则不能因此改变结论，这一层就没有意义。
    """
    from tfm.gate import Gate
    from tfm.knowledge.facts import Fact, FactStore
    from tfm.knowledge.rules import RuleStore
    from tfm.tsrl import compile_source, parse

    src = """
    module Probe {
      class Train { };
      relation Occupies(Train, String);
      relation Occupancy(Train, String, Float, String);
      relation Busy(String);
      rule Busy(s) :- Occupies(t, s);
    }
    """
    res = compile_source(src)
    if not res.ok:  # pragma: no cover - 夹具坏了要立刻炸，不要静默
        raise RuntimeError([str(d) for d in res.errors()])
    rules, _ = RuleStore.from_statements(res.statements)

    store = FactStore()
    for f in ("Occupancy(T1, Section_BC, 10, 20)",
              'Occupancy(T2, Section_XY, 12, "open")'):
        store.add(Fact.from_ast(parse(f"fact {f};")[0].atom))

    rows = []
    for label, as_of in (("起点前 9.0", 9.0), ("窗内 15.0", 15.0), ("右端 20.0", 20.0),
                         ("无 as_of", None)):
        g = Gate(store, rules, res.ontology)
        d = g.decide("Busy(Section_BC)", as_of=as_of)
        rows.append({
            "label": label, "as_of": as_of, "verdict": d.verdict.value,
            "derived": 0 if g.last_projection is None else g.last_projection.n_derived,
        })
    g = Gate(store, rules, res.ontology)
    d = g.decide("Busy(Section_XY)", as_of=15.0)
    rows.append({"label": "止端 open（查询 XY）", "as_of": 15.0, "verdict": d.verdict.value,
                 "derived": 0 if g.last_projection is None else g.last_projection.n_derived,
                 "diagnostics": list(g.last_projection.diagnostics or ())})
    return rows


def run_reader_consistency() -> dict:
    """N16：检查层与投影层是否吃同一份读窗结果（逐窗比对状态）。"""
    from tfm.check import occupancy_windows
    from tfm.knowledge.facts import Fact, FactStore
    from tfm.knowledge.project import project_occupancy
    from tfm.knowledge.windows import read_windows
    from tfm.tsrl import parse

    store = FactStore()
    for f in ("Occupancy(T1, Section_BC, 10, 20)",
              "Occupancy(T2, Section_BC, 18, 23)",
              'Occupancy(T3, Section_BC, 12, "open")',
              'Occupancy(T4, Section_XY, "x", 30)'):
        store.add(Fact.from_ast(parse(f"fact {f};")[0].atom))

    reader = {w.train: (w.start, w.end, w.state) for w in read_windows(store)}
    check = {t: (s, e) for t, (s, e) in occupancy_windows(store).items()}
    rows = {r["train"]: r["state"] for r in project_occupancy(store, 15.0).rows}

    pair = []
    for t, (s, e, st) in reader.items():
        ok_proj = {"ok": rows[t] in ("projected", "outside"),
                   "open": rows[t] == "open",
                   "malformed": rows[t] == "malformed"}[st]
        pair.append({"train": t, "reader": st, "check": check[t],
                     "projection": rows[t], "same": ok_proj and check[t] == (s, e)})
    return {"rows": pair, "agree": sum(r["same"] for r in pair), "total": len(pair)}


def run_multi_segment_probe() -> list[dict]:
    """N17/N18：同车多段按段算 + 间隔按全跨车对比较（嵌套不漏判）。"""
    from tfm.check import check_capacity_kb, check_gap_kb
    from tfm.knowledge.facts import Fact, FactStore
    from tfm.tsrl import parse

    def store(*texts: str) -> FactStore:
        s = FactStore()
        for t in texts:
            s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
        return s

    overlap = store("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T1, Section_BC, 15, 25)")
    disjoint = store("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T1, Section_BC, 20, 30)")
    mixed = store("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T1, Section_BC, 20, 25)",
                  "Occupancy(T2, Section_BC, 26, 30)")
    nested = store("Occupancy(T1, Section_BC, 10, 30)", "Occupancy(T2, Section_BC, 12, 14)",
                   "Occupancy(T3, Section_BC, 16, 18)")

    cap = check_capacity_kb(overlap, section="Section_BC", capacity=1)
    capd = check_capacity_kb(disjoint, section="Section_BC", capacity=1)
    gap_self = check_gap_kb(disjoint, section="Section_BC", min_gap=2.0)
    gap_mixed = check_gap_kb(mixed, section="Section_BC", min_gap=2.0)
    gap_nest = check_gap_kb(nested, section="Section_BC", min_gap=2.0)
    nest_pairs = {tuple(v[:2]) for v in gap_nest.proof["violations"]}
    return [
        {"case": "同车两段交叠，容量 1", "status": cap.status,
         "detail": f"peak={cap.proof['peak']}", "expect": "CONFLICT / peak=2",
         "ok": cap.status == "CONFLICT" and cap.proof["peak"] == 2},
        {"case": "同车两段相接，容量 1", "status": capd.status,
         "detail": f"peak={capd.proof['peak']}", "expect": "ENTAILED / peak=1",
         "ok": capd.status == "ENTAILED" and capd.proof["peak"] == 1},
        {"case": "同车分段间隔 0，要求 2", "status": gap_self.status,
         "detail": f"compared={gap_self.proof['compared']}", "expect": "ENTAILED / 不比较同车",
         "ok": gap_self.status == "ENTAILED" and gap_self.proof["compared"] == 0},
        {"case": "混编：T1#2 → T2#1 间隔 1 < 2", "status": gap_mixed.status,
         "detail": f"compared={gap_mixed.proof['compared']}", "expect": "REFUTED / 比 2 对",
         "ok": gap_mixed.status == "REFUTED" and gap_mixed.proof["compared"] == 2},
        {"case": "嵌套 A[10,30)/B[12,14)/C[16,18)", "status": gap_nest.status,
         "detail": f"compared={gap_nest.proof['compared']}",
         "expect": "REFUTED / 含 A-C（3 对）",
         "ok": gap_nest.status == "REFUTED" and gap_nest.proof["compared"] == 3
               and ("T1#1", "T3#1") in nest_pairs},
    ]


def run_threshold_probe() -> list[dict]:
    """N19：阈值来源（调用方 > 题面 > 库 > 无），以及"标准里到底有没有这些数"的事实核查。"""
    from pathlib import Path

    from tfm.check.limits import CAPACITY_PRED, GAP_PRED, resolve_capacity, resolve_min_gap
    from tfm.knowledge.facts import Fact, FactStore
    from tfm.tsrl import parse

    def store(*texts: str) -> FactStore:
        s = FactStore()
        for t in texts:
            s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
        return s

    occ = ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 18, 23)")
    base = store(*occ)
    with_cap = store(*occ, f"{CAPACITY_PRED}(Section_BC, 1)")
    cap_caller = check_capacity_kb(with_cap, section="Section_BC", capacity=2)
    cap_text = check_capacity_kb(with_cap, section="Section_BC", text_value=2)
    cap_kb = check_capacity_kb(with_cap, section="Section_BC")
    cap_none = check_capacity_kb(base, section="Section_BC")
    gap_none = check_gap_kb(base, section="Section_BC")

    clash = store(*occ, f"{CAPACITY_PRED}(Section_BC, 1)", f"{CAPACITY_PRED}(Section_BC, 3)")
    cap_clash = check_capacity_kb(clash, section="Section_BC")
    cap_clash_max = check_capacity_kb(clash, section="Section_BC", threshold_policy="max")
    cap_clash_caller = check_capacity_kb(clash, section="Section_BC", capacity=2)

    rows = [
        {"case": "调用方给 2（库里有 1）", "threshold": cap_caller.proof["capacity"],
         "source": cap_caller.proof["capacity_source"], "status": cap_caller.status,
         "expect": "2 / caller / ENTAILED",
         "ok": (cap_caller.proof["capacity"] == 2.0
                and cap_caller.proof["capacity_source"] == "caller"
                and cap_caller.status == "ENTAILED")},
        {"case": "题面给 2（库里有 1）", "threshold": cap_text.proof["capacity"],
         "source": cap_text.proof["capacity_source"], "status": cap_text.status,
         "expect": "2 / text / ENTAILED",
         "ok": (cap_text.proof["capacity"] == 2.0
                and cap_text.proof["capacity_source"] == "text"
                and cap_text.status == "ENTAILED")},
        {"case": "都没给，库里有 1", "threshold": cap_kb.proof["capacity"],
         "source": cap_kb.proof["capacity_source"], "status": cap_kb.status,
         "expect": "1 / kb / CONFLICT",
         "ok": (cap_kb.proof["capacity"] == 1.0
                and cap_kb.proof["capacity_source"] == "kb"
                and cap_kb.status == "CONFLICT")},
        {"case": "三处都没有（容量）", "threshold": cap_none.proof["capacity"],
         "source": cap_none.proof["capacity_source"], "status": cap_none.status,
         "expect": "None / none / NOT_APPLICABLE",
         "ok": (cap_none.proof["capacity"] is None
                and cap_none.proof["capacity_source"] == "none"
                and cap_none.status == "NOT_APPLICABLE")},
        {"case": "三处都没有（间隔）", "threshold": gap_none.proof["min_gap"],
         "source": gap_none.proof["min_gap_source"], "status": gap_none.status,
         "expect": "None / none / NOT_APPLICABLE",
         "ok": (gap_none.proof["min_gap"] is None
                and gap_none.proof["min_gap_source"] == "none"
                and gap_none.status == "NOT_APPLICABLE")},
        {"case": "库里两个不同值 1 与 3", "threshold": cap_clash.proof["capacity"],
         "source": cap_clash.proof["capacity_source"], "status": cap_clash.status,
         "expect": "None / conflict / NOT_APPLICABLE",
         "ok": (cap_clash.proof["capacity"] is None
                and cap_clash.proof["capacity_source"] == "conflict"
                and cap_clash.codes == ("threshold_conflict",))},
        {"case": "同上 + 调用方给 2", "threshold": cap_clash_caller.proof["capacity"],
         "source": cap_clash_caller.proof["capacity_source"], "status": cap_clash_caller.status,
         "expect": "2 / caller / ENTAILED",
         "ok": (cap_clash_caller.proof["capacity"] == 2.0
                and cap_clash_caller.proof["capacity_source"] == "caller")},
        {"case": "同上 + 显式降级 max", "threshold": cap_clash_max.proof["capacity"],
         "source": cap_clash_max.proof["capacity_source"], "status": cap_clash_max.status,
         "expect": "3 / kb / ENTAILED",
         "ok": (cap_clash_max.proof["capacity"] == 3.0
                and cap_clash_max.proof["capacity_source"] == "kb")},
    ]

    # 语料核查：T/ITS 0293 五份原文里有没有"区段容量/最小间隔"的数值条款
    src = Path(__file__).resolve().parents[1] / "docs" / "_sources"
    hits = {}
    for p in sorted(src.glob("*.txt")):
        t = p.read_text(encoding="utf-8")
        hits[p.name] = {"容量": t.count("容量"), "间隔": t.count("间隔"),
                        "HasTrainCapacity": t.count("HasTrainCapacity"),
                        "HasSectionCapacity": t.count(CAPACITY_PRED),
                        "HasMinHeadway": t.count(GAP_PRED)}
    corpus = {
        "files": len(hits),
        "has_train_capacity": sum(v["HasTrainCapacity"] for v in hits.values()),
        "has_section_capacity": sum(v["HasSectionCapacity"] for v in hits.values()),
        "has_min_headway": sum(v["HasMinHeadway"] for v in hits.values()),
        "rows": [{"file": k, **v} for k, v in hits.items()],
    }
    return {"rows": rows, "corpus": corpus}


def run_direction_probe() -> list[dict]:
    """N20：加了方向以后，旧结论不能变；开了方向，缺方向必须拒判。"""
    from tfm.check import check_capacity_kb, check_gap_kb
    from tfm.knowledge.facts import Fact, FactStore
    from tfm.tsrl import parse

    def store(*texts: str) -> FactStore:
        s = FactStore()
        for t in texts:
            s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
        return s

    both = store('Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "down")',
                 "Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 10, 20)")
    same = store('Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "up")',
                 "Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 15, 20)")
    mixed = store('Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "down")',
                  "Occupancy(T1, Section_BC, 10, 12)", "Occupancy(T2, Section_BC, 12.5, 14)")
    missing = store("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 10, 20)")

    old = check_capacity_kb(both, section="Section_BC", capacity=1)
    new = check_capacity_kb(both, section="Section_BC", capacity=1, direction_aware=True)
    same_dir = check_capacity_kb(same, section="Section_BC", capacity=1, direction_aware=True)
    gap_old = check_gap_kb(mixed, section="Section_BC", min_gap=2)
    gap_new = check_gap_kb(mixed, section="Section_BC", min_gap=2, direction_aware=True)
    nodir = check_capacity_kb(missing, section="Section_BC", capacity=1, direction_aware=True)
    return [
        {"case": "一上一下同时占用，容量 1（默认不分方向）", "status": old.status,
         "detail": f"peak={old.proof['peak']}", "expect": "CONFLICT / peak=2（旧行为不变）",
         "ok": old.status == "CONFLICT" and old.proof["peak"] == 2},
        {"case": "同上，开启方向（复线）", "status": new.status,
         "detail": f"peak={new.proof['peak']} by_dir={new.proof['peak_by_direction']}",
         "expect": "ENTAILED / 每方向 1",
         "ok": new.status == "ENTAILED" and new.proof["peak_by_direction"] == {"up": 1, "down": 1}},
        {"case": "同向上行两列车交叠，容量 1", "status": same_dir.status,
         "detail": f"up={same_dir.proof['peak_by_direction']['up']}", "expect": "CONFLICT",
         "ok": same_dir.status == "CONFLICT" and same_dir.proof["peak_by_direction"]["up"] == 2},
        {"case": "反向相邻 0.5，要求 2（默认）", "status": gap_old.status,
         "detail": f"compared={gap_old.proof['compared']}", "expect": "REFUTED（旧行为）",
         "ok": gap_old.status == "REFUTED"},
        {"case": "同上，开启方向", "status": gap_new.status,
         "detail": f"compared={gap_new.proof['compared']}", "expect": "ENTAILED / 不跨方向比较",
         "ok": gap_new.status == "ENTAILED" and gap_new.proof["compared"] == 0},
        {"case": "开启方向但缺方向事实", "status": nodir.status,
         "detail": f"codes={','.join(nodir.codes)}", "expect": "NOT_APPLICABLE / direction_unknown",
         "ok": nodir.status == "NOT_APPLICABLE" and nodir.codes == ("direction_unknown",)},
    ]


def build_report(bench: list[dict], held: list[dict],
                 kb: list[dict] | None = None, probe: dict | None = None,
                 proj: list[dict] | None = None,
                 reader: dict | None = None,
                 multi: list[dict] | None = None,
                 thr: dict | None = None,
                 dirs: list[dict] | None = None) -> str:
    L = ["# N8 结构约束检查器评测（真实运行结果）", "",
         "生成脚本：`bench/check_runner.py`。口径：状态、诊断码、数值三者全对才算对。", ""]
    okb = sum(r["ok"] for r in bench)
    L += ["## 1. B2（bench 内，15 条）", "",
          f"**完全正确 {okb}/{len(bench)}**"
          f"（状态 {sum(r['ok_status'] for r in bench)}/{len(bench)}，"
          f"诊断 {sum(r['ok_diag'] for r in bench)}/{len(bench)}，"
          f"数值 {sum(r['ok_value'] for r in bench)}/{len(bench)}）", "",
          "| 样本 | 类别 | 判定 | 金标准 | 数值 | 诊断码 | 结论 |",
          "|---|---|---|---|---|---|---|"]
    for r in bench:
        L.append(f"| {r['sample_id']} | {r['kind']} | {r['status']} | {r['gold']} | "
                 f"{'' if r['value'] is None else r['value']} | "
                 f"{','.join(r['codes']) or '—'} | {'✅' if r['ok'] else '❌'} |")
    okh = sum(r["ok"] for r in held)
    L += ["", "## 2. 留出集（bench 外，8 条）", "",
          f"**正确 {okh}/{len(held)}**", "",
          "| 用例 | 期望类别 | 得到类别 | 期望判定 | 得到判定 | 结论 | 手算依据 |",
          "|---|---|---|---|---|---|---|"]
    for r in held:
        L.append(f"| {r['case']} | {r['want_kind']} | {r['kind']} | {r['want']} | "
                 f"{r['status']} | {'✅' if r['ok'] else '❌'} | {r['why']} |")
    L += ["", "## 3. 说明", "",
          "- 留出集含 2 条**控制组**（应落到 `none`），用来证明本层没有抢 N4/N5 的题。",
          "- 判定语义按 `src/tfm/check/core.py` 顶部映射表：容量违规记 `CONFLICT`，"
          "间隔/拓扑/单位违规记 `REFUTED`。这是**约定**，与 N2 的 `CONFLICT`（互斥）对齐。",
          "- 未覆盖：多区段同时占用、容量随区段变化、周期占用、跨区段路径连通性。"]
    if kb:
        L += ["", "## 4. KB 路径对照（N13：从事实库读 `Occupancy/4`）", "",
              f"**两条路径一致 {sum(r['same'] for r in kb)}/{len(kb)}**", "",
              "| 样本 | 类别 | 文本路径 | KB 路径 | 金标准 | 一致？ |",
              "|---|---|---|---|---|---|"]
        for r in kb:
            L.append(f"| {r['sample_id']} | {r['kind']} | {r['text']} | {r['kb']} | "
                     f"{r['gold']} | {'✅' if r['same'] else '❌'} |")
        if probe:
            L += ["", f"**端点未知探针**：`{probe['status']}`（诊断 `{','.join(probe['codes'])}`），"
                      f"未判窗口 `{','.join(probe['open'] or [])}`；{probe['note']}"]
    if proj:
        L += ["", "## 5. 时间投影探针（N15：`as_of` → 时点态，规则是否因此触发）", "",
              "同一条 `Occupancy(T1, Section_BC, 10, 20)`，只改 `as_of`；判定由规则触发得出。", "",
              "| 情形 | as_of | 派生事实 | 判定 |", "|---|---|---|---|"]
        for r in proj:
            L.append(f"| {r['label']} | {'—' if r['as_of'] is None else r['as_of']} | "
                     f"{r['derived']} | {r['verdict']} |")
        L += ["", "判定应读作：窗内才 `ENTAILED`；起点前、右端、无 `as_of` 都是 `UNKNOWN`。"
                  "右端相等不算占用（半开区间），无 `as_of` 不投影（没有默认时刻）。"
                  "最后一行查的是 `Section_XY`，它的窗止端是 `\"open\"`，所以不投影、答 `UNKNOWN`"
                  "（表里的「派生事实」是整个视图的条数，含 T1 的那一条）。"]
    if reader:
        L += ["", "## 6. 读窗一致性（N16：只允许一份实现）", "",
              f"**检查层 / 投影层逐窗一致 {reader['agree']}/{reader['total']}**", "",
              "| 列车 | 读取层状态 | 检查层读到 | 投影层处置 | 一致？ |",
              "|---|---|---|---|---|"]
        for r in reader["rows"]:
            got = "—" if r["check"] == (None, None) else f"[{r['check'][0]}, {r['check'][1]}]"
            L.append(f"| {r['train']} | {r['reader']} | {got} | {r['projection']} | "
                     f"{'✅' if r['same'] else '❌'} |")
        L += ["", "三个状态的含义：`ok` 两端都是数；`open` 止端未知（不投影）；"
                  "`malformed` 起端不是数（同样不投影，且记 `signature` 诊断）。"]
    if multi:
        L += ["", "## 7. 同车多段（N17：按段算，不按车压一条）", "",
              f"**符合预期 {sum(m['ok'] for m in multi)}/{len(multi)}**", "",
              "| 情形 | 得到判定 | 明细 | 期望 | 结论 |", "|---|---|---|---|---|"]
        for m in multi:
            L.append(f"| {m['case']} | {m['status']} | {m['detail']} | {m['expect']} | "
                     f"{'✅' if m['ok'] else '❌'} |")
        L += ["", "第 1 行是这个单元要修的错答案：旧实现按车只留最后一条窗，"
                  "同车两段交叠会被算成峰值 1 并判「够用」。第 3 行是 D-25 的语义约定："
                  "同车分段是连续作业，不计间隔违规。"]
    if thr:
        from tfm.check.limits import CAPACITY_PRED, GAP_PRED
        rows, corpus = thr["rows"], thr["corpus"]
        L += ["", "## 8. 阈值来源（N19：数字从哪来，必须能查）", "",
              f"**符合预期 {sum(r['ok'] for r in rows)}/{len(rows)}**", "",
              "| 情形 | 解析出的阈值 | 来源 | 判定 | 期望 | 结论 |",
              "|---|---|---|---|---|---|"]
        for r in rows:
            v = "—" if r["threshold"] is None else f"{r['threshold']:g}"
            L.append(f"| {r['case']} | {v} | `{r['source']}` | {r['status']} | "
                     f"{r['expect']} | {'✅' if r['ok'] else '❌'} |")
        L += ["",
              "语料核查（`docs/_sources/` 下 T/ITS 0293 原文）：",
              "",
              "| 事实 | 计数 |", "|---|---|",
              f"| 出现的标准文件数 | {corpus['files']} |",
              f"| `HasTrainCapacity`（列车容量）出现次数 | {corpus['has_train_capacity']} |",
              f"| `{CAPACITY_PRED}`（区段容量，本地扩展）出现次数 | {corpus['has_section_capacity']} |",
              f"| `{GAP_PRED}`（最小追踪间隔，本地扩展）出现次数 | {corpus['has_min_headway']} |",
              "",
              "结论：T/ITS 0293 只定义**车的容量**（`HasTrainCapacity`/`HasTruckCapacity`）与"
              "消息交互的\"最长答复间隔\"，**没有**\"区段容量\"或\"最小追踪间隔\"的数值条款。"
              "所以这两个阈值在标准里**取不到**，只能来自调用方或题面；本层的职责是"
              "把它们标清楚、缺了就不判，而不是假装是从标准抽出来的。",
              "",
              "最后三行是 N21 的收口：库里同区段给出两个不同值时，默认**拒判**"
              "（`threshold_conflict`），不再取 max 蒙一个；要旧行为必须显式写 "
              "`threshold_policy=\"max\"`。"]
    if dirs:
        L += ["", "## 9. 方向（N20：默认不分方向，开启后按复线假设各算各的）", "",
              f"**符合预期 {sum(d['ok'] for d in dirs)}/{len(dirs)}**", "",
              "| 情形 | 得到判定 | 明细 | 期望 | 结论 |", "|---|---|---|---|---|"]
        for d in dirs:
            L.append(f"| {d['case']} | {d['status']} | {d['detail']} | {d['expect']} | "
                     f"{'✅' if d['ok'] else '❌'} |")
        L += ["", "两件事同时钉住：① 默认 `direction_aware=False` 时结论与 N18 **逐字不变**"
                  "（第 1、4 行）；② 开启后缺方向**拒判**而不是猜（第 6 行）。"
                  "第 2、5 行是真实增益：一上一下各占一条轨道、容量 1 时旧实现报假违规，"
                  "反方向相邻也不再被当成追踪过近。"]
    return "\n".join(L) + "\n"


def main() -> int:
    bench, held = run_bench(), run_heldout()
    kb, probe = run_kb_compare(), run_kb_open_probe()
    proj = run_projection_probe()
    reader = run_reader_consistency()
    multi = run_multi_segment_probe()
    thr = run_threshold_probe()
    dirs = run_direction_probe()
    OUT.mkdir(exist_ok=True)
    (OUT / "n8_report.md").write_text(
        build_report(bench, held, kb, probe, proj, reader, multi, thr, dirs), encoding="utf-8")
    (OUT / "n8_detail.json").write_text(
        json.dumps({"bench": bench, "heldout": held, "kb_compare": kb,
                    "kb_open_probe": probe, "projection_probe": proj,
                    "reader_consistency": reader, "multi_segment": multi,
                    "threshold_probe": thr, "direction_probe": dirs},
                   ensure_ascii=False, indent=2),
        encoding="utf-8")
    okb, okh = sum(r["ok"] for r in bench), sum(r["ok"] for r in held)
    oks = sum(r["same"] for r in kb)
    okt = sum(r["ok"] for r in thr["rows"])
    okd = sum(d["ok"] for d in dirs)
    print(f"B2 完全正确 {okb}/{len(bench)}；留出集 {okh}/{len(held)}；"
          f"KB 路径一致 {oks}/{len(kb)}；端点未知探针 {probe['status']}；"
          f"阈值来源 {okt}/{len(thr['rows'])}；方向 {okd}/{len(dirs)}")
    for r in bench + held:
        if not r["ok"]:
            print("  失败：", r)
    for r in thr["rows"]:
        if not r["ok"]:
            print("  阈值失败：", r)
    for r in dirs:
        if not r["ok"]:
            print("  方向失败：", r)
    return 0 if (okb == len(bench) and okh == len(held)
                 and okt == len(thr["rows"]) and okd == len(dirs)) else 1


if __name__ == "__main__":
    raise SystemExit(main())
