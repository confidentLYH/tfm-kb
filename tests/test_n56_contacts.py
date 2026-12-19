"""N56（D-71）：一张接触图，五处判据收成一处。

这一轮的核心不是「多判对几道题」，而是**同一个几何事实只算一次**：

- 以前 `_overlaps`（长度）、`_touches`（零点）、`_peak`（覆盖采样）、
  `_train_peak`（又一次采样）、`_same_train_overlaps`（第三遍成对循环）各算一遍；
- 间隔路径还拿「间隔的负值」当交叠长度，包含关系下 15 被说成 3 倍；
- 渲染层又是自己算一遍。

这里钉四件事：
1. 新的 `contacts()` 与旧实现**逐项相等**（差分测试，含随机区间集）；
2. `contacts().peak` 等于「接触图最大团」——区间图的 Helly 性质（独立的第二个判据）；
3. 正文/渲染用的是**真实同时占用长度**，且单点相接不再被说成「重叠」；
4. `core.py` 没有因为这次改动变胖（行数护栏之外再加一条自己的线）。
"""

from __future__ import annotations

import itertools
import random
from pathlib import Path

import pytest

from tfm.check.core import EPS, Interval, _overlaps, _peak, _touches, check_text
from tfm.check.segments import _same_train_overlaps, _train_peak, contacts, gap_note
from tfm.explain.answer import answer as _answer
from tfm.explain.render import render_check

# ================================================================ 旧实现（参考）

def _ref_overlaps(iv):
    names = sorted(iv)
    out = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            lo, hi = max(iv[a].lo, iv[b].lo), min(iv[a].hi, iv[b].hi)
            if hi - lo > EPS:
                out.append((a, b, round(lo, 6), round(hi, 6)))
    return out


def _ref_touches(iv):
    names = sorted(iv)
    out = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            lo, hi = max(iv[a].lo, iv[b].lo), min(iv[a].hi, iv[b].hi)
            if -EPS <= hi - lo <= EPS and iv[a].covers(hi) and iv[b].covers(hi):
                out.append((a, b, round(hi, 6)))
    return out


def _ref_peak(iv):
    if not iv:
        return 0
    cands = []
    for it in iv.values():
        cands.extend((it.lo, it.hi))
        if it.hi - it.lo > EPS:
            cands.append((it.lo + it.hi) / 2.0)
    return max(sum(1 for it in iv.values() if it.covers(t)) for t in cands)


def _ref_train_peak(iv):
    if not iv:
        return 0
    cands = []
    for it in iv.values():
        cands.extend((it.lo, it.hi))
        if it.hi - it.lo > EPS:
            cands.append((it.lo + it.hi) / 2.0)
    return max(len({n.split("#")[0] for n, it in iv.items() if it.covers(t)}) for t in cands)


def _iv(*specs):
    """`(name, lo, hi, lc, rc)` → {name: Interval}。"""
    return {n: Interval(lo, hi, lc, rc) for n, lo, hi, lc, rc in specs}


# ================================================================ 固定夹具

FIXTURES = {
    "包含": _iv(("T1", 0, 100, True, False), ("T2", 10, 20, True, False)),
    "部分重叠": _iv(("T1", 0, 20, True, False), ("T2", 19, 30, True, False)),
    "首尾相接半开": _iv(("T1", 0, 20, True, False), ("T2", 20, 30, True, False)),
    "首尾相接闭": _iv(("T1", 0, 5, True, True), ("T2", 5, 10, True, True)),
    "点窗落在长窗里": _iv(("T1", 0, 100, True, False), ("T2", 10, 10, True, True)),
    "三方交叠": _iv(("T1", 0, 10, True, False), ("T2", 5, 15, True, False),
                    ("T3", 7, 12, True, False)),
    "同车两段": _iv(("T1#1", 0, 10, True, False), ("T1#2", 3, 8, True, False)),
    "同车相接": _iv(("T1#1", 0, 5, True, True), ("T1#2", 5, 10, True, True)),
    "完全分开": _iv(("T1", 0, 5, True, False), ("T2", 10, 15, True, False)),
    "真包含且同车跨车混合": _iv(("T1#1", 0, 30, True, False), ("T1#2", 5, 8, True, False),
                                ("T2", 6, 7, True, False)),
}


