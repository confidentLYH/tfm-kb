"""审计日志（M09）：哈希链 JSONL。

设计目标（对应 T/ITS 0293.4 §7.3 b) 4) 全链路溯源、§8.4 c) 证据链）：
- 每条记录含 `prev_hash`，篡改任意一行都会导致后续哈希不匹配；
- 默认只写内存，需要落盘时传 `path`；
- 记录内容不做裁剪：宁可多留，不可缺证。
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

GENESIS = "0" * 64


class AuditLog:
    """不可否认的操作日志。"""

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path else None
        self.records: list[dict] = []
        self._prev = GENESIS

    def append(self, action: str, **payload) -> dict:
        rec = {
            "seq": len(self.records) + 1,
            "ts": time.time(),
            "action": action,
            "payload": payload,
            "prev_hash": self._prev,
        }
        rec["hash"] = self._hash(rec)
        self._prev = rec["hash"]
        self.records.append(rec)
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec

    def verify(self) -> tuple[bool, str]:
        """校验链完整性。返回 (是否完好, 说明)。"""
        prev = GENESIS
        for rec in self.records:
            if rec["prev_hash"] != prev:
                return False, f"第 {rec['seq']} 条记录的 prev_hash 不匹配"
            if rec["hash"] != self._hash(rec):
                return False, f"第 {rec['seq']} 条记录内容被篡改"
            prev = rec["hash"]
        return True, f"{len(self.records)} 条记录完整"

    @staticmethod
    def _hash(rec: dict) -> str:
        body = {k: v for k, v in rec.items() if k != "hash"}
        raw = json.dumps(body, ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def __len__(self) -> int:
        return len(self.records)
