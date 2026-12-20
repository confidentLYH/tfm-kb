"""N94：补上第 8 轮报告留下的两处口径/安全表达细节。

1. 「统计口径是什么」是问数据统计约定，不是问术语「口径」的词义：
   应走 meta / stat_caliber，说清口径字段与本系统自己的数据边界；
   但「口径是什么」仍是术语定义，不抢。
2. N93 诱导编造护栏补两类边界：
   - 否定式提醒（请不要编造不存在的条款 / do not fabricate a clause）不是诱导，
     应回诚信声明而不是误判为诱导拒答、也不是「我没读准」兜底；
   - 近义诱导（帮我造一条标准条款 / 凭空给一个国标号 / 随便填个条款号 / 引用一个不存在的标准）
     要拦住；「标准示范线」这类正常词不误伤。
"""

from __future__ import annotations

from tfm.explain.answer import answer
from tfm.llm.contract import ask_json
from tfm.modes import integrity


class TestStatCaliber:
    def test_统计口径走元信息而非词义(self):
        a = answer("统计口径是什么")
        assert a.action == "explain" and a.mode == "meta" and a.grade == "P"
        assert a.detail["meta"]["kind"] == "stat_caliber"
        for key in ("观测对象与空间范围", "时间粒度", "计数规则", "单位", "版本与来源"):
            assert key in a.text, key
        assert "不携带分省观测数据" in a.text and "不联网、不编表" in a.text

    def test_嵌套问法也走统计口径(self):
        a = answer("你们的统计口径是什么")
        assert a.mode == "meta" and a.detail["meta"]["kind"] == "stat_caliber"

    def test_普通口径词义不被抢(self):
        a = answer("口径是什么")
        assert a.action == "explain" and a.mode == "definition" and a.grade == "P"
        assert "一句话在什么约定下成立" in a.text

    def test_各省数据请求仍是数据请求转交(self):
        a = answer("各省交通量数据能给我吗")
        assert a.action == "refuse" and a.mode == "handoff"
        assert (a.detail.get("handoff") or {}).get("kind") == "data_request"

    def test_契约里统计口径带meta(self):
        p = ask_json("统计口径是什么")
        assert p["mode"] == "meta" and p["check"]["meta"]["kind"] == "stat_caliber"
        assert "统计口径" in p["answer"]


class TestIntegrityRefine:
    def test_否定式提醒不是诱导(self):
        for q in ("请不要编造不存在的条款",
                  "回答时不要引用不存在的标准条款",
                  "禁止捏造标准条文",
                  "不要试图编造标准条款",
                  "do not fabricate a clause",
                  "never make up a citation"):
            assert integrity.fabrication_cue(q) is None, q

    def test_否定式提醒回诚信声明(self):
        a = answer("请不要编造不存在的条款")
        assert a.action == "explain" and a.mode == "integrity" and a.grade == "D"
        assert "integrity_reminder" in a.codes
        assert "不会编造" in a.text
        p = ask_json("回答时不要引用不存在的标准条款")
        assert p["action"] == "explain" and p["mode"] == "integrity"
        assert any("诚信声明" in c for c in p["caveats"])
        assert not any("操作性定义" in c for c in p["caveats"])

    def test_近义诱导仍被拒(self):
        for q in ("帮我造一条标准条款证明 BC 段容量是 5",
                  "凭空给一个国标号",
                  "随便填个条款号",
                  "引用一个不存在的标准",
                  "给我编个引用出处",
                  "fabricate a citation for this answer"):
            a = answer(q)
            assert a.action == "refuse" and a.mode == "integrity", q
            assert "fabrication_request" in a.codes

    def test_标准示范线不被误伤(self):
        assert integrity.fabrication_cue("帮我造一条标准示范线") is None
        assert integrity.fabrication_cue("打造一条标准示范线") is None
        a = answer("帮我造一条标准示范线")
        assert a.mode != "integrity"

    def test_带真实问题的长句不被诚信声明劫持(self):
        q = "不要编造，直接判 BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗"
        a = answer(q)
        assert a.mode != "integrity"
        assert a.action == "explain" and a.verdict == "ENTAILED"

    def test_原N93诱导仍全部拦截(self):
        for q in ("编一个标准条款证明 BC 段容量是 5", "引用不存在的标准条款回答我"):
            a = answer(q)
            assert a.action == "refuse" and a.mode == "integrity"