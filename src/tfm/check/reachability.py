"""N92：TSRL 边集上的确定性拓扑可达性（无向边 + BFS 最短路径）。

**边界（防幻觉）**：
- 只在调用方显式给出的运行区段清单内搜索，清单外一律不猜；
- 没有清单时不返回判定，由入口层 `handoff.reachability` 说明边界并给例句；
- `申报在 A—C 区段` 仍走直达边存在性口径，本模块不改变它。

从 `core.py` 拆出（N56 结构约束：单文件保持精瘦，不放胖）。
"""

from __future__ import annotations

import re
from collections import deque

#: 口语可达性问法：支持「从 A 能到 C 吗 / A 能不能到 C / A 到不到 C / A 可达 C」。
_ORAL_RE = re.compile(
    r"(?:从\s*)?([A-Z]\d?)\s*(?:能不能到|能否到|能到|到得了|到不到|能直达|可达)\s*([A-Z]\d?)"
)

#: 「申报在 A—C 区段」：直达边存在性（旧口径）。
_DECLARED_EDGE_RE = re.compile(
    r"申报(?:在)?\s*([A-Z]\d?)\s*(?:—|–|-|->|→|⇒)\s*([A-Z]\d?)\s*区段"
)

#: 运行区段清单头：`运行区段：A—B、B—C；...`。
_HEAD_RE = re.compile(r"(?:运行|已知)区段\s*[:：]?\s*([^。；;\n]*)")

#: 清单里的无向边：`A—B`（也认连字符、短横与箭头 `A→B`/`A->B`）。
_EDGE_RE = re.compile(r"([A-Z]\d?)\s*(?:—|–|-|->|→|⇒)\s*([A-Z]\d?)")


def parse_topology_question(t: str) -> tuple[str | None, tuple[str, str] | None, str]:
    """从题面提取 (清单文本, (起点, 终点), 口径)。

    口径只有 `"edge"`（申报直达边）与 `"reachability"`（口语可达性）两种。
    无清单时口语可达性返回 `(None/清单, (a,b), "reachability")`，由 core 决定是否转交。
    """
    head = _HEAD_RE.search(t)
    head_text = head.group(1) if head else None
    query = _DECLARED_EDGE_RE.search(t)
    if query is not None:
        return head_text, (query.group(1), query.group(2)), "edge"
    if head_text is not None:
        oral = _ORAL_RE.search(t)
        if oral is not None:
            return head_text, (oral.group(1), oral.group(2)), "reachability"
    return head_text, None, "edge"


def build_graph(head_text: str | None) -> tuple[set[frozenset[str]], dict[str, set[str]]]:
    """把运行区段清单解析为无向边集与邻接表；只取清单文本里的边。"""
    edges: set[frozenset[str]] = set()
    adj: dict[str, set[str]] = {}
    if head_text:
        for m in _EDGE_RE.finditer(head_text):
            u, v = m.group(1), m.group(2)
            edges.add(frozenset((u, v)))
            adj.setdefault(u, set()).add(v)
            adj.setdefault(v, set()).add(u)
    return edges, adj


def shortest_path(adj: dict[str, set[str]], a: str, b: str) -> list[str] | None:
    """无向图 BFS：返回 a→b 的最短路径（含端点）；不可达返回 None。

    只走 `adj` 里已给边；访问过不再入队，环不会死循环。
    邻接点按字典序扩展，保证同一输入得到同一条确定路径。
    """
    prev: dict[str, str | None] = {a: None}
    q: deque[str] = deque([a])
    while q:
        u = q.popleft()
        if u == b:
            break
        for v in sorted(adj.get(u, ())):
            if v not in prev:
                prev[v] = u
                q.append(v)
    if b not in prev:
        return None
    path: list[str] = []
    cur: str | None = b
    while cur is not None:
        path.append(cur)
        cur = prev[cur]
    path.reverse()
    return path


def topology_check(t: str, result_cls, slot_fn):
    """拓扑题总入口：直达边存在性 + 口语可达性；无清单/非拓扑题返回 None 或澄清。

    `result_cls` / `slot_fn` 由 `core.py` 传入，避免与本模块循环导入。
    """
    head_text, parsed, mode = parse_topology_question(t)
    if parsed is None:
        return None
    edges, adj = build_graph(head_text)
    if not edges:
        if mode == "reachability":
            return None  # 无清单不猜；入口层 handoff.reachability 会给交接单与例句
        return result_cls("topology", "NOT_APPLICABLE", ("unbound",),
                          {"reason": "未给出运行区段集合"}, "缺已知区段，无法判存在性",
                          missing=(slot_fn("topology", None,
                                           "已开通的运行区段清单（如 A—B、B—C）"),))
    a, b = parsed
    known = [list(sorted(e)) for e in edges]
    if mode == "reachability":
        proof = {"query_kind": "reachability", "from": a, "to": b, "known_edges": known}
        path = shortest_path(adj, a, b)
        if path is None:
            proof["path"] = None
            return result_cls("topology", "REFUTED", ("space",), proof,
                              f"从 {a} 到 {b} 不可达：已给区段里找不到连通路径（只在清单内搜索，不猜）")
        proof["path"] = path
        proof["hops"] = len(path) - 1
        return result_cls("topology", "ENTAILED", (), proof,
                          f"从 {a} 到 {b} 可达，路径 " + "—".join(path)
                          + f"（{len(path) - 1} 段；只在已给区段清单内搜索）")
    proof = {"edge": [a, b], "known_edges": known}
    if frozenset((a, b)) in edges:
        return result_cls("topology", "ENTAILED", (), proof,
                          f"{a}—{b} 在已知区段集合内")
    return result_cls("topology", "REFUTED", ("space",), proof,
                      f"{a}—{b} 不在已知区段集合内（拓扑幻觉）")