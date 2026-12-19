"""测试公共夹具。"""

from __future__ import annotations

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from tfm.tsrl import Ontology, parse  # noqa: E402

#: 一个含继承、属性、规则的最小轨道交通片段（测试复用）
RAIL_SOURCE = """
module RailWaySys {
    category RailVehicles {
        class Vehicle {
            HasSpeed(Vehicle, Float);
        }
        class Train(Vehicle) {
            HasTrainSpeed(Train, Float);
            HasPosition(Train, Float);
            TrainOverSpeed(v) :- HasTrainSpeed(v, s), s > 120;
        }
    }
    category RailInfra {
        class Station {
            HasPlatformCount(Station, Int);
        }
    }
}
fact HasTrainSpeed(Train_T001, 118.5);
"""


@pytest.fixture()
def rail_source() -> str:
    return RAIL_SOURCE


@pytest.fixture()
def rail_statements():
    return parse(RAIL_SOURCE)


@pytest.fixture()
def empty_onto() -> Ontology:
    return Ontology()