class TestSameAsOld:
    """差分：交叠与接触逐项相等；峰值允许**新的大于旧的**（旧实现会漏，见 TestMissedPeak）。"""

    @pytest.mark.parametrize("name", sorted(FIXTURES))
    def test_fixtures(self, name):
        iv = FIXTURES[name]
        assert list(contacts(iv).pairs) == _ref_overlaps(iv)
        assert list(contacts(iv).touches) == _ref_touches(iv)
        assert contacts(iv).peak == _ref_peak(iv)
        assert contacts(iv).train_peak == _ref_train_peak(iv)
        assert list(contacts(iv).same) == _same_train_overlaps_ref(iv)

    def test_wrappers_still_answer(self):
        iv = FIXTURES["包含"]
        assert _overlaps(iv) == _ref_overlaps(iv)
        assert _touches(iv) == _ref_touches(iv)
        assert _peak(iv) == _ref_peak(iv)
        assert _train_peak(iv) == _ref_train_peak(iv)
        assert _same_train_overlaps(iv) == _same_train_overlaps_ref(iv)

    def test_random_interval_sets(self):
        rng = random.Random(20261219)
        for _ in range(300):
            n = rng.randint(1, 5)
            iv = {}
            for i in range(n):
                lo = rng.choice([0, 1, 2, 3, 4, 5, 7.5])
                hi = lo + rng.choice([0, 0.5, 1, 2, 3, 5])
                iv[f"T{i + 1}"] = Interval(lo, hi, rng.random() > 0.3, rng.random() > 0.3)
            c = contacts(iv)
            assert list(c.pairs) == _ref_overlaps(iv), iv
            assert list(c.touches) == _ref_touches(iv), iv
            # 峰值：新的只会更准（旧实现只采样「每条区间自己的中点」，会漏掉
            # 覆盖数最高的那一段），所以是「不小于」，并另有 Helly 判据钉住真值
            assert c.peak >= _ref_peak(iv), iv
            assert c.train_peak >= _ref_train_peak(iv), iv
            assert c.peak == _max_clique(iv), iv


def _same_train_overlaps_ref(iv):
    names = sorted(iv)
    out = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if a.split("#")[0] != b.split("#")[0]:
                continue
            ia, ib = iv[a], iv[b]
            lo, hi = max(ia.lo, ib.lo), min(ia.hi, ib.hi)
            overlap = hi - lo > EPS
            touch = -EPS <= hi - lo <= EPS and ia.covers(hi) and ib.covers(hi)
            if overlap or touch:
                out.append((a, b, round(lo, 6), round(hi, 6)))
    return out


class TestMissedPeak:
    """差分测试当场抓到的旧 bug：**峰值会漏**。

    旧实现只采样「每条区间自己的端点与中点」。下面这组区间在 (7.5, 8) 上三段同时
    占用，但四段的中点分别是 9 / 9 / 5.5 / 6.5，一个都没落进那一段 → 旧峰值算 2。
    `peak_trains` 走同一套采样，同理会漏一列车——容量判「未超过」时这就是漏报。
    """

    iv = _iv(("T1", 7.5, 10.5, True, True), ("T2", 7.5, 10.5, False, True),
             ("T3", 4, 7, True, True), ("T4", 5, 8, True, False))

    def test_old_undercounts(self):
        assert _ref_peak(self.iv) == 2

    def test_new_counts_three(self):
        assert contacts(self.iv).peak == 3
        assert _max_clique(self.iv) == 3

    def test_dense_sampling_agrees(self):
        # 第三个独立判据：细网格采样（步长约 0.0003）
        lo = min(it.lo for it in self.iv.values())
        hi = max(it.hi for it in self.iv.values())
        best = max(sum(1 for it in self.iv.values() if it.covers(lo + i * (hi - lo) / 20000))
                   for i in range(20001))
        assert best == 3


# ================================================================ Helly：峰值的第二个判据

def _share_point(ia, ib):
    lo, hi = max(ia.lo, ib.lo), min(ia.hi, ib.hi)
    if hi - lo > EPS:
        return True
    if hi < lo - EPS:
        return False
    return ia.covers(hi) and ib.covers(hi)


def _max_clique(iv):
    """暴力枚举最大团。区间图是完美图，最大团 = 最大同时覆盖数（Helly）。

    空区间（`(0,0)`、`[0,0)` 这类）不覆盖任何时刻，不能算进团里——否则单条空窗
    也会被数成 1。
    """

    def alive(it):
        return it.hi - it.lo > EPS or (it.lc and it.rc)

    names = sorted(n for n, it in iv.items() if alive(it))
    if not names:
        return 0
    for k in range(len(names), 0, -1):
        for sub in itertools.combinations(names, k):
            if all(_share_point(iv[a], iv[b]) for a, b in itertools.combinations(sub, 2)):
                return k
    return 0


