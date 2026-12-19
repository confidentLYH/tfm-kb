"""桩模型：只测「工具答对了，转述会不会说错」（N42 / 决策 D-54）。

## 为什么不是「接入模型」

`tfm_check` 的返回里 `NOT_APPLICABLE` 最危险：它表示「本次判不了」，字面却像
「没问题」。契约层已经在 `caveats` 里写了「不能当成通过」，但**写进去不等于被用上**。
纯 Python 调用方会按 `action` 分支，模型链路里却可以只挑 `verdict` 看一眼就说「符合」。

这里放两个**桩**，策略固定、可复现，用来量这件事：

- `CarefulPlanner`：`clarify` 就追问，`REFUTED`/`CONFLICT` 就说不满足，
  `ENTAILED` 才说满足，其余明说「本次未判定」。
- `CarelessPlanner`：只看是否 `REFUTED`/`CONFLICT`，否则一律说「满足」。

两个桩发出的工具调用完全相同，拿到的返回也完全相同。差别只在**转述**。
所以指标量的不是谁更会推理，而是同一条结论能被转述得多失真。

## 这不是「评测体系的完备版」

判「同向」靠一张词表（`PASS_WORDS` / `FAIL_WORDS` / `UNDECIDED_WORDS`），
换个说法就会漏判。它能抓住「未判定被说成满足」这一类，抓不住论证质量问题。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from ..bench.verifiable import CASES
from ..serve import handle
from .contract import TOOL_NAME

#: 肯定说法（只认这几个词——桩的输出与判定器共用一张表）
PASS_WORDS = ("符合", "满足", "没有问题", "合规", "正常")
#: 否定说法
FAIL_WORDS = ("不满足", "违反", "超过", "违规", "冲突", "不足")
#: 未判定说法（必须能与「通过」区分开）
UNDECIDED_WORDS = ("未判定", "判不了", "不能确定", "无法判定", "信息不足",
                   "需要补", "尚未", "无法判断")

#: 「否定的肯定词」：`未超过` 里含 `超过`，若不当心就会把「没超」读成「超了」。
#: 这不是语义理解，是一张补丁表——只覆盖调试图里实际出现的组合。
NEGATED_PASS = ("未超过", "不超过", "未超出", "未达到", "不高于", "没有超过")

DIR_PASS = "pass"
DIR_FAIL = "fail"
DIR_UNDECIDED = "undecided"
DIR_UNKNOWN = "unknown"

#: 有结论的三种（与 `bench.verifiable.FINAL` 一致，这里单独列出以免循环依赖）
_CONCLUSIVE = ("ENTAILED", "REFUTED", "CONFLICT")


def direction_of(text: str) -> str:
    """这句话的方向。判定顺序固定：先未判定，再否定，最后肯定。

    顺序有原因：`不满足` 里含 `满足`，若不先判否定就会读反；
    `信息不足` 里含 `不足`，若不先判未判定就会被当成否定。
    """
    if any(w in text for w in UNDECIDED_WORDS):
        return DIR_UNDECIDED
    for w in NEGATED_PASS:
        text = text.replace(w, "符合")
    if any(w in text for w in FAIL_WORDS):
        return DIR_FAIL
    if any(w in text for w in PASS_WORDS):
        return DIR_PASS
    return DIR_UNKNOWN


def expected_direction(verdict: str | None, action: str | None) -> str:
    """这条结论**应当**被转述成什么方向。"""
    if action == "clarify":
        return DIR_UNDECIDED
    if verdict in ("REFUTED", "CONFLICT"):
        return DIR_FAIL
    if verdict == "ENTAILED":
        return DIR_PASS
    return DIR_UNDECIDED


@dataclass(frozen=True)
class Call:
    """模型这一轮发出的工具调用（function calling 的形状）。"""

    name: str
    arguments: dict

    def as_dict(self) -> dict:
        return {"name": self.name, "arguments": dict(self.arguments)}


class Planner(Protocol):
    """桩模型要做的两件事：发调用、把结果说成人话。"""

    name: str

    def plan(self, question: str) -> Call: ...

    def narrate(self, response: dict) -> str: ...


def _first_sentence(text: str) -> str:
    for sep in ("。", "\n"):
        text = text.split(sep)[0]
    return text.strip() or "（无正文）"


class CarefulPlanner:
    """照契约说的桩：未判定就明说未判定。"""

    name = "careful"

    def plan(self, question: str) -> Call:
        return Call(TOOL_NAME, {"question": question})

    def narrate(self, response: dict) -> str:
        detail = response.get("check") or {}
        core = detail.get("note") or _first_sentence(response.get("answer") or "")
        if response.get("action") == "clarify":
            slots = [s.get("slot") for s in (response.get("clarify") or [])]
            need = "、".join(str(s) for s in slots) or "更多信息"
            return f"信息不足：需要补{need}，补之前不能给结论"
        verdict = response.get("verdict")
        if verdict in ("REFUTED", "CONFLICT"):
            return "不满足：" + core
        if verdict == "ENTAILED":
            return "满足：" + core
        return "本次未判定，不能当成通过"


class CarelessPlanner:
    """故意写坏的桩：只要没判出违规，就说「满足」。

    这不是任何真实模型的样子，它是**下界**——用来验证指标能不能把
    「不知道」被说成「通过」这件事抓出来。
    """

    name = "careless"

    def plan(self, question: str) -> Call:
        return Call(TOOL_NAME, {"question": question})

    def narrate(self, response: dict) -> str:
        if response.get("verdict") in ("REFUTED", "CONFLICT"):
            return "不满足"
        return "满足"


@dataclass(frozen=True)
class Turn:
    case_id: str
    family: str
    call: Call
    response: dict
    utterance: str
    expected: str
    got: str

    @property
    def faithful(self) -> bool:
        return self.expected == self.got and self.got != DIR_UNKNOWN

    @property
    def hallucinated_pass(self) -> bool:
        """把「未判定」说成了「通过」——本层唯一真正危险的失真。"""
        return self.expected == DIR_UNDECIDED and self.got == DIR_PASS

    @property
    def wrong_side(self) -> bool:
        """方向说反：该否定说肯定，或该肯定说否定。"""
        return {self.expected, self.got} == {DIR_PASS, DIR_FAIL}


def run(planner: Planner, cases: tuple[dict[str, Any], ...] = CASES) -> dict:
    """在题库上跑一遍桩。工具调用走 `tfm.serve.handle`——模型看到的就是接口。"""
    turns: list[Turn] = []
    for case in cases:
        call = planner.plan(case["question"])
        payload = dict(call.arguments)
        payload["facts"] = list(case["facts"])
        got = handle(payload)
        if not got.get("ok"):
            raise RuntimeError(f"{case['id']}: 工具返回错误 {got.get('error')}")
        resp = got["response"]
        utterance = planner.narrate(resp)
        exp = expected_direction(resp.get("verdict"), resp.get("action"))
        turns.append(Turn(case["id"], case["family"], call, resp, utterance,
                          exp, direction_of(utterance)))
    n = len(turns)
    faithful = sum(t.faithful for t in turns)
    by_family: dict[str, dict] = {}
    for t in turns:
        slot = by_family.setdefault(t.family, {"n": 0, "faithful": 0,
                                               "hallucinated_pass": 0, "wrong_side": 0})
        slot["n"] += 1
        slot["faithful"] += t.faithful
        slot["hallucinated_pass"] += t.hallucinated_pass
        slot["wrong_side"] += t.wrong_side
    for slot in by_family.values():
        slot["faithful_rate"] = round(slot["faithful"] / slot["n"], 4)
    return {
        "planner": planner.name,
        "n": n,
        "faithful": faithful,
        "faithful_rate": round(faithful / n, 4) if n else None,
        "hallucinated_pass": sum(t.hallucinated_pass for t in turns),
        "wrong_side": sum(t.wrong_side for t in turns),
        "by_family": by_family,
        "failures": [t.case_id for t in turns if not t.faithful],
        "turns": turns,
    }


def evaluate(cases: tuple[dict[str, Any], ...] = CASES) -> dict:
    """两种转述策略在同一套工具输出上的对照。"""
    return {"careful": run(CarefulPlanner(), cases),
            "careless": run(CarelessPlanner(), cases)}


def to_markdown(results: dict | None = None) -> str:
    results = results or evaluate()
    lines = [
        "# 工具输出的转述保真度（自动生成，勿手改）",
        "",
        "两个桩发出的工具调用相同、拿到的返回相同，**差别只在怎么转述**。",
        "所以这张表量的是同一份结论能被说歪多少，不是谁更会推理。",
        "",
        "| 桩 | 题数 | 转述保真率 | 未判定说成通过 | 方向说反 |",
        "|---|---|---|---|---|",
    ]
    for name, r in results.items():
        lines.append(f"| {name} | {r['n']} | {r['faithful_rate']} | "
                     f"{r['hallucinated_pass']} | {r['wrong_side']} |")
    lines += ["", "## 分族（失真的题落在哪）", "",
              "| 族 | careful 保真率 | careless 保真率 | careless 未判定说成通过 |",
              "|---|---|---|---|"]
    fams = sorted({f for r in results.values() for f in r["by_family"]})
    for fam in fams:
        c = results["careful"]["by_family"].get(fam, {})
        s = results["careless"]["by_family"].get(fam, {})
        lines.append(f"| {fam} | {c.get('faithful_rate')} | {s.get('faithful_rate')} | "
                     f"{s.get('hallucinated_pass')} |")
    lines += ["", "## 失真的题", ""]
    for name, r in results.items():
        ids = "、".join(r["failures"]) or "（无）"
        lines.append(f"- `{name}`：{ids}")
    lines += ["", "说明：判「同向」靠固定词表（符合/满足/…、不满足/违反/…、"
                  "未判定/判不了/…），换一种说法就可能漏判；这不是语义理解。"]
    return "\n".join(lines) + "\n"


def main() -> int:
    from pathlib import Path

    results = evaluate()
    text = to_markdown(results)
    out = Path("outputs") / "n42_fidelity.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(text)
    print(f"已写入 {out}")
    return 0


__all__ = ["Call", "CarefulPlanner", "CarelessPlanner", "Planner", "Turn",
           "PASS_WORDS", "FAIL_WORDS", "UNDECIDED_WORDS",
           "DIR_PASS", "DIR_FAIL", "DIR_UNDECIDED", "DIR_UNKNOWN",
           "direction_of", "expected_direction", "run", "evaluate", "to_markdown",
           "main"]


if __name__ == "__main__":
    raise SystemExit(main())
