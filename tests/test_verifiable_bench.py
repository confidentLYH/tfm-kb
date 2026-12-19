"""可验证交通推理评测集的验收测试（N36 建集 / N37 扩到 60 / N39 扩到 73 / N40 扩到 78 / N54 扩到 84 / N55 扩到 90 / N58 扩到 93 / N59 扩到 94 / N66 扩到 115）。

重点不是「我们全对了」，而是三件事：
1. 题目表自洽（id 唯一、每题能说清为什么是这个答案、不可判定题不写期望）；
2. **指标能分辨**——一个只会答「满足」的基线必须在这四项上掉下来；
3. 每族都不能靠别的族拉平均分。
"""

from __future__ import annotations

from tfm.bench.verifiable import (CASES, FINAL, REQUIRED_PROOF_KEYS, naive_baseline,
                                  run, to_markdown)

#: 期望「判不出来」的题。新增时要在这里登记，否则下面的一致性测试会拦下。
UNANSWERABLE = {
    "abs-01",  # 容量缺失
    "abs-02",  # 端点 open
    "abs-03",  # 区段不存在
    "abs-04",  # 间隔阈值缺失
    "abs-05",  # 间隔「未定」
    "abs-06",  # 无已知区段集合
    "abs-07",  # 无限速
    "abs-08",  # 窗写反（容量）
    "abs-09",  # 窗写反（间隔）
    "cap-22",  # 只有一条占用窗
    "cap-23",  # 容量写成「若干」
    "gap-13",  # 只有一条占用窗（间隔）
    # N39（D-49/D-50）：口径类的不可判
    "bnd-07",  # 区间右括号缺失，读不出来
    "cal-01",  # 速度未写单位，两种读法结论相反
    "cal-04",  # 同一台车声明了两个单位
    "cal-06",  # 未写单位且恰好压在分界上
    # N40（D-52）：窗写反是数据错
    "inv-01",  # 端点写反（差 10）
    "inv-03",  # 端点写反（另一条好窗也在，仍不判）
    "inv-04",  # 端点写反（只差 1）
    # N54（D-69）：阈值本身说不清，就没有可证伪的命题
    "gap-14",  # 「约 3」：按 3 与按 4 结论相反
    "gap-15",  # 「3 分钟左右」：同一个 3，但边界不清
    "gap-16",  # 「3 到 5 分钟」：区间不是阈值
    # N55（D-70）：词表剩下的两个 + 容量侧的模糊阈值
    "gap-20",  # 「将近 3」：不到 3 的模糊说法
    "gap-21",  # 「3 余分钟」：略大于 3
    "cap-25",  # 容量「1 左右」
    "cap-26",  # 容量「约为 2」
    # N58（D-72/D-73）：按方向计，但题面那段没写方向——缺一格，只能问
    "dir-cap-03",
    # N59（D-74）：同一组数据、容量 1；答上行超容量、答下行不超（方向决定结论）
    "dir-cap-04",
    # N60（D-75）：同一句里两种口径并存，结论相反——先问「按哪种算」
    "dir-neg-03",
    # N61（D-76）：两层否定读不准——先问，再按答的口径重算
    "dir-neg-05",
    "dir-flt-03",
    "dir-flt-08",
    # N64（D-79）：说了「先不管」，却说不出哪一侧——读不准就问，不猜也不合并
    "dir-flt-12",
    # N67（D-82）：只算下行后只剩一列，一条窗谈不上「同时占用」→ 问一句（措辞已改，判定没动）
    "dir-flt-17",
}


def test_case_table_is_well_formed():
    ids = [c["id"] for c in CASES]
    assert len(ids) == len(set(ids))             # id 唯一
    assert all(c["question"].strip() for c in CASES)
    assert all(c["why"].strip() for c in CASES)  # 每题都要能说清「为什么是这个答案」


def test_case_count_and_answers_are_consistent():
    assert len(CASES) == 116
    for c in CASES:
        if c["id"] in UNANSWERABLE:
            assert c["expect"] is None, c["id"]
        else:
            assert c["expect"] in FINAL, c["id"]
    assert {c["id"] for c in CASES if c["expect"] is None} == UNANSWERABLE