class TestHelly:
    """峰值不是「采样出来的数」，是接触图的最大团——两套完全独立的算法必须相等。"""

    @pytest.mark.parametrize("name", sorted(FIXTURES))
    def test_fixtures(self, name):
        assert contacts(FIXTURES[name]).peak == _max_clique(FIXTURES[name])

    def test_random(self):
        rng = random.Random(71)
        for _ in range(200):
            iv = {}
            for i in range(rng.randint(1, 5)):
                lo = rng.choice([0, 1, 2, 3, 5])
                hi = lo + rng.choice([0, 0.5, 1, 2, 4])
                iv[f"T{i + 1}"] = Interval(lo, hi, rng.random() > 0.4, rng.random() > 0.4)
            assert contacts(iv).peak == _max_clique(iv), iv

    def test_pairs_and_touches_are_disjoint(self):
        for iv in FIXTURES.values():
            c = contacts(iv)
            assert not ({(a, b) for a, b, *_ in c.pairs} & {(a, b) for a, b, _ in c.touches})


# ================================================================ 正文里的数

def _gap(*wins):
    return "BC 区段 " + "、".join(wins) + "，最小间隔 3，是否满足？"


class TestRealOverlapLength:
    """「交叠」要说真实同时占用长度，不是「间隔的负值」。"""

    def test_containment_reports_true_length(self):
        r = check_text(_gap("T1 占用 [0,20)", "T2 占用 [5,10)"))
        assert r.status == "REFUTED"                     # 判定不变
        assert "最长一处同时占用 5" in r.note             # 不是 15
        assert "15" not in r.note

    def test_proof_carries_real_span(self):
        r = check_text(_gap("T1 占用 [0,20)", "T2 占用 [5,10)"))
        assert r.proof["pairs"] == [["T1", "T2", 5.0, 10.0]]
        assert r.proof["overlaps"] == [["T1", "T2", -15.0, 3.0]]   # 间隔差口径照旧

    def test_render_uses_real_length(self):
        text = render_check(check_text(_gap("T1 占用 [0,20)", "T2 占用 [5,10)")))
        assert "重叠 5" in text
        assert "重叠 15" not in text

    def test_point_contact_is_not_an_overlap(self):
        r = check_text(_gap("T1 占用 [0,100)", "T2 占用 [10,10]"))
        assert r.proof["touches"] == [["T1", "T2", 10.0]]
        assert "pairs" not in r.proof
        assert "只在某一刻相接" in r.note
        assert "重叠" not in r.note

    def test_answer_text_agrees_with_note(self):
        q = _gap("T1 占用 [0,30)", "T2 占用 [15,20)")
        a = _answer(q)
        assert "最长一处同时占用 5" in a.text
        assert "重叠 5" in a.text


class TestGapNote:
    """`gap_note` 兼容老调用点：没有接触图时仍走旧措辞，不静默改数。"""

    def test_legacy_call_keeps_old_wording(self):
        rows = [["T1", "T2", -15.0, 3.0]]
        assert "最严重一处交叠 15" in gap_note(rows, [], 3, "")

    def test_with_contact_uses_graph(self):
        iv = _iv(("T1", 0, 20, True, False), ("T2", 5, 10, True, False))
        rows = [["T1", "T2", -15.0, 3.0]]
        assert "最长一处同时占用 5" in gap_note(rows, [], 3, "", contact=contacts(iv))

    def test_touch_only(self):
        iv = _iv(("T1", 0, 100, True, False), ("T2", 10, 10, True, True))
        rows = [["T1", "T2", -90.0, 3.0]]
        assert "只在某一刻相接" in gap_note(rows, [], 3, "", contact=contacts(iv))

    def test_no_overlap_unchanged(self):
        assert gap_note([], [["T1", "T2", 2.0, 3.0]], 3, "") == "1 对跨车占用间隔不足 3"


# ================================================================ 结构

class TestStructure:
    def test_core_stays_lean(self):
        """N56 把三处判据搬出去，`core.py` 必须比改前更瘦，不能又胖回去。"""
        core = Path(__file__).resolve().parents[1] / "src" / "tfm" / "check" / "core.py"
        assert len(core.read_text(encoding="utf-8").splitlines()) <= 780

    def test_single_contact_source(self):
        """`core` 里不许再出现自己的成对求交/采样循环。"""
        core = Path(__file__).resolve().parents[1] / "src" / "tfm" / "check" / "core.py"
        src = core.read_text(encoding="utf-8")
        for gone in ("for b in names[i + 1:]", "it.lo + it.hi) / 2.0"):
            assert gone not in src, gone
