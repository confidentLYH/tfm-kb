"""N92：TSRL 边集上的确定性拓扑可达性（多层面扩展之一）。

边界：
- 只在题面已给的「运行区段：…」清单上做无向图 BFS，不引入清单外的边或常识；
- 不给清单仍走 handoff.reachability，不猜；
- 「申报在 X—Y 区段」仍只判直达边存在性（不改成可达性），口径不混。
"""

from __future__ import annotations

from tfm.explain import answer


class TestReachability:
    def test_两跳可达带路径证据(self):
        r = answer("运行区段：A—B、B—C；A 能到 C 吗")
        assert r.action == "explain" and r.mode in (None, "check")
        assert r.verdict == "ENTAILED"
        assert "可达路径：A—B—C" in r.text and "共 2 段" in r.text
        proof = (r.detail.get("check") or r.detail or {})
        # 结论与路径写进正文；proof 通过 answers 的 check 结果或文本均可核对
        assert "区段拓扑可达性" in r.text

    def test_三跳可达(self):
        r = answer("运行区段：A—B、B—C、C—D；从 A 能到 D 吗")
        assert r.verdict == "ENTAILED"
        assert "A—B—C—D" in r.text and "共 3 段" in r.text

    def test_不可达(self):
        r = answer("运行区段：A—B、B—C；A 能到 D 吗")
        assert r.action == "explain" and r.verdict == "REFUTED"
        assert "不可达" in r.text and "找不到连通路径" in r.text

    def test_只在清单内搜索(self):
        # 清单里没有 A/C 的边：不能拿常识猜，必须判不可达并写明只在清单内搜索
        r = answer("运行区段：D—E；A 能到 C 吗")
        assert r.verdict == "REFUTED"
        assert "只在清单内搜索" in r.text or "只在已给区段清单内搜索" in r.text

    def test_无清单仍转交不猜(self):
        r = answer("A 能到 C 吗")
        assert r.mode == "handoff"
        assert (r.detail.get("handoff") or {}).get("kind") == "reachability"

    def test_直达边存在性口径不变(self):
        r = answer("运行区段：A—B、B—C；申报在 A—C 区段")
        assert r.verdict == "REFUTED"
        assert "区段拓扑存在性" in r.text and "拓扑幻觉" in r.text

    def test_无向边(self):
        r = answer("运行区段：A—B、B—C；C 能到 A 吗")
        assert r.verdict == "ENTAILED" and "C—B—A" in r.text

    def test_环不会死循环(self):
        r = answer("运行区段：A—B、B—C、C—A；A 能到 C 吗")
        assert r.verdict == "ENTAILED"
        assert "可达路径：A—C" in r.text or "可达路径：A—B—C" in r.text