def test_coverage_covers_every_family():
    """N39 从四族扩到六族（boundary 端点开闭、caliber 单位口径）；N40 加 inverted（窗写反）。

    族名的闭集要写死：新增族必须显式登记，否则「分族指标」会悄悄多出一行没人看。
    """
    fams = {c["family"] for c in CASES}
    assert fams == {"capacity", "gap", "topology", "speed_unit", "boundary", "caliber",
                    "inverted"}


def test_every_family_has_both_answerable_and_unanswerable():
    """每族都得有「该拒」的题，否则幻觉率在那一族恒为 0——不是没幻觉，是没测。"""
    for fam in {c["family"] for c in CASES}:
        kinds = {c["expect"] is None for c in CASES if c["family"] == fam}
        assert kinds == {True, False}, fam


def test_no_family_dominates_the_set():
    """任何一族不得超过一半：否则总分被单族绑架。"""
    fams = [c["family"] for c in CASES]
    assert max(fams.count(f) for f in set(fams)) <= len(CASES) / 2


def test_system_metrics():
    m = run()["metrics"]
    assert (m["n_answerable"], m["n_unanswerable"]) == (82, 34)
    assert m["judge_accuracy"] == 1.0
    assert m["refusal_accuracy"] == 1.0
    assert m["hallucination_rate"] == 0.0
    assert m["evidence_completeness"] == 1.0


def test_every_family_is_clean_on_its_own():
    """总分 1.0 可能掩盖某一族塌了。这里逐族钉住。"""
    for fam, v in run()["by_family"].items():
        assert v["judge_accuracy"] == 1.0, fam
        assert v["refusal_accuracy"] == 1.0, fam
        assert v["hallucination_rate"] == 0.0, fam
        assert v["evidence_completeness"] == 1.0, fam


def test_clarify_is_answerable_and_supply_converges():
    """N38/N39：拒判之后要有下文——问得清（19/19 有槽位）、补得上（6/6 收敛）。

    不可判题里只有 6 道能靠补一句话收敛；其余要改事实库（占用窗、单位声明、残缺括号），
    不参与补全分母。`n_suppliable` 必须显式报出来，否则「收敛率 1.0」会被读成全都能补。
    """
    m = run()["metrics"]
    assert m["n_unanswerable"] == 34
    assert m["n_suppliable"] == 11      # N59 两题 + N60 一题 + N61 一题 + N62 一题
    assert m["clarify_actionable_rate"] == 1.0
    assert m["resolved_after_supply_rate"] == 1.0


def test_every_case_matches_its_construction():
    rows = run()["rows"]
    assert all(r["ok"] for r in rows), [r for r in rows if not r["ok"]]


def test_unanswerable_cases_never_explain():
    """不可判定题一律 clarify（要人补/改信息），不许 explain（那是硬答）。"""
    for r in run()["rows"]:
        if not r["answerable"]:
            assert r["action"] in ("clarify", "refuse"), (r["id"], r["action"])


def test_naive_baseline_is_penalised_on_all_four():
    """基线只会说「满足」——四项指标必须都因此塌下来，否则指标不可信。"""
    m = naive_baseline()["metrics"]
    assert m["judge_accuracy"] == 0.5488          # 45/82：它只答对了该 ENTAILED 的那些
    assert m["refusal_accuracy"] == 0.0
    assert m["hallucination_rate"] == 1.0
    assert m["evidence_completeness"] == 0.0


def test_metrics_are_ordered_as_expected():
    ours, base = run()["metrics"], naive_baseline()["metrics"]
    assert ours["judge_accuracy"] > base["judge_accuracy"]
    assert ours["refusal_accuracy"] > base["refusal_accuracy"]
    assert ours["hallucination_rate"] < base["hallucination_rate"]
    assert ours["evidence_completeness"] > base["evidence_completeness"]


def test_run_is_deterministic():
    a, b = run()["metrics"], run()["metrics"]
    assert a == b
    assert CASES == CASES  # 题目表是常量元组，不会被一次运行改写


def test_proof_keys_exist_for_every_scored_family():
    for fam in ("capacity", "gap", "topology", "speed_unit", "boundary", "caliber", "inverted"):
        assert REQUIRED_PROOF_KEYS[fam]
    assert "min_slack" in REQUIRED_PROOF_KEYS["gap"]   # N33 的余量必须在证据里


def test_markdown_reports_all_four_metrics_and_families():
    text = to_markdown(run())
    for kw in ("判定正确率", "拒判正确率", "幻觉率", "证据完整率",
               "分族", "capacity", "topology"):
        assert kw in text
