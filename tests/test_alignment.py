"""N23：本体对齐台账的自检。

这组测试的作用不是"证明对齐做得好"，而是**证明台账没撒谎**：
标准谓词必须真出现在它声称的那一行；本地词表与台账必须一一对应；
声称"同名/可改名"的，元数必须真的对得上。
"""

from __future__ import annotations

from tfm.ingest.alignment import (LOOSE, STRICT, VERDICTS, by_local, check_arity_against_terms,
                                  check_coverage, check_evidence, load_ledger, summary)
from tfm.ingest.standard import load_terms

LEDGER = load_ledger()
LOCAL = {e.local: e.arity for e in LEDGER}


def test_ledger_covers_every_local_predicate():
    # N24 改名仍是 17 条；N25 把 Speed 并进 HasTrainSpeed，降为 16 条；
    # N26 把"限速"拆成位置级 SectionSpeedLimit 与列车级 Limit 两类，回到 17 条
    assert len(LEDGER) == 17
    assert len({e.local for e in LEDGER}) == 17


def test_every_standard_claim_really_appears_on_that_line():
    """防"编条款"：逐条回原文核行。"""
    assert check_evidence(LEDGER) == []


def test_verdicts_are_from_enum():
    assert {e.verdict for e in LEDGER} <= set(VERDICTS)


def test_absent_entries_have_no_standard_name():
    for e in LEDGER:
        if e.verdict == "absent":
            assert e.standard is None, f"{e.local} 标 absent 却给了标准名"


def test_non_absent_entries_have_standard_and_line():
    for e in LEDGER:
        if e.verdict != "absent":
            assert e.standard and e.line, f"{e.local} 缺少标准名或行号"


def test_coverage_against_local_vocabulary():
    """台账 vs 真实本地词表：不许有孤儿（这条会随夹具演进自动发现漏登记）。"""
    from bench.ingest_runner import local_vocabulary

    assert check_coverage(LEDGER, local_vocabulary()) == []


def test_arity_matches_standard_terms():
    terms = load_terms("bench/standards/its0293_1_rail.jsonl")
    assert check_arity_against_terms(LEDGER, terms) == []


def test_summary_numbers():
    s = summary(LEDGER)
    assert s["total"] == 17
    assert s["counts"]["absent"] == 12
    # N24 改名后 IsTrackSegment 升为 same，same 3→4，rename 2→1
    assert s["counts"]["same"] == 4
    assert s["counts"]["rename"] == 0
    assert s["counts"]["partial"] == 1
    # 严格口径：4 条同名的/精确改名的都算对齐 → 13/17
    assert s["strict_aligned"] == 4 and abs(s["strict_drift"] - 13 / 17) < 1e-9
    # 宽松口径：再加那条 partial（Rain）→ 12/17
    assert s["loose_aligned"] == 5 and abs(s["loose_drift"] - 12 / 17) < 1e-9
    # 原始口径：N11 82.35%(14/17) → N24 76.47%(13/17) → N25 75.00%(12/16)
    #          → N26 76.47%(13/17)。注意 N26 是"回升"，不是进步：
    #          拆开限速后两条都老实记 absent，反而比 N25 借名记 same 的 75.00% 略高。
    assert abs(s["raw_drift"] - 13 / 17) < 1e-9


def test_strict_is_subset_of_loose():
    assert set(STRICT) < set(LOOSE)


def test_lookup_helper():
    assert by_local(LEDGER)["Occupancy"].verdict == "absent"
    assert by_local(LEDGER)["IsTrackSegment"].verdict == "same"
    # 改名已落地：旧名不该再出现在台账里（否则本地词表与台账会对不上）
    assert "IsSection" not in by_local(LEDGER)
    # N26：限速拆成两条，且都不许冒充标准谓词
    assert by_local(LEDGER)["SectionSpeedLimit"].verdict == "absent"
    assert by_local(LEDGER)["Limit"].verdict == "absent"


def test_road_speed_limit_term_is_not_rail():
    """N26（D-34）更正：`HasSpeedLimit` 属 §5.4 道路交通，不在轨道 §6 词表里。

    这条测试固化"为什么不把轨道区段限速叫 HasSpeedLimit"：那是跨域借名。
    回原文双证据——§5.4 段内确有该词，轨道词表（抽取产物）里没有它。
    """
    from pathlib import Path

    p1 = next(p for p in Path("docs/_sources").glob("*.txt") if "0293.1" in p.name)
    lines = p1.read_text(encoding="utf-8").splitlines()
    # L442 在 §5.4（L425）到 §6（L468）之间 → 属道路交通
    assert "HasSpeedLimit" in lines[441]                       # L442
    assert lines[424].strip() == "5.4"                         # 节标题
    assert lines[467].strip() == "6"                           # 轨道章起点
    # 轨道词表里没有它，也没有任何位置级限速谓词
    rail = {t.pred for t in load_terms("bench/standards/its0293_1_rail.jsonl")}
    assert "HasSpeedLimit" not in rail
    assert not any("SpeedLimit" in p for p in rail)


def test_rename_is_recorded_in_applied_log():
    """台账必须说明"哪一条在哪一轮改成了什么"，否则改名无据可查。"""
    import json
    from pathlib import Path

    data = json.loads(Path("bench/standards/alignment.json").read_text(encoding="utf-8"))
    applied = {a["local_after"]: a for a in data["_applied"]}
    assert applied["IsTrackSegment"]["local_before"] == "IsSection"
    assert applied["IsTrackSegment"]["unit"] == "N24"
    # 改名理由必须指到行号（0293.1 L768）
    assert "L768" in applied["IsTrackSegment"]["why"]
    # N25：同一概念的两个名字合并（不是改名）
    assert applied["HasTrainSpeed"]["local_before"] == "Speed"
    assert applied["HasTrainSpeed"]["unit"] == "N25"


def test_no_legacy_speed_alias_left_in_code():
    """N25（D-33）：旧名 Speed 后跟左括号的写法已在全库清除，只剩 HasTrainSpeed。

    这条是"防止退回"的闸：任何人再写一句旧名加括号的调用，本地词表就重新分裂成两个名字，
    规则头与编译产物又会各说各话（D-20 同类静默失效）。

    注意：本文件自身不能出现该字面量，否则这条测试会扫到自己——所以模式用拼接构造。
    """
    import re
    from pathlib import Path

    pat = re.compile(r"(?<!HasTrain)\b" + "Speed" + r"\(")
    hits = []
    for d in ("bench", "tests", "examples"):
        for p in Path(d).rglob("*.py"):
            if pat.search(p.read_text(encoding="utf-8")):
                hits.append(str(p))
    assert not hits, f"仍有旧别名出现在：{hits}"


def test_standard_series_is_internally_inconsistent():
    """回原文核一条事实：0293.1 用 IsTrackSegment，0293.4 用 IsSection。

    这条测试固化"标准系列内部不一致"这一事实，防止有人以为本地原名是凭空造的。
    """
    from pathlib import Path

    root = Path("docs/_sources")
    p1 = next(p for p in root.glob("*.txt") if "0293.1" in p.name)
    p4 = next(p for p in root.glob("*.txt") if "0293.4" in p.name)
    l1 = p1.read_text(encoding="utf-8").splitlines()
    l4 = p4.read_text(encoding="utf-8").splitlines()
    assert "IsTrackSegment" in l1[767]          # L768
    assert "IsSection" in l4[713]               # L714
    assert "IsTrackSegment" not in "\n".join(l4)  # 0293.4 通篇没有 IsTrackSegment

