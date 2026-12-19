"""N35 示例：把结果交给上游大模型时，别只给一段中文。

    $env:PYTHONPATH="src;."; python examples/13_llm_contract.py

散文里那句"余量 1 列（不等于可加开一列车）"，上游模型经常只抄前半句。
这里把结论、证据、限制条件分成三块同时给出，限制条件由字段派生，不与结论脱节。
"""

from __future__ import annotations

import json

from tfm.knowledge.facts import Fact, FactStore
from tfm.llm import SCHEMA_VERSION, ask_json, dumps, tool_schema
from tfm.tsrl import parse

TWO = ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 12, 16)")


def store(*items) -> FactStore:
    s = FactStore()
    for t in items:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


def main() -> int:
    s = store(*TWO)

    print(f"== 1 一次调用拿到的结构（schema_version={SCHEMA_VERSION}）==")
    payload = ask_json("BC 区段容量为 3，是否超容量？", store=s)
    print(dumps(payload, indent=2))
    print()

    print("== 2 只看机器可读的部分 ==")
    check = payload["check"]
    print(f"  kind={check['kind']} status={check['status']} "
          f"peak={check['proof']['peak']} slack={check['proof']['slack']}")
    print("  caveats:")
    for c in payload["caveats"]:
        print(f"    - {c}")
    print()

    print("== 3 同一个问题换成时刻口径，caveats 会跟着变 ==")
    at = ask_json("BC 区段在 15 时容量为 1，是否超容量？", store=s)
    print(f"  verdict={at['verdict']}  slack={at['check']['proof']['slack']}")
    for c in at["caveats"]:
        print(f"    - {c}")
    print()

    print("== 4 问一个库里没有的区段：不编造 ==")
    ghost = ask_json("ZZ 区段容量为 1，是否超容量？", store=s)
    print(f"  action={ghost['action']} verdict={ghost['verdict']}")
    print(f"  caveats={ghost['caveats']}")
    print()

    print("== 5 注册给上层用的工具定义（节选）==")
    schema = tool_schema()
    fn = schema["function"]
    print(f"  name={fn['name']}")
    print(f"  params={list(fn['parameters']['properties'])} required={fn['parameters']['required']}")
    print(f"  desc={fn['description']}")
    print()
    print("严格 JSON 校验：", json.dumps(json.loads(dumps(payload)), ensure_ascii=False)[:40], "…  OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
