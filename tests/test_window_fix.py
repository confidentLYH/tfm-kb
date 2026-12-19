"""N44：空窗/写反的窗来自**题面**，重说一句就能改。

`occupancy_fix` 的意思是「去改事实库」，碰巧本题根本没有事实库；沿用这个槽位，
用户会被告知去做一件没有意义的事。所以文本路径改用 `window_fix`（可补），
`occupancy_fix` 留给真正的库改动。
"""

import pytest

from tfm.check.core import _windows, check_text
from tfm.llm.dialog import SUPPLIABLE, ClarifySession, SupplyRejected, can_supply

EMPTY = "T1 占用 [0,0)，T2 占用 [0,5)，B—C 区段容量为 1，是否超容量？"
INV = "T1 占用 [20,10)，T2 占用 [0,5)，B—C 区段容量为 1，是否超容量？"


def _session(q):
    s = ClarifySession(q)
    s.ask()
    return s


class TestSlotName:
    def test_window_fix_is_suppliable(self):
        assert can_supply("window_fix")
        assert "window_fix" in SUPPLIABLE

    def test_occupancy_fix_stays_library_only(self):
        """库里要改的窗仍然不可补——这条不能被顺手放宽。"""
        assert not can_supply("occupancy_fix")

    def test_empty_window_slot(self):
        r = check_text(EMPTY)
        assert [m["slot"] for m in r.missing] == ["window_fix"]

    def test_inverted_slot(self):
        r = check_text(INV)
        assert [m["slot"] for m in r.missing] == ["window_fix"]


class TestWindowsBySegment:
    """N48（D-61）：题面里同车两条窗是**两段**，不再是「后者覆盖前者」。

    旧语义（「同名后者覆盖」）能表达「改」，但会把同车多段吞掉：`T1 [0,5)` 与
    `T1 [10,15)` 只留后者，峰值少算、结论可能反过来。现在「改」由 `dialog.supply`
    显式替换，检查层一律按段算。
    """

    def test_same_name_kept_as_segments(self):
        w = _windows("T1 占用 [0,0)，T1 占用 [0,5)，T2 占用 [0,9)")
        got = {n: (i.lo, i.hi) for n, i, _ in w}
        assert len(w) == 3
        assert got["T1#1"] == (0.0, 0.0)
        assert got["T1#2"] == (0.0, 5.0)

    def test_single_segment_keeps_plain_name(self):
        w = _windows("T1 占用 [0,5)，T2 占用 [0,9)")
        assert [n for n, _i, _r in w] == ["T1", "T2"]

    def test_bench_has_no_duplicate_windows(self):
        """题库里不允许同车两条窗——两段的语义要单独测，不能混进基准题。"""
        from tfm.bench.verifiable import CASES
        from tfm.check.core import _INTERVAL_RE
        for c in CASES:
            names = [m.group(1) for m in _INTERVAL_RE.finditer(c["question"])]
            assert len(names) == len(set(names)), c["id"]


class TestSupplyEndToEnd:
    def test_empty_window_fixed_by_one_sentence(self):
        s = _session(EMPTY)
        out = s.supply("[0,5)")
        assert out["verdict"] == "CONFLICT"
        assert "empty_window" not in (out["check"]["codes"] or ())

    def test_bare_window_gets_train_name(self):
        """只说 `[0,5)` 也能落到 target 上，与显式带车名的结果一致。"""
        a = _session(EMPTY).supply("[0,5)")
        b = _session(EMPTY).supply("T1 占用 [0,5)")
        assert a["verdict"] == b["verdict"] == "CONFLICT"

    def test_inverted_fixed_by_one_sentence(self):
        s = _session(INV)
        assert s.supply("[10,20)")["verdict"] == "ENTAILED"

    @pytest.mark.parametrize("bad", ["就按原样吧", "", "  "])
    def test_rejects_answer_without_window(self, bad):
        s = _session(EMPTY)
        with pytest.raises(SupplyRejected) as ei:
            s.supply(bad)
        assert ei.value.reason == "no_text"

    def test_rejected_then_retry(self):
        """拒收之后还能再答——拒收不该把会话卡死。"""
        s = _session(EMPTY)
        with pytest.raises(SupplyRejected):
            s.supply("就按原样吧")
        assert s.supply("[0,5)")["verdict"] == "CONFLICT"
