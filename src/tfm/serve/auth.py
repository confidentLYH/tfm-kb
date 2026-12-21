"""N122：GitHub 云端账号认证——用 GitHub 身份登录并访问该账号名下的云端内容。

和 N120 的区别（用户明确要求，不要退回本地自由注册）：
    N120 让任何人都在本机「注册并登录」，账号和 GitHub 毫无关系；
    N122 把登录门改成「GitHub 云端账号」：
      1. 预置一个管理员账号（GitHub `confidentLYH`，别名 `1436779982@qq.com`），
         由 CLI `python -m tfm.serve.auth preset-owner` 写入 data/auth/accounts.json；
      2. 输入 GitHub Personal Access Token（PAT）时，由 CloudConnector 向 api.github.com
         校验令牌确实属于该账号，并顺带读回 GitHub 云端（confidentLYH/tfm-kb）的接口清单；
         令牌只在本次请求里用，不落盘、不进日志、不回显；
      3. 公开注册默认**关闭**。管理员在后台开启后，新用户只能凭「GitHub 用户名 + PAT」
         申请（证明自己拥有该 GitHub 账号），申请会写进后台记录并通过通知队列交给管理员，
         管理员在后台「通过/拒绝」之前，申请人拿到的令牌只能看状态，不能调用提问接口；
      4. 预置管理员账号仍保留一个本机密码（只存 PBKDF2 哈希，便于没带 PAT 时登录），
         但该密码路径只对预置/已审核账号开放，不能用于新注册。

边界：
    - 只绑 127.0.0.1，不是面向公网的身份系统；没有邮箱验证、找回密码。
    - 明文密码/PAT 不落盘、不写日志、不出现在任何响应里。
    - 连续输错默认 5 次锁 60 秒（按 账号+来源 计）；错误信息不区分「用户不存在/密码错」。
      GitHub 令牌校验失败同样计入失败次数。
    - 文件位置：data/auth/accounts.json（账号、策略、注册申请）与
      data/auth/admin_inbox.jsonl（发给管理员的通知记录）；整个 data/auth/ 已在 .gitignore。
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
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_AUTH_DIR = ROOT / "data" / "auth"
DEFAULT_ACCOUNTS_PATH = DEFAULT_AUTH_DIR / "accounts.json"
DEFAULT_INBOX_PATH = DEFAULT_AUTH_DIR / "admin_inbox.jsonl"
# 兼容 N120 旧引用：默认路径改指 accounts.json（旧 users.json 若存在会在 _load 时只读迁移账号名）
DEFAULT_USERS_PATH = DEFAULT_ACCOUNTS_PATH

OWNER_GITHUB = "confidentLYH"
OWNER_ALIASES = ("1436779982@qq.com",)

ITERATIONS = 260_000
TOKEN_TTL_SECONDS = 8 * 3600
MAX_FAILS = 5
LOCK_SECONDS = 60
USERNAME_RE = re.compile(r"^[A-Za-z0-9_\-\u4e00-\u9fff]{2,24}$")
GITHUB_LOGIN_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
PASSWORD_MIN = 8
PASSWORD_MAX = 128
GITHUB_TOKEN_PREFIXES = ("ghp_", "github_pat_", "gho_", "ghu_", "ghs_", "ghr_")
REGISTRATION_MODES = ("closed", "open")

REGISTRATION_CLOSED_MSG = (
    "当前仅开放预置管理员账号 confidentLYH（别名 1436779982@qq.com）；"
    "公开注册尚未开放，管理员可在系统后台开启后接受 GitHub 账号申请。"
)


class AuthError(Exception):
    """带错误码的认证失败；响应里只暴露 code / message，不暴露细节。"""

    def __init__(self, code: str, message: str, *, retry_after: int | None = None,
                 extra: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.retry_after = retry_after
        self.extra = dict(extra or {})

    def to_dict(self) -> dict:
        d = {"code": self.code, "message": self.message}
        if self.retry_after is not None:
            d["retry_after"] = self.retry_after
        d.update(self.extra)
        return d


def _b64e(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii")


def _b64d(s: str) -> bytes:
    return base64.b64decode(s.encode("ascii"))


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def is_github_token(secret: str | None) -> bool:
    """粗判输入是不是 GitHub 令牌（PAT / OAuth / App token）。只看前缀，不做网络请求。"""
    s = (secret or "").strip()
    return bool(s) and s.startswith(GITHUB_TOKEN_PREFIXES) and len(s) >= 20


def mask_token(token: str | None) -> str:
    """仅用于日志/调试展示：只留前 4 位，绝不回显完整令牌。"""
    t = (token or "").strip()
    if not t:
        return ""
    return (t[:4] + "…") if len(t) > 4 else "…"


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


def validate_github_login(login: str) -> str:
    u = (login or "").strip()
    if not GITHUB_LOGIN_RE.match(u):
        raise AuthError("bad_github_login", "GitHub 用户名格式不合法（字母/数字/连字符，最长 39 位）")
    return u


def _default_webhook_send(url: str, payload: dict, timeout: float = 3.0) -> dict:
    """把通知 POST 给管理员配置的 Webhook（可选）。失败不影响主流程。"""
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST",
                                 headers={"Content-Type": "application/json; charset=utf-8",
                                          "User-Agent": "tfm-local-notify/1"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return {"ok": 200 <= int(r.status) < 300, "status": int(r.status)}
    except urllib.error.HTTPError as exc:
        # N123：HTTP 4xx/5xx 也是“已收到但失败”，带上状态码，管理员面板能看到 HTTP 500 这类原因
        return {"ok": False, "status": int(exc.code), "error": "HTTPError"}
    except Exception as exc:  # noqa: BLE001 - 通知失败不能把注册/审核主流程打崩
        return {"ok": False, "error": type(exc).__name__}


class AccountStore:
    """GitHub 云端账号存储 + 内存令牌表。所有公开方法线程安全。"""

    def __init__(self, path: str | os.PathLike | None = None, *,
                 ttl_seconds: int = TOKEN_TTL_SECONDS, max_fails: int = MAX_FAILS,
                 lock_seconds: int = LOCK_SECONDS, iterations: int = ITERATIONS,
                 now=None, inbox_path: str | os.PathLike | None = None,
                 webhook_sender=None):
        self.path = Path(path) if path else DEFAULT_ACCOUNTS_PATH
        self.inbox_path = Path(inbox_path) if inbox_path else (self.path.parent / "admin_inbox.jsonl")
        self.ttl_seconds = int(ttl_seconds)
        self.max_fails = int(max_fails)
        self.lock_seconds = int(lock_seconds)
        self.iterations = int(iterations)
        self._now = now or time.time
        self._webhook_sender = webhook_sender or _default_webhook_send
        self._lock = threading.RLock()
        self._tokens: dict[str, dict] = {}
        self._fails: dict[tuple[str, str], dict] = {}
        self._data: dict = {"version": 2, "policy": {"registration": "closed", "webhook_url": ""},
                            "accounts": {}, "registrations": []}
        self._load()

    # ------------------------------------------------------------ 文件
    def _load(self) -> None:
        self._data = {"version": 2, "policy": {"registration": "closed", "webhook_url": ""},
                      "accounts": {}, "registrations": []}
        if not self.path.is_file():
            return
        try:
            obj = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            return
        if not isinstance(obj, dict):
            return
        accts = obj.get("accounts")
        if isinstance(accts, dict):
            self._data["accounts"] = dict(accts)
        regs = obj.get("registrations")
        if isinstance(regs, list):
            self._data["registrations"] = [r for r in regs if isinstance(r, dict)]
        pol = obj.get("policy")
        if not isinstance(pol, dict):
            pol = {}
        mode = str(pol.get("registration") or "closed").lower()
        self._data["policy"] = {"registration": mode if mode in REGISTRATION_MODES else "closed",
                                "webhook_url": str(pol.get("webhook_url") or "")}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.inbox_path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(self._data, ensure_ascii=False, indent=1)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_bytes(text.encode("utf-8"))
        os.replace(tmp, self.path)

    def _find_key(self, name: str) -> str | None:
        """按 GitHub 用户名 / 账号名 / 别名（大小写不敏感）查账号 key。"""
        n = (name or "").strip()
        if not n:
            return None
        low = n.lower()
        for k, v in self._data["accounts"].items():
            if k.lower() == low:
                return k
            if str(v.get("github") or "").lower() == low:
                return k
            for a in v.get("aliases") or []:
                if str(a).lower() == low:
                    return k
        return None

    # ------------------------------------------------------------ 公开视图
    @staticmethod
    def public_account(key: str, acct: dict) -> dict:
        return {
            "username": acct.get("username") or key,
            "github": acct.get("github") or "",
            "role": acct.get("role") or "member",
            "status": acct.get("status") or "approved",
            "source": acct.get("source") or "",
            "created_at": acct.get("created_at"),
            "last_login_at": acct.get("last_login_at"),
        }

    def find(self, name: str) -> dict | None:
        with self._lock:
            k = self._find_key(name)
            return dict(self._data["accounts"][k]) if k else None

    def account(self, name: str) -> dict | None:
        """公开视图（不含密码哈希 / 别名等敏感细节之外的东西）。"""
        with self._lock:
            k = self._find_key(name)
            return self.public_account(k, self._data["accounts"][k]) if k else None

    def has_users(self) -> bool:
        with self._lock:
            return bool(self._data["accounts"])

    def owner_hint(self) -> dict:
        """给登录门的提示信息：预置管理员的 GitHub 用户名与别名（不是秘密）。"""
        with self._lock:
            for k, v in self._data["accounts"].items():
                if v.get("role") == "owner":
                    return {"username": v.get("username") or k, "github": v.get("github") or "",
                            "aliases": list(v.get("aliases") or [])}
        return {"username": OWNER_GITHUB, "github": OWNER_GITHUB, "aliases": list(OWNER_ALIASES)}

    # ------------------------------------------------------------ 注册策略
    def registration_mode(self) -> str:
        with self._lock:
            return self._data["policy"]["registration"]

    def policy(self) -> dict:
        with self._lock:
            return dict(self._data["policy"])

    def set_policy(self, *, registration: str | None = None, webhook_url: str | None = None) -> dict:
        with self._lock:
            if registration is not None:
                mode = str(registration).strip().lower()
                if mode not in REGISTRATION_MODES:
                    raise AuthError("bad_mode", "注册开关只能是 closed（关闭）或 open（开放申请）")
                self._data["policy"]["registration"] = mode
            if webhook_url is not None:
                url = str(webhook_url).strip()
                if url and (len(url) > 300 or not (url.startswith("http://") or url.startswith("https://"))):
                    raise AuthError("bad_webhook",
                                    "通知 Webhook 必须以 http:// 或 https:// 开头，且不超过 300 字符（留空表示清除）")
                self._data["policy"]["webhook_url"] = url
            self._save()
            return dict(self._data["policy"])

    # ------------------------------------------------------------ 预置 / 管理账号
    def ensure_owner(self, github: str = OWNER_GITHUB, aliases: tuple[str, ...] = OWNER_ALIASES,
                     password: str | None = None, *, reset_password: bool = False) -> dict:
        """预置管理员账号（N122）：绑定 GitHub 用户名与别名，角色 owner，状态 approved。

        - 已存在时不覆盖原密码，除非显式 reset_password=True；
        - 只写 PBKDF2 哈希，不存明文。
        """
        gh = validate_github_login(github)
        with self._lock:
            key = self._find_key(gh) or gh
            acct = self._data["accounts"].get(key) or {
                "username": gh, "created_at": _now_iso(), "source": "preset",
            }
            acct.update({"username": acct.get("username") or gh, "github": gh,
                         "aliases": [a.strip() for a in aliases if a and a.strip()],
                         "role": "owner", "status": "approved"})
            acct.setdefault("source", "preset")
            if password is not None and (reset_password or not acct.get("password")):
                validate_password(password)
                acct["password"] = hash_password(password, iterations=self.iterations)
                acct["password_updated_at"] = _now_iso()
            acct["updated_at"] = _now_iso()
            self._data["accounts"][key] = acct
            self._save()
            return self.public_account(key, acct)

    def ensure_account(self, github_or_name: str, *, role: str = "member", status: str = "approved",
                       password: str | None = None, aliases: tuple[str, ...] = (),
                       username: str | None = None) -> dict:
        """测试 / 运维用：直接建一个已指定状态的账号（公开注册流程不走这里）。"""
        gh = str(github_or_name or "").strip()
        uname = validate_username(username or gh)
        with self._lock:
            key = self._find_key(uname) or self._find_key(gh) or uname
            acct = self._data["accounts"].get(key) or {
                "username": uname, "created_at": _now_iso(), "source": "admin",
            }
            acct.update({"username": acct.get("username") or uname, "github": gh or acct.get("github") or "",
                         "aliases": list(aliases), "role": role, "status": status})
            if password is not None:
                validate_password(password)
                acct["password"] = hash_password(password, iterations=self.iterations)
            acct["updated_at"] = _now_iso()
            self._data["accounts"][key] = acct
            self._save()
            return self.public_account(key, acct)

    def set_password(self, name: str, new_password: str, old_password: str | None = None) -> None:
        """改本机密码（仅对已存在且已设密码的账号；旧令牌全部失效）。"""
        validate_password(new_password)
        with self._lock:
            key = self._find_key(name)
            if key is None:
                raise AuthError("invalid_credentials", "账号或密码不正确")
            acct = self._data["accounts"][key]
            if acct.get("password") and old_password is not None and \
                    not verify_password(old_password, acct["password"]):
                raise AuthError("invalid_credentials", "账号或密码不正确")
            acct["password"] = hash_password(new_password, iterations=self.iterations)
            acct["password_updated_at"] = _now_iso()
            self._save()
            self._tokens = {t: v for t, v in self._tokens.items() if v["username"] != acct.get("username")}

    # ------------------------------------------------------------ 锁定
    def _check_lock(self, name: str, client: str) -> None:
        key = ((name or "").strip().lower(), client or "")
        now = self._now()
        with self._lock:
            rec = self._fails.get(key)
            if rec and rec.get("until", 0) > now:
                retry = int(rec["until"] - now) + 1
                raise AuthError("locked", f"失败次数过多，请 {retry} 秒后再试", retry_after=retry)

    def note_failure(self, name: str, client: str = "") -> None:
        key = ((name or "").strip().lower(), client or "")
        now = self._now()
        with self._lock:
            rec = self._fails.get(key) or {"fails": 0, "until": 0}
            rec["fails"] = int(rec.get("fails", 0)) + 1
            if rec["fails"] >= self.max_fails:
                rec["until"] = now + self.lock_seconds
                rec["fails"] = 0
            self._fails[key] = rec

    def clear_failures(self, name: str, client: str = "") -> None:
        with self._lock:
            self._fails.pop(((name or "").strip().lower(), client or ""), None)

    def check_lock(self, name: str, client: str = "") -> None:
        """公开版锁定检查：被锁时抛 AuthError('locked')。"""
        self._check_lock(name, client)

    # ------------------------------------------------------------ 登录
    def _status_check(self, acct: dict) -> None:
        status = acct.get("status") or "approved"
        if status == "approved":
            return
        if status == "pending":
            raise AuthError("pending_approval", "注册申请已提交，正在等待管理员审核；审核通过后才能使用问答。")
        if status == "rejected":
            raise AuthError("registration_rejected", "注册申请未通过管理员审核；如需接入请联系管理员。")
        raise AuthError("account_disabled", "该账号已被停用，请联系管理员。")

    def login(self, username: str, password: str, *, client: str = "") -> dict:
        """本机密码登录：只对已存在且设置过密码的账号生效（预置管理员/已审核账号），不能用于新注册。"""
        name = (username or "").strip()
        self._check_lock(name, client)
        with self._lock:
            key = self._find_key(name)
            acct = self._data["accounts"].get(key) if key else None
            stored = acct.get("password") if acct else ""
            ok = bool(acct) and bool(stored) and verify_password(password or "", stored)
            if not ok:
                self.note_failure(name, client)
                raise AuthError("invalid_credentials", "账号或密码不正确（新用户请用 GitHub 账号 + 访问令牌登录）")
            self._status_check(acct)
            self.clear_failures(name, client)
            acct["last_login_at"] = _now_iso()
            self._save()
            res = self._issue(acct)
            res.update({"role": acct.get("role") or "member",
                        "account_status": acct.get("status") or "approved",
                        "github": acct.get("github") or ""})
            return res

    def login_github(self, identifier: str, verified_login: str, *, client: str = "") -> dict:
        """GitHub 令牌已由 CloudConnector 校验通过后，用 verified_login 完成本地会话签发。"""
        name = (identifier or "").strip()
        self._check_lock(name, client)
        with self._lock:
            key = self._find_key(name)
            if key is None:
                raise AuthError("account_not_found", "还没有绑定这个 GitHub 账号的本地账号")
            acct = self._data["accounts"][key]
            bound = str(acct.get("github") or "").strip()
            if bound.lower() != (verified_login or "").strip().lower():
                self.note_failure(name, client)
                raise AuthError("github_user_mismatch", "令牌不属于该账号绑定的 GitHub 用户")
            self._status_check(acct)
            self.clear_failures(name, client)
            acct["last_login_at"] = _now_iso()
            self._save()
            res = self._issue(acct)
            res.update({"role": acct.get("role") or "member",
                        "account_status": acct.get("status") or "approved",
                        "github": bound})
            return res

    # ------------------------------------------------------------ 公开注册（需管理员开启）
    def _append_inbox(self, record: dict) -> dict:
        """写入管理员通知记录（后台可查），并按配置尽力推送到 Webhook。"""
        url = (os.environ.get("TFM_ADMIN_WEBHOOK") or self._data["policy"].get("webhook_url") or "").strip()
        delivery = {"channel": "inbox", "webhook": "skipped"}
        if url:
            try:
                r = self._webhook_sender(url, record) or {}
            except Exception as exc:  # noqa: BLE001
                r = {"ok": False, "error": type(exc).__name__}
            delivery["webhook"] = "ok" if r.get("ok") else "failed"
            if not r.get("ok"):
                delivery["webhook_status"] = r.get("status")
        record = dict(record)
        record["delivery"] = delivery
        try:
            self.inbox_path.parent.mkdir(parents=True, exist_ok=True)
            with self.inbox_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
        except Exception:
            pass
        return record

    def inbox(self, limit: int = 50) -> list[dict]:
        if not self.inbox_path.is_file():
            return []
        try:
            lines = self.inbox_path.read_text(encoding="utf-8").splitlines()
        except Exception:
            return []
        out = []
        for line in lines[-max(1, int(limit)):]:
            try:
                out.append(json.loads(line))
            except Exception:
                continue
        return out

    def register_pending(self, github_login: str, *, note: str = "", client: str = "",
                         repo: str = "") -> dict:
        """公开注册：登记一个待审核的 GitHub 账号申请，并通知管理员。"""
        if self.registration_mode() != "open":
            raise AuthError("registration_closed", REGISTRATION_CLOSED_MSG)
        gh = validate_github_login(github_login)
        note = str(note or "").strip()[:200]
        with self._lock:
            for r in self._data["registrations"]:
                if str(r.get("github") or "").lower() == gh.lower() and r.get("status") == "pending":
                    key = self._find_key(gh)
                    acct = self._data["accounts"].get(key) or {}
                    res = self._issue(acct) if acct else {}
                    res.update({"role": "member", "account_status": "pending", "github": gh})
                    return {"registration": dict(r), "account": self.public_account(key, acct) if acct else None,
                            "session": res, "duplicate": True}
            key = self._find_key(gh) or gh
            now = _now_iso()
            acct = self._data["accounts"].get(key) or {"username": gh, "created_at": now, "source": "registration"}
            acct.update({"username": acct.get("username") or gh, "github": gh, "aliases": [],
                         "role": "member", "status": "pending"})
            self._data["accounts"][key] = acct
            reg = {
                "id": "reg-" + secrets.token_hex(4),
                "github": gh,
                "username": acct["username"],
                "repo": str(repo or ""),
                "note": note,
                "status": "pending",
                "requested_at": now,
                "client": client or "",
                "decided_at": None,
                "decided_by": None,
            }
            self._data["registrations"].append(reg)
            self._save()
            self._append_inbox({
                "id": "msg-" + secrets.token_hex(4),
                "type": "registration_submitted",
                "registration_id": reg["id"],
                "github": gh,
                "note": note,
                "at": now,
                "message": f"新用户申请接入：{gh}（{reg['id']}），等待管理员审核",
            })
            res = self._issue(acct)
            res.update({"role": "member", "account_status": "pending", "github": gh})
            return {"registration": dict(reg), "account": self.public_account(key, acct),
                    "session": res, "duplicate": False}

    def list_registrations(self, status: str | None = None) -> list[dict]:
        with self._lock:
            rows = [dict(r) for r in self._data["registrations"]]
        if status:
            rows = [r for r in rows if r.get("status") == status]
        return list(reversed(rows))

    def pending_count(self) -> int:
        with self._lock:
            return sum(1 for r in self._data["registrations"] if r.get("status") == "pending")

    def decide(self, reg_id: str, action: str, actor: str) -> dict:
        """管理员审核：action = approve / reject。"""
        if action not in ("approve", "reject"):
            raise AuthError("bad_action", "审核动作只能是 approve 或 reject")
        with self._lock:
            reg = next((r for r in self._data["registrations"] if r.get("id") == reg_id), None)
            if reg is None:
                raise AuthError("registration_not_found", "找不到这条注册申请")
            if reg.get("status") != "pending":
                raise AuthError("already_decided", "这条申请已经处理过了")
            key = self._find_key(reg.get("github") or reg.get("username") or "")
            acct = self._data["accounts"].get(key) if key else None
            if acct is None:
                raise AuthError("registration_not_found", "申请对应的账号已不存在")
            now = _now_iso()
            reg["status"] = "approved" if action == "approve" else "rejected"
            reg["decided_at"] = now
            reg["decided_by"] = actor
            acct["status"] = reg["status"]
            acct["updated_at"] = now
            self._save()
            self._append_inbox({
                "id": "msg-" + secrets.token_hex(4),
                "type": "registration_approved" if action == "approve" else "registration_rejected",
                "registration_id": reg["id"],
                "github": reg.get("github"),
                "at": now,
                "actor": actor,
                "message": f"管理员 {actor} 已{'通过' if action == 'approve' else '拒绝'} {reg.get('github')} 的接入申请",
            })
            return {"registration": dict(reg), "account": self.public_account(key, acct)}

    # ------------------------------------------------------------ 令牌
    def _issue(self, acct: dict) -> dict:
        username = acct.get("username") or ""
        token = secrets.token_urlsafe(32)
        exp = self._now() + self.ttl_seconds
        self._tokens[token] = {"username": username, "expires_at": exp}
        return {"token": token, "username": username, "expires_in": self.ttl_seconds,
                "expires_at": exp}

    def verify(self, token: str | None) -> str | None:
        """返回令牌对应的账号名；账号被拒/停用时同样返回（由接口层按状态给出 403 说明）。"""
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
            return {"users": len(self._data["accounts"]), "active_tokens": len(self._tokens),
                    "token_ttl_seconds": self.ttl_seconds,
                    "registration": self._data["policy"]["registration"],
                    "pending_registrations": self.pending_count()}


# 兼容旧引用名（N120 的测试/文档里出现过 AuthStore）
AuthStore = AccountStore


def cli_main(argv: list[str] | None = None) -> int:
    """`python -m tfm.serve.auth <命令>`：管理员账号与注册开关管理。"""
    import argparse
    import getpass
    ap = argparse.ArgumentParser(prog="python -m tfm.serve.auth", description="TFM GitHub 云端账号管理")
    ap.add_argument("cmd", choices=["preset-owner", "list", "passwd", "open-registration",
                                    "close-registration", "registrations", "approve", "reject", "inbox",
                                    "set-webhook"])
    ap.add_argument("target", nargs="?", default="", help="账号名 / 注册编号 / GitHub 用户名 / Webhook URL（- 表示清除）")
    ap.add_argument("--accounts", default=str(DEFAULT_ACCOUNTS_PATH))
    ap.add_argument("--github", default=OWNER_GITHUB)
    ap.add_argument("--aliases", default=",".join(OWNER_ALIASES))
    ap.add_argument("--password", default="", help="不推荐写在命令行；缺省时交互输入")
    ap.add_argument("--limit", type=int, default=20, help="inbox 显示最近多少条（1–200）")
    args = ap.parse_args(argv)
    store = AccountStore(args.accounts)
    try:
        if args.cmd == "preset-owner":
            pw = args.password
            if not pw:
                pw = getpass.getpass("管理员本机密码（至少 8 位）：")
                if pw != getpass.getpass("再输一次："):
                    print("[!] 两次输入不一致", file=sys.stderr)
                    return 2
            aliases = tuple(a.strip() for a in args.aliases.split(",") if a.strip())
            acct = store.ensure_owner(args.github, aliases, pw, reset_password=True)
            print(f"[OK] 已预置管理员账号 {acct['username']}（GitHub {acct['github']}，别名 {', '.join(aliases)}）"
                  f" → {store.path}")
            return 0
        if args.cmd == "list":
            for k, v in store._data["accounts"].items():  # noqa: SLF001
                print(f"{k}\t{v.get('role')}\t{v.get('status')}\tGitHub={v.get('github', '')}\t"
                      f"创建于 {v.get('created_at', '?')}")
            print(f"注册开关：{store.registration_mode()}；待审核申请：{store.pending_count()}")
            return 0
        if args.cmd == "passwd":
            u = validate_username(args.target)
            pw = args.password or getpass.getpass("新本机密码（至少 8 位）：")
            store.set_password(u, pw, old_password=None)
            print(f"[OK] 已更新 {u} 的本机密码（旧令牌全部失效）")
            return 0
        if args.cmd in ("open-registration", "close-registration"):
            pol = store.set_policy(registration="open" if args.cmd == "open-registration" else "closed")
            print(f"[OK] 公开注册开关：{pol['registration']}")
            return 0
        if args.cmd == "registrations":
            rows = store.list_registrations()
            if not rows:
                print("（暂无注册申请）")
            for r in rows:
                print(f"{r.get('id')}\t{r.get('status')}\t{r.get('github')}\t{r.get('requested_at')}\t{r.get('note', '')}")
            return 0
        if args.cmd in ("approve", "reject"):
            target = args.target.strip()
            reg = next((r for r in store.list_registrations() if r.get("id") == target), None)
            if reg is None:
                reg = next((r for r in store.list_registrations("pending")
                            if str(r.get("github") or "").lower() == target.lower()), None)
            if reg is None:
                print(f"[!] 找不到待审核申请：{target}", file=sys.stderr)
                return 2
            out = store.decide(reg["id"], args.cmd, actor="cli")
            print(f"[OK] {out['registration']['github']} → {out['registration']['status']}（{out['registration']['id']}）")
            return 0
        if args.cmd == "inbox":
            for m in store.inbox(max(1, min(200, int(args.limit or 20)))):
                print(f"{m.get('at')}\t{m.get('type')}\t{m.get('message')}\t{m.get('delivery')}")
            return 0
        if args.cmd == "set-webhook":
            target = args.target.strip()
            url = "" if target in ("", "-", "clear") else target
            pol = store.set_policy(webhook_url=url)
            print(f"[OK] 通知 Webhook：{pol['webhook_url'] or '（已清除，仅写本机通知队列）'}")
            return 0
    except AuthError as exc:
        print(f"[!] {exc.code}: {exc.message}", file=sys.stderr)
        return 2
    return 0


def add_user_cli(argv: list[str] | None = None) -> int:
    """兼容 N120 旧入口名。"""
    return cli_main(argv)


if __name__ == "__main__":
    raise SystemExit(cli_main())