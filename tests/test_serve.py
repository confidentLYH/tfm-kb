"""N41（D-53）：外部调用接口。

两条不可让步的性质：

1. **坏输入不抛异常**。任何一行坏数据都必须变成一行 `ok=false` 的响应；
   否则一条脏数据能让整批中断，而调用方不知道是第几条。
2. **`response` 就是契约本身**，不是另造的一套。所以这里断言
   `schema_version` / `verdict` / `action` / `clarify` 与非接口路径完全一致。
"""

from __future__ import annotations

import json

import pytest

from tfm.llm.contract import dumps
from tfm.serve import ERROR_CODES, RequestError, handle, parse_request
from tfm.serve.cli import main

CAP = ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 12, 16)")


class TestParse:
    def test_minimal(self):
        req = parse_request({"question": "BC 区段容量为 1，是否超容量？"})
        assert req.question == "BC 区段容量为 1，是否超容量？"
        assert req.facts == () and req.as_of is None and req.agent is None

    def test_full(self):
        req = parse_request({"id": "q1", "question": "问", "facts": list(CAP),
                             "as_of": 15, "agent": "调度员"})
        assert req.id == "q1"
        assert req.facts == CAP
        assert req.as_of == 15.0

    def test_question_is_stripped(self):
        assert parse_request({"question": "  问  "}).question == "问"

    def test_accepts_json_string(self):
        assert parse_request('{"question": "问"}').question == "问"

    @pytest.mark.parametrize("obj,code", [
        ({}, "missing_question"),
        ({"question": ""}, "bad_question"),
        ({"question": "   "}, "bad_question"),
        ({"question": 42}, "bad_question"),
        ({"question": "问", "facts": "Occupancy(T1, Section_BC, 1, 2)"}, "bad_facts"),
        ({"question": "问", "facts": [1]}, "bad_facts"),
        ({"question": "问", "as_of": "15"}, "bad_as_of"),
        ({"question": "问", "as_of": True}, "bad_as_of"),
        ({"question": "问", "agent": 7}, "bad_agent"),
        ([1, 2], "not_object"),
        (7, "not_object"),
    ])
    def test_bad_inputs(self, obj, code):
        with pytest.raises(RequestError) as ei:
            parse_request(obj)
        assert ei.value.code == code
        assert ei.value.code in ERROR_CODES

    def test_bad_json(self):
        with pytest.raises(RequestError) as ei:
            parse_request("{not json")
        assert ei.value.code == "bad_json"

    def test_bad_fact_index_is_reported(self):
        with pytest.raises(RequestError) as ei:
            parse_request({"question": "问", "facts": [1]})
        assert ei.value.index == 0


