"""P1 语言层端到端演示：编译一段轨道交通领域 TSRL，展示术语库、诊断与回读。

运行：
    python examples/01_compile_rail.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tfm.tsrl import compile_source, program_to_text  # noqa: E402

SOURCE = """
module RailWaySys {
  category RailVehicles {
    class Vehicle { HasSpeed(Vehicle, Float); };
    class Train(Vehicle) {
      HasTrainSpeed(Train, Float);
      OnTrack(Train, Track);
      TrainOverSpeed(v) :- HasTrainSpeed(v, s), s > 120;
    };
  }
  category RailInfra {
    class Track { SectionSpeedLimit(Track, Float); };
    class Station { HasPlatforms(Station, Int); };
  }
  relation Connects(Entity, Entity);
  action LetHold(Train, String);
}

fact HasTrainSpeed(Train_T001, 118);
fact OnTrack(Train_T001, Track_A);
fact SectionSpeedLimit(Track_A, 120);

ask TrainOverSpeed(Train_T001);
let LetHold(Train_T001, "hold");

# 故意写错的一条：谓词未登记
fact BrakeForce(Train_T001, 3.2);
"""


def main() -> int:
    res = compile_source(SOURCE, filename="demo.tsrl")

    print("=" * 62)
    print(f"语句数 {len(res.statements)}｜术语库 {res.ontology.summary()}")
    print("=" * 62)

    print("\n[术语库] 声明的签名：")
    for line in res.report.signatures:
        print("  -", line)

    print("\n[诊断]")
    if not res.check.diagnostics:
        print("  无")
    for d in res.check.diagnostics:
        print(f"  {d}")

    print(f"\n结果：ok={res.ok}")
    print("\n[回读] printer 输出前 6 行：")
    for line in program_to_text(res.statements).splitlines()[:6]:
        print("  " + line)

    return 0   # 本例含一条故意错误，ok=False 属预期


if __name__ == "__main__":
    raise SystemExit(main())
