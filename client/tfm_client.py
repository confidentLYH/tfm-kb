"""终端薄客户端：从云端读表，本地判定，不需要预训练、不需要权重（N72 / D-87）。

它做的事只有三件：
    1. 用标准库 urllib 把 web/data/*.json 拉下来（GitHub Pages / raw 均可）；
    2. 用 manifest.json 里的 sha256 校验「拉到的就是导出时那份」；
    3. 有需要时把事实喂给本地 `tfm` 检查器，得到可复核的判定。

为什么这么薄：这套系统的知识是四张纯文本表（条款 / 对齐 / 题库 / 样本），
不是权重。所以「联网取知识」这件事本质是下载 + 校验，不是推理；推理是规则，
在任何一台装了 `tfm` 的机器上都能跑，几十毫秒。

用法（命令行）：
    set TFM_KB_BASE=https://raw.githubusercontent.com/<you>/tfm-kb/main/web
    python client/tfm_client.py manifest
    python client/tfm_client.py clauses --q 占用
    python client/tfm_client.py cases --family capacity
    python client/tfm_client.py ask "BC 区段容量 2，是否超容量？" --facts "Occupancy(T1, Section_BC, 0, 8)"

用法（当库）：
    from tfm_client import Client
    c = Client("https://…/web")
    c.manifest(); c.clauses(q="占用"); c.ask("…", facts=["…"])
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_BASE = os.environ.get("TFM_KB_BASE", "").strip()


class KBError(RuntimeError):
    """取表失败或指纹对不上。"""


class Client:
    def __init__(self, base: str | None = None, *, timeout: float = 15.0,
                 cache_dir: str | os.PathLike | None = None):
        base = (base or DEFAULT_BASE or "").strip()
        if not base:
            raise KBError(
                "没给数据地址。用 --base 指定，或设环境变量 TFM_KB_BASE，"
                "例如 https://raw.githubusercontent.com/<you>/tfm-kb/main/web")
        self.base = base.rstrip("/")
        self.timeout = timeout
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self._mem: dict[str, object] = {}

    # ---------------------------------------------------------------- HTTP
    def _fetch(self, name: str) -> bytes:
        url = f"{self.base}/{name}"
        if self.cache_dir is not None:
            p = self.cache_dir / name.replace("/", "_")
            if p.exists():
                return p.read_bytes()
        req = urllib.request.Request(url, headers={"User-Agent": "tfm-client/1"})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            data = r.read()
        if self.cache_dir is not None:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            (self.cache_dir / name.replace("/", "_")).write_bytes(data)
        return data

    def _json(self, name: str):
        if name not in self._mem:
            self._mem[name] = json.loads(self._fetch(name).decode("utf-8"))
        return self._mem[name]

    # ---------------------------------------------------------------- 表
    def manifest(self) -> dict:
        return self._json("data/manifest.json")

    def verify(self) -> list[dict]:
        """逐份校验 sha256。返回每份的结果，不对就抛 KBError。"""
        mf = self.manifest()
        report, bad = [], []
        for key, info in (mf.get("files") or {}).items():
            blob = self._fetch(info["path"])
            got = hashlib.sha256(blob).hexdigest()
            ok = got == info["sha256"]
            report.append({"file": info["path"], "ok": ok, "rows": info.get("rows"),
                           "sha256": got})
            if not ok:
                bad.append(info["path"])
        if bad:
            raise KBError(f"指纹不符，云端数据被改过或版本不匹配：{bad}")
        return report

    def clauses(self, *, q: str | None = None, pred: str | None = None) -> list[dict]:
        rows = self._json("data/standards.json")
        if pred:
            rows = [r for r in rows if r.get("pred") == pred]
        if q:
            rows = [r for r in rows
                    if q in " ".join(str(r.get(k, "")) for k in ("pred", "desc", "text", "clause"))]
        return rows

    def predicates(self) -> list[dict]:
        return self._json("data/knowledge.json")["predicates"]

    def alignment(self, *, verdict: str | None = None) -> list[dict]:
        rows = self._json("data/knowledge.json")["alignment"]["entries"]
        return [r for r in rows if not verdict or r.get("verdict") == verdict]

    def cases(self, *, family: str | None = None, verdict: str | None = None,
              q: str | None = None) -> list[dict]:
        rows = self._json("data/bench.json")["cases"]
        if family:
            rows = [r for r in rows if r.get("family") == family]
        if verdict:
            rows = [r for r in rows if r.get("verdict") == verdict]
        if q:
            rows = [r for r in rows if q in " ".join(str(r.get(k, "")) for k in ("id", "question"))]
        return rows

    def samples(self, *, q: str | None = None) -> list[dict]:
        rows = self._json("data/samples.json")["items"]
        return [r for r in rows if not q or q in str(r.get("input", ""))]

    # ---------------------------------------------------------------- N120：接口与语料知识库
    def contract(self) -> dict:
        """GitHub Pages 上的接口契约（api.json）。"""
        return self._json("api.json")

    def kb_terms(self) -> list[dict]:
        """N118 语料知识库词条索引（421 条，含原文定义与出处）。"""
        return self._json("data/kb_terms.json")["items"]

    # ---------------------------------------------------------------- 判定
    def ask(self, question: str, facts: list[str] | None = None, **kw) -> dict:
        """本地判定。需要本机装好 tfm（纯规则，无权重）。"""
        try:
            from tfm.knowledge.facts import Fact, FactStore
            from tfm.llm.contract import ask_json
            from tfm.tsrl import parse
        except Exception as exc:  # 没有 tfm 时给可执行的补救办法，不抛栈
            raise KBError(
                "本地没有 tfm 包，无法判定（本客户端的定位是「取知识」，不是「跑模型」）。\n"
                f"  原始错误：{exc}\n"
                "  两种办法：\n"
                "    1) 在项目根先设 $env:PYTHONPATH=\"src;.\" 再跑（推荐，纯规则秒级）；\n"
                "    2) 自己起一个函数服务，把问题 POST 上去——静态托管不具备推理能力。") from None

        store = None
        if facts:
            store = FactStore()
            for i, text in enumerate(facts, 1):
                raw = str(text).strip().rstrip(";")
                try:
                    nodes = parse(f"fact {raw};")
                except Exception as exc:
                    raise KBError(f"第 {i} 条事实语法错：{text}（{exc}）") from None
                for node in nodes:
                    store.add(Fact.from_ast(node.atom))
        return ask_json(question, store=store, **kw)


class ServerClient:
    """N120：走本机接口——先账密登录换 Bearer 令牌，再提问（令牌只在本进程内存）。"""

    def __init__(self, base: str = "http://127.0.0.1:8765", *, timeout: float = 60.0):
        self.base = base.rstrip("/")
        self.timeout = timeout
        self.token = ""
        self.username = ""

    def _call(self, method: str, path: str, obj=None, *, auth: bool = True):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8") if obj is not None else None
        headers = {"Content-Type": "application/json", "User-Agent": "tfm-client/1"}
        if auth and self.token:
            headers["Authorization"] = "Bearer " + self.token
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            try:
                body = json.loads(e.read().decode("utf-8"))
            except Exception:
                body = {}
            return e.code, body

    def login(self, username: str, password: str) -> dict:
        st, j = self._call("POST", "/api/auth/login",
                           {"username": username, "password": password}, auth=False)
        if st != 200 or not j.get("ok"):
            err = j.get("error") or {}
            raise KBError(f"登录失败〔{err.get('code', st)}〕{err.get('message', '')}")
        self.token = j["token"]
        self.username = j.get("username", username)
        return {"username": self.username, "expires_in": j.get("expires_in")}

    def ask(self, question: str, *, facts: list[str] | None = None, session: str | None = None,
            model: str = "auto", explain: bool = True) -> dict:
        body: dict = {"question": question, "model": model, "explain": explain}
        if facts:
            body["facts"] = facts
        if session:
            body["session"] = session
        st, j = self._call("POST", "/api/ask", body)
        if st == 401:
            raise KBError("未登录或令牌已过期，请重新登录")
        if st != 200 or not j.get("ok"):
            err = j.get("error") or {}
            raise KBError(f"接口拒绝〔{err.get('code', st)}〕{err.get('message', '')}")
        return j


# ------------------------------------------------------------------ CLI
def _print(rows, cols):
    for r in rows:
        print("  ".join(str(r.get(c, ""))[:60] for c in cols))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="TFM 云端知识库客户端（薄）")
    ap.add_argument("cmd", choices=["manifest", "verify", "clauses", "preds", "align",
                                   "cases", "samples", "ask", "contract", "kb"])
    ap.add_argument("arg", nargs="?", default="", help="ask 的问题 / 其它命令的 --q 简写")
    ap.add_argument("--base", default=None, help="数据根地址，如 https://…/web")
    ap.add_argument("--q", default=None)
    ap.add_argument("--family", default=None)
    ap.add_argument("--verdict", default=None)
    ap.add_argument("--pred", default=None)
    ap.add_argument("--facts", nargs="*", default=None)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--server", default=None,
                    help="N120：改走本机接口（如 http://127.0.0.1:8765），需配合 --user 输入账密登录")
    ap.add_argument("--user", default="", help="本机账号用户名（配合 --server；密码交互输入，也可用 --password）")
    ap.add_argument("--password", default="", help="不推荐写在命令行；缺省时交互输入")
    args = ap.parse_args(argv)

    try:
        if args.server:
            if args.cmd != "ask":
                raise KBError("--server 目前只用于 ask（先登录本机接口再提问）")
            if not args.arg:
                ap.error("ask 需要一个问题")
            pw = args.password
            if not pw:
                import getpass
                pw = getpass.getpass(f"{args.user or '账号'} 的本机密码：")
            sc = ServerClient(args.server)
            sc.login(args.user, pw)
            env = sc.ask(args.arg, facts=args.facts)
            out = env.get("response") or {}
            if args.json:
                print(json.dumps(env, ensure_ascii=False, indent=1))
            else:
                print(f"问：{args.arg}（已登录本机接口：{sc.username}）")
                print(f"答：{out.get('answer')}")
                print(f"〔动作〕{out.get('action')}　〔结论〕{out.get('verdict')}　〔码〕{','.join(out.get('codes') or []) or '无'}")
                for cv in (out.get("caveats") or []):
                    print(f"〔注意〕{cv}")
            return 0
        c = Client(args.base)
        use_json = args.json
        if args.cmd == "manifest":
            mf = c.manifest()
            if use_json:
                print(json.dumps(mf, ensure_ascii=False, indent=1))
            else:
                print(f"schema {mf.get('schema')}  导出 {mf.get('generated_at')}  入口 {mf.get('entry')}")
                for k, v in (mf.get("files") or {}).items():
                    print(f"  {v['path']:<20} {v['rows']:>5} 行  {v['bytes']/1024:>7.1f} KB  {v['sha256'][:12]}")
        elif args.cmd == "verify":
            for r in c.verify():
                print(f"  [{'OK' if r['ok'] else '!!'}] {r['file']:<20} {r['sha256'][:16]}")
        elif args.cmd == "clauses":
            rows = c.clauses(q=args.q or args.arg or None, pred=args.pred)
            if use_json:
                print(json.dumps(rows, ensure_ascii=False, indent=1))
            else:
                _print(rows, ["clause", "pred", "desc"])
                print(f"\n{len(rows)} 条")
        elif args.cmd == "preds":
            rows = c.predicates()
            if use_json:
                print(json.dumps(rows, ensure_ascii=False, indent=1))
            else:
                _print(rows, ["pred", "arity", "desc"])
                print(f"\n{len(rows)} 个")
        elif args.cmd == "align":
            rows = c.alignment(verdict=args.verdict)
            if use_json:
                print(json.dumps(rows, ensure_ascii=False, indent=1))
            else:
                _print(rows, ["local", "standard", "verdict", "clause"])
                print(f"\n{len(rows)} 条")
        elif args.cmd == "cases":
            rows = c.cases(family=args.family, verdict=args.verdict, q=args.q or args.arg or None)
            if use_json:
                print(json.dumps(rows, ensure_ascii=False, indent=1))
            else:
                _print(rows, ["id", "family", "verdict", "question"])
                print(f"\n{len(rows)} 题")
        elif args.cmd == "samples":
            rows = c.samples(q=args.q or args.arg or None)
            if use_json:
                print(json.dumps(rows, ensure_ascii=False, indent=1))
            else:
                _print(rows, ["sample_id", "gold_status", "input"])
                print(f"\n{len(rows)} 条")
        elif args.cmd == "contract":
            ct = c.contract()
            if use_json:
                print(json.dumps(ct, ensure_ascii=False, indent=1))
            else:
                print(f"{ct.get('schema')} · {ct.get('version')} · {ct.get('service')}")
                for e in ct.get("endpoints") or []:
                    print(f"  {str(e.get('method')):<4} {str(e.get('path')):<32} 登录={'需要' if e.get('auth') else '不需要'}  {e.get('desc', '')}")
        elif args.cmd == "kb":
            rows = c.kb_terms()
            q = args.q or args.arg or None
            if q:
                rows = [r for r in rows if q in str(r.get("term", "")) or
                        any(q in str(a) for a in (r.get("aliases") or []))]
            if use_json:
                print(json.dumps(rows, ensure_ascii=False, indent=1))
            else:
                for r in rows[:40]:
                    print(f"{r.get('term')}\t{(r.get('def') or '')[:70]}")
                print(f"\n{len(rows)} 条")
        elif args.cmd == "ask":
            if not args.arg:
                ap.error("ask 需要一个问题")
            out = c.ask(args.arg, facts=args.facts)
            if use_json:
                print(json.dumps(out, ensure_ascii=False, indent=1))
            else:
                print(f"问：{args.arg}")
                print(f"答：{out.get('answer')}")
                print(f"〔动作〕{out.get('action')}　〔结论〕{out.get('verdict')}　〔码〕{','.join(out.get('codes') or []) or '无'}")
                for cv in (out.get("caveats") or []):
                    print(f"〔注意〕{cv}")
    except KBError as e:
        print(f"[!] {e}", file=sys.stderr)
        return 2
    except OSError as e:
        print(f"[!] 网络错误：{e}\n    （GitHub 直连不稳时：先手动下载 web/data 到本地，再用 --base file:///…）",
              file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
