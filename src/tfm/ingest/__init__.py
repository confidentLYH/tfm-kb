"""外部数据入库中介（N11）。

外部标准/规程先变成 `Claim`，与本地词表对照后才允许入库。
"""

from .standard import (
    Audit,
    Term,
    audit,
    citation_ok,
    conflict_candidates,
    load_terms,
    normalize,
    to_claim,
)

__all__ = ["Audit", "Term", "audit", "citation_ok", "conflict_candidates",
           "load_terms", "normalize", "to_claim"]
