"""N120：本机账号认证——本地账密登录换取短期令牌（纯标准库、只存哈希）。

为什么要有它：
    平台默认只绑 127.0.0.1，但本机浏览器里的任何页面都能向 127.0.0.1 发请求；
    N120 起本机接口默认要求先「输入账号密码登录」，拿到 Bearer 令牌后 /api/ask、
    /api/materials、/api/cloud/* 才可用。账号只存在本机 data/auth/users.json（不入库），
    密码只存 PBKDF2-HMAC-SHA256 哈希；令牌只在进程内存里，重启即失效。

边界：
    - 这是「本机单用户/多账号」级别的门禁，不是面向公网的账号系统；没有邮箱、找回密码。
    - 首次使用调用 register（或 `python -m tfm.serve.auth adduser <用户名>`）建立账号。
    - 连续输错默认 5 次锁 60 秒（按 用户名+来源 计）；错误信息不区分「用户不存在/密码错」。
    - 明文密码不落盘、不写日志、不出现在任何响应里。
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_USERS_PATH = ROOT / "data" / "auth" / "users.json"

ITERATIONS = 260_000
TOKEN_TTL_SECONDS = 8 * 3600
MAX_FAILS = 5
LOCK_SECONDS = 60
USERNAME_RE = re.compile(r"^[A-Za-z0-9_\-\u4e00-\u9fff]{2,24}$")
PASSWORD_MIN = 8
PASSWORD_MAX = 128


class AuthError(Exception):
    """带错误码的认证失败；响应里只暴露 code / message，不暴露细节。"""

    def __init__(self, code: str, message: str, *, retry_after: int | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.retry_after = retry_after

    def to_dict(self) -> dict:
        d = {"code": self.code, "message": self.message}
        if self.retry_after is not None:
            d["retry_after"] = self.retry_after
        return d


def _b64e(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii")


def _b64d(s: str) -> bytes:
    return base64.b64decode(s.encode("ascii"))


def hash_password(password: str, *, salt: bytes | None = None,
                  iterations: int = ITERATIONS) -> str:
    """返回 `pbkdf2_sha256$<iterations>$<salt_b64>$<hash_b64>`。"""
    if not isinstance(password, str) or not password:
        raise ValueError("password must be a non-empty str")
    salt = salt if salt is not None else secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${_b64e(salt)}${_b64e(dk)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, it, salt_b64, hash_b64 = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), _b64d(salt_b64), int(it))
        return hmac.compare_digest(dk, _b64d(hash_b64))
    except Exception:
        return False


def validate_username(username: str) -> str:
    u = (username or "").strip()
    if not USERNAME_RE.match(u):
        raise AuthError("bad_username", "用户名需为 2–24 位字母、数字、下划线、连字符或中文")
    return u


def validate_password(password: str) -> str:
    if not isinstance(password, str) or len(password) < PASSWORD_MIN:
        raise AuthError("weak_password", f"密码至少 {PASSWORD_MIN} 位")
    if len(password) > PASSWORD_MAX:
        raise AuthError("weak_password", f"密码最长 {PASSWORD_MAX} 位")
    return password


class AuthStore:
    """账号文件 + 内存令牌表。所有公开方法线程安全。"""

    def __init__(self, path: str | os.PathLike | None = None, *,
                 ttl_seconds: int = TOKEN_TTL_SECONDS, max_fails: int = MAX_FAILS,
                 lock_seconds: int = LOCK_SECONDS, iterations: int = ITERATIONS,
                 now=None):
        self.path = Path(path) if path else DEFAULT_USERS_PATH
        self.ttl_seconds = int(ttl_seconds)
        self.max_fails = int(max_fails)
        self.lock_seconds = int(lock_seconds)
        self.iterations = int(iterations)
        self._now = now or time.time
        self._lock = threading.RLock()
        self._tokens: dict[str, dict] = {}
        self._fails: dict[tuple[str, str], dict] = {}
        self._users: dict[str, dict] = {}
        self._load()

    # ------------------------------------------------------------ 文件
    def _load(self) -> None:
        if not self.path.is_file():
            self._users = {}
            return
        try:
            obj = json.loads(self.path.read_text(encoding="utf-8"))
            users = obj.get("users") if isinstance(obj, dict) else None
            self._users = dict(users) if isinstance(users, dict) else {}
        except Exception:
            self._users = {}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps({"version": 1, "users": self._users}, ensure_ascii=False, indent=1)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_bytes(text.encode("utf-8"))
        os.replace(tmp, self.path)

    def _find(self, username: str) -> str | None:
        if username in self._users:
            return username
        low = username.lower()
        for k in self._users:
            if k.lower() == low:
                return k
        return None

    # ------------------------------------------------------------ 账号
    def has_users(self) -> bool:
        with self._lock:
            return bool(self._users)

    def register(self, username: str, password: str, *, client: str = "") -> dict:
        u = validate_username(username)
        validate_password(password)
        with self._lock:
            if self._find(u) is not None:
                raise AuthError("username_taken", "这个用户名已经存在")
            stored = hash_password(password, iterations=self.iterations)
            self._users[u] = {
                "username": u,
                "password": stored,
                "created_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
            }
            self._save()
            return self._issue(u)

    def change_password(self, username: str, old_password: str, new_password: str) -> None:
        validate_password(new_password)
        with self._lock:
            key = self._find(validate_username(username))
            if key is None or not verify_password(old_password, self._users[key]["password"]):
                raise AuthError("invalid_credentials", "用户名或密码不正确")
            self._users[key]["password"] = hash_password(new_password, iterations=self.iterations)
            self._save()
            self._tokens = {t: v for t, v in self._tokens.items() if v["username"] != key}

    def login(self, username: str, password: str, *, client: str = "") -> dict:
        name = (username or "").strip()
        key = (name.lower(), client or "")
        now = self._now()
        with self._lock:
            rec = self._fails.get(key)
            if rec and rec.get("until", 0) > now:
                retry = int(rec["until"] - now) + 1
                raise AuthError("locked", f"失败次数过多，请 {retry} 秒后再试", retry_after=retry)
            real = self._find(name)
            ok = real is not None and verify_password(password or "", self._users[real]["password"])
            if not ok:
                rec = rec or {"fails": 0, "until": 0}
                rec["fails"] = int(rec.get("fails", 0)) + 1
                if rec["fails"] >= self.max_fails:
                    rec["until"] = now + self.lock_seconds
                    rec["fails"] = 0
                self._fails[key] = rec
                raise AuthError("invalid_credentials", "用户名或密码不正确")
            self._fails.pop(key, None)
            return self._issue(real)

    def _issue(self, username: str) -> dict:
        token = secrets.token_urlsafe(32)
        exp = self._now() + self.ttl_seconds
        self._tokens[token] = {"username": username, "expires_at": exp}
        return {"token": token, "username": username, "expires_in": self.ttl_seconds,
                "expires_at": exp}

    # ------------------------------------------------------------ 令牌
    def verify(self, token: str | None) -> str | None:
        if not token:
            return None
        with self._lock:
            rec = self._tokens.get(token)
            if not rec:
                return None
            if rec["expires_at"] <= self._now():
                self._tokens.pop(token, None)
                return None
            return rec["username"]

    def logout(self, token: str | None) -> bool:
        with self._lock:
            return self._tokens.pop(token or "", None) is not None

    def stats(self) -> dict:
        now = self._now()
        with self._lock:
            self._tokens = {t: v for t, v in self._tokens.items() if v["expires_at"] > now}
            return {"users": len(self._users), "active_tokens": len(self._tokens),
                    "token_ttl_seconds": self.ttl_seconds}


def add_user_cli(argv: list[str] | None = None) -> int:
    """`python -m tfm.serve.auth adduser <用户名>`：交互式输入密码（不回显）。"""
    import argparse
    import getpass
    ap = argparse.ArgumentParser(prog="python -m tfm.serve.auth", description="TFM 本机账号管理")
    ap.add_argument("cmd", choices=["adduser", "list", "passwd"])
    ap.add_argument("username", nargs="?", default="")
    ap.add_argument("--users", default=str(DEFAULT_USERS_PATH))
    args = ap.parse_args(argv)
    store = AuthStore(args.users)
    try:
        if args.cmd == "list":
            with store._lock:  # noqa: SLF001
                for k, v in store._users.items():
                    print(f"{k}\t创建于 {v.get('created_at', '?')}")
            return 0
        u = validate_username(args.username)
        pw = getpass.getpass("密码（至少 8 位）：")
        pw2 = getpass.getpass("再输一次：")
        if pw != pw2:
            print("[!] 两次输入不一致", file=sys.stderr)
            return 2
        if args.cmd == "adduser":
            store.register(u, pw)
            print(f"[OK] 已创建本机账号 {u} → {store.path}")
        else:
            key = store._find(u)  # noqa: SLF001
            if key is None:
                print(f"[!] 没有这个账号：{u}", file=sys.stderr)
                return 2
            old = getpass.getpass("原密码：")
            store.change_password(key, old, pw)
            print(f"[OK] 已修改 {key} 的密码（旧令牌全部失效）")
    except AuthError as exc:
        print(f"[!] {exc.code}: {exc.message}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(add_user_cli())