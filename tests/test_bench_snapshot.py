"""N37（D-46）：评测集的 JSON 快照。

为什么要快照：这套评测一旦被别处引用（论文、汇报、后续单元的「上一轮数字」），
就不能只是"跑一下看今天是多少"。快照把每一题的结论、动作、证据键钉死；
谁改了检查层或阈值解析导致行为变了，这里先红，逼人当面解释"是有意改的还是写崩了"。

更新快照的唯一正规入口：`python -m tfm.bench.verifiable --snapshot`，
并且必须在 DEVLOG 里写清为什么变。
"""

from __future__ import annotations

import json
from pathlib import Path

from tfm.bench.verifiable import (SNAPSHOT_PATH, SNAPSHOT_SCHEMA, run, snapshot)


def _load() -> dict:
    return json.loads(Path(SNAPSHOT_PATH).read_text(encoding="utf-8"))


def test_snapshot_file_exists_and_is_current_schema():
    data = _load()
    assert data["schema"] == SNAPSHOT_SCHEMA
    assert data["n_cases"] == 116
    assert len(data["rows"]) == 116


def test_snapshot_matches_live_behaviour():
    """核心断言：文件里记的"当时怎么答"必须与现在一致。"""
    data, live = _load(), snapshot(run())
    assert data["rows"] == live["rows"]
    assert data["metrics"] == live["metrics"]
    assert data["by_family"] == live["by_family"]


def test_snapshot_rows_carry_action_and_proof_keys():
    """只比 verdict 不够：换成 clarify 却还报 ENTAILED 这种错，或证据键丢了，都要抓住。"""
    for row in _load()["rows"]:
        assert row["action"] in ("explain", "clarify", "refuse"), row["id"]
        assert isinstance(row["proof_keys"], list), row["id"]
        if row["expect"] is not None:
            assert row["proof_keys"], row["id"]


def test_snapshot_is_stable_across_runs():
    a = snapshot(run())
    b = snapshot(run())
    assert a == b
