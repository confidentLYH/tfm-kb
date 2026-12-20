"""`python -m tfm.serve`：JSONL 批处理入口（N41 / D-53）。

    python -m tfm.serve --in requests.jsonl --out responses.jsonl
    type requests.jsonl | python -m tfm.serve

一行请求 → 一行响应，顺序严格对应。空行跳过（不产出响应，否则行号会错位，
而 `id` 对齐才是调用方真正依赖的东西）。

退出码：全部 ok → 0；存在 ok=false → 1；参数/IO 错误 → 2。
统计信息打到 stderr，别污染 stdout 的 JSONL。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ..llm.contract import dumps
from .handler import handle_line
from .session import SessionStore


def _iter_lines(path: str | None):
    if path is None:
        for line in sys.stdin:
            yield line.rstrip("\n")
        return
    with open(path, "r", encoding="utf-8-sig") as fh:
        for line in fh:
            yield line.rstrip("\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="python -m tfm.serve",
        description="把 tfm_check 当作 JSONL 批处理工具：一行请求、一行响应。")
    ap.add_argument("--in", dest="src", default=None,
                    help="请求文件（JSONL）；省略则读 stdin")
    ap.add_argument("--out", dest="dst", default=None,
                    help="响应文件（JSONL）；省略则写 stdout")
    ap.add_argument("--quiet", action="store_true", help="不打印统计到 stderr")
    args = ap.parse_args(argv)

    if args.src is not None and not Path(args.src).is_file():
        print(f"请求文件不存在：{args.src}", file=sys.stderr)
        return 2

    n_ok = n_err = 0
    sessions = SessionStore()      # N85：带 "session" 的行共享上下文；不带的行照旧无状态
    sink = None
    try:
        if args.dst is not None:
            sink = open(args.dst, "w", encoding="utf-8", newline="\n")
        out = sink or sys.stdout
        # 读的是生成器，写的是同一循环：大文件也不会整批读进内存
        for line in _iter_lines(args.src):
            if not line.strip():
                continue
            resp = handle_line(line, sessions=sessions)
            n_ok += bool(resp.get("ok"))
            n_err += not resp.get("ok")
            out.write(dumps(resp) + "\n")
            if sink is None:
                out.flush()  # 走管道时逐行可见，不等整批结束
    except OSError as exc:
        print(f"IO 错误：{exc}", file=sys.stderr)
        return 2
    finally:
        if sink is not None:
            sink.close()

    if not args.quiet:
        print(f"完成：ok={n_ok} error={n_err}", file=sys.stderr)
    return 0 if n_err == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
