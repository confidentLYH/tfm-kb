"""推理层（M07 / M07b）：合一、前向链接、反向链接、增量更新。"""

from .unify import unify, substitute, walk
from .engine import ForwardResult, ProofResult, forward_chain, prove, solve
from .incremental import DeltaResult, IncrementalEngine, affected_predicates

__all__ = ["unify", "substitute", "walk", "forward_chain", "prove", "solve",
           "ForwardResult", "ProofResult",
           "DeltaResult", "IncrementalEngine", "affected_predicates"]
