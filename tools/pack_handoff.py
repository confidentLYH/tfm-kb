"""把当前项目打包成桌面「源码交接」ZIP（供换 AI / 换机继续推进）。

用法（在项目根）：
    python tools/pack_handoff.py --version N123 --date 20261221
    python tools/pack_handoff.py --version N123 --date 20261221 --out "D:\\某目录"
    python tools/pack_handoff.py --version N123 --date 20261221 --include-auth   # 交接时连 data/auth/ 一起带

包含：src/tests/docs/tools/web/data(除 auth)/outputs/bench/client/configs/examples/notebooks/third_party
      与根脚本、README、HANDOFF、操作手册、AI 推进手册；加 --include-auth 时额外带 data/auth/ 本机运行态；
      若存在 outputs/HANDOFF_SECRET.md（gitignored），自动放到包根 00_先读我_交接凭据.md。
排除：.git、__pycache__、.pytest_cache、data/auth（本机账号/哈希，绝不外带）、*.pyc、*.pyo、系统杂项；
      outputs 下 *.log 在包内改名为 *.log.txt（便于归档检索，且不与“运行日志勿入库”的约定冲突）；
      包根额外放两份便于先读的副本：AI推进手册.md、指导操作手册.md。
"""
from __future__ import annotations

import argparse
import os
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SKIP_DIRS = {".git", ".pytest_cache", "__pycache__", ".idea", ".vscode", ".venv", "venv",
             "node_modules", ".mypy_cache", ".ruff_cache"}
SKIP_NAMES = {"Thumbs.db", ".DS_Store", "desktop.ini"}
SKIP_SUFFIX = {".pyc", ".pyo"}
ROOT_COPY = {
    "docs/AI_CONTINUATION_MANUAL.md": "AI推进手册.md",
    "docs/OPERATION_MANUAL.md": "指导操作手册.md",
    # 本机凭据说明（gitignored，仅存在于本机 outputs/；打交接包时自动放到包根方便接手 AI 直接读）
    "outputs/HANDOFF_SECRET.md": "00_先读我_交接凭据.md",
}


def _desktop() -> Path:
    # 优先读注册表里用户真实的桌面位置（本机桌面被 360 迁移到 D:\360MoveData\Users\<name>\Desktop，
    # 而 C:\Users\<name>\Desktop 仍存在但已不是当前桌面）
    cands = []
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            val, _ = winreg.QueryValueEx(k, "Desktop")
            cands.append(Path(os.path.expandvars(str(val))))
    except Exception:
        pass
    try:
        cands.append(Path(os.path.join(os.environ.get("USERPROFILE", ""), "Desktop")))
    except Exception:
        pass
    cands.append(Path(r"D:\360MoveData\Users\李宇航\Desktop"))
    cands.append(Path.home() / "Desktop")
    for c in cands:
        if c.is_dir():
            return c
    return Path.cwd()


def build(version: str, date: str, out_dir: Path | None, include_auth: bool = False) -> Path:
    out_dir = out_dir or _desktop()
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"基于TSRL的交通领域大模型_源码交接_{version}_{date}"
    zpath = out_dir / (stem + ".zip")
    if zpath.exists():
        zpath.unlink()
    count = 0
    raw = 0
    with zipfile.ZipFile(zpath, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for dirpath, dirnames, filenames in os.walk(ROOT):
            d = Path(dirpath)
            rel_dir = d.relative_to(ROOT)
            # 剪枝（data/auth 默认排除；仅显式 --include-auth 时随包附带本机运行态）
            dirnames[:] = [n for n in dirnames if n not in SKIP_DIRS
                          and not (n == "auth" and rel_dir.parts[:1] == ("data",) and not include_auth)]
            if rel_dir.parts[:2] == ("data", "auth") and not include_auth:
                continue
            for name in filenames:
                if name in SKIP_NAMES or Path(name).suffix in SKIP_SUFFIX:
                    continue
                p = d / name
                rel = (rel_dir / name).as_posix()
                if rel.startswith("data/auth/") and not include_auth:
                    continue
                if rel.startswith(".git/") or rel == "outputs/HANDOFF_SECRET.md":
                    continue
                arc = f"{stem}/{rel}"
                if name.endswith(".log"):
                    arc += ".txt"
                try:
                    zf.write(p, arc)
                    count += 1
                    raw += p.stat().st_size
                except OSError as exc:  # 被服务占用的日志等：跳过并报告，不中断打包
                    print(f"[skip] {rel}: {exc}")
        for src_rel, dst_name in ROOT_COPY.items():
            src = ROOT / src_rel
            if src.is_file():
                zf.write(src, f"{stem}/{dst_name}")
    with zipfile.ZipFile(zpath) as zf:
        bad = zf.testzip()
        n = len(zf.namelist())
    if bad:
        raise SystemExit(f"ZIP 校验失败：{bad}")
    print(f"ZIP: {zpath}")
    print(f"entries={n} files_walked={count} raw={raw/1048576:.1f}MB zip={zpath.stat().st_size/1048576:.1f}MB "
          f"include_auth={include_auth} testzip=OK")
    return zpath


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default="N123")
    ap.add_argument("--date", default="20261221")
    ap.add_argument("--out", default="")
    ap.add_argument("--include-auth", action="store_true",
                    help="把 data/auth/ 本机运行态一并打包（含预置管理员账号哈希；按用户要求交接时用）")
    ns = ap.parse_args(argv)
    build(ns.version, ns.date, Path(ns.out) if ns.out else None, include_auth=ns.include_auth)
    return 0


if __name__ == "__main__":
    sys.exit(main())