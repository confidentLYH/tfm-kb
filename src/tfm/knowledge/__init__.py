"""TSRL 知识层：事实与规则（M05 / M06）。

设计要点（对应 T/ITS 0293.4 §7–§8）：
- 事实必须**地面**（无变量）：只有地面事实才能参与"是否成立"的判断，
  带变量的是模式（查询），由推理器负责合一；
- 每条事实携带来源（source）、种类（kind）、时间（t_obs/t_recv）与派生依据
  （rule_id/premises），这是 §7.3 b) "全链路溯源"与 §8.4 c) "证据链"的前提；
- 事实库只做存储与索引，不做推理；推理在 `tfm.reasoning`。
"""

from .facts import DECLARATION_KINDS, Fact, FactStore
from .project import Projection, project_occupancy
from .rules import RuleSpec, RuleStore, RULE_CATEGORIES

__all__ = ["Fact", "FactStore", "DECLARATION_KINDS", "RuleSpec", "RuleStore", "RULE_CATEGORIES",
           "Projection", "project_occupancy"]