class TestHandle:
    def test_capacity_answer_matches_contract(self):
        got = handle({"id": "q1", "question": "BC 区段容量为 1，是否超容量？",
                      "facts": list(CAP)})
        assert got["id"] == "q1" and got["ok"] is True
        r = got["response"]
        assert r["schema_version"] == "1.2"
        assert r["verdict"] == "CONFLICT"
        assert r["action"] == "explain"

    def test_response_carries_every_contract_field(self):
        r = handle({"question": "BC 区段容量为 1，是否超容量？", "facts": list(CAP)})["response"]
        for key in ("schema_version", "question", "action", "verdict", "answer",
                    "check", "codes", "clarify", "caveats", "route", "trace"):
            assert key in r, key

    def test_facts_actually_reach_the_checker(self):
        """同一个问题，给不给事实必须不同——否则接口只是个转发壳。"""
        with_facts = handle({"question": "BC 区段容量为 1，是否超容量？",
                             "facts": list(CAP)})
        without = handle({"question": "BC 区段容量为 1，是否超容量？"})
        assert with_facts["response"]["verdict"] == "CONFLICT"
        # 空库时说「未判定」，绝不给出 CONFLICT——这才是「事实真的用上了」的证据
        assert without["response"]["verdict"] != "CONFLICT"

    def test_clarify_is_structured(self):
        got = handle({"question": "T1 速度记为 30，限速 80，是否超速？",
                      "facts": ["HasTrainSpeed(T1, 30)",
                                "SectionSpeedLimit(Section_BC, 80)"]})
        r = got["response"]
        assert r["action"] == "clarify"
        assert isinstance(r["clarify"], list) and r["clarify"]

    def test_bad_fact_is_not_internal(self):
        got = handle({"id": "x", "question": "BC 区段容量为 1，是否超容量？",
                      "facts": ["Occupancy(T1, Section_BC"]})
        assert got["ok"] is False
        assert got["id"] == "x"
        assert got["error"]["code"] == "bad_fact"
        assert "index" in got["error"]

    def test_id_is_kept_when_request_is_incomplete(self):
        """缺 question 时也要回填 id，否则调用方无法定位是哪条。"""
        got = handle({"id": "q3"})
        assert got["id"] == "q3"
        assert got["error"]["code"] == "missing_question"

    @pytest.mark.parametrize("bad", [
        "not json", "", "[]", "null", '{"question": 1}', '{"question": "问", "facts": [{}]}',
    ])
    def test_never_raises(self, bad):
        got = handle(bad)
        assert isinstance(got, dict) and got["ok"] is False
        assert got["error"]["code"] in ERROR_CODES

    def test_output_is_strict_json(self):
        """`json.dumps` 默认会写出 NaN 这种非法字面量；接口层不允许。"""
        got = handle({"question": "BC 区段容量为 1，是否超容量？", "facts": list(CAP)})
        text = dumps(got)
        assert "NaN" not in text and "Infinity" not in text
        assert json.loads(text)["ok"] is True

    def test_deterministic(self):
        req = {"question": "BC 区段容量为 1，是否超容量？", "facts": list(CAP)}
        assert handle(req) == handle(req)


class TestCli:
    @staticmethod
    def _write(path, rows):
        path.write_text("\n".join(rows) + "\n", encoding="utf-8")
        return path

    def test_end_to_end_mixed(self, tmp_path):
        src = self._write(tmp_path / "in.jsonl", [
            json.dumps({"id": "a", "question": "BC 区段容量为 1，是否超容量？",
                        "facts": list(CAP)}, ensure_ascii=False),
            json.dumps({"id": "b"}, ensure_ascii=False),
            "这不是 JSON",
        ])
        dst = tmp_path / "out.jsonl"
        code = main(["--in", str(src), "--out", str(dst), "--quiet"])
        assert code == 1                       # 有错就返回非 0，流水线能察觉
        rows = [json.loads(x) for x in dst.read_text(encoding="utf-8").splitlines()]
        assert len(rows) == 3                  # 一行进、一行出，不吞不并
        assert [r["id"] for r in rows] == ["a", "b", None]
        assert [r["ok"] for r in rows] == [True, False, False]

    def test_all_good_returns_zero(self, tmp_path):
        src = self._write(tmp_path / "in.jsonl", [
            json.dumps({"question": "BC 区段容量为 1，是否超容量？",
                        "facts": list(CAP)}, ensure_ascii=False)])
        dst = tmp_path / "out.jsonl"
        assert main(["--in", str(src), "--out", str(dst), "--quiet"]) == 0
        assert json.loads(dst.read_text(encoding="utf-8").strip())["ok"] is True

    def test_blank_lines_are_skipped(self, tmp_path):
        src = self._write(tmp_path / "in.jsonl", [
            json.dumps({"id": "a", "question": "BC 区段容量为 1，是否超容量？",
                        "facts": list(CAP)}, ensure_ascii=False),
            "",
            "   ",
            json.dumps({"id": "b", "question": "BC 区段容量为 1，是否超容量？",
                        "facts": list(CAP)}, ensure_ascii=False),
        ])
        dst = tmp_path / "out.jsonl"
        main(["--in", str(src), "--out", str(dst), "--quiet"])
        assert len(dst.read_text(encoding="utf-8").splitlines()) == 2

    def test_missing_input_file_returns_two(self, tmp_path):
        assert main(["--in", str(tmp_path / "nope.jsonl"), "--quiet"]) == 2
