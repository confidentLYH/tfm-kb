"""N120：GitHub 云端接口连接器——用 GitHub 用户名 + 个人访问令牌验证并读取已发布的接口清单。

定位：
    GitHub 仓库（confidentLYH/tfm-kb）的 gh-pages 托管本平台的静态「接口」：
        https://confidentLYH.github.io/tfm-kb/api.json       接口契约
        https://confidentLYH.github.io/tfm-kb/data/manifest.json  数据清单
    本地页面里输入 GitHub 用户名与 Personal Access Token（不是 GitHub 登录密码），
    由本机服务向 api.github.com 验证身份、确认仓库可访问、读回线上 manifest 并核对版本。

安全边界：
    - 令牌只用于本次请求的 Authorization 头，不写盘、不进日志、不回显在状态或错误里。
    - 只做只读校验（GET /user、GET /repos/{owner}/{repo}、读取 manifest），不写仓库。
    - 任何网络失败都转成明确错误码，不抛栈、不把异常原文（可能含请求头）返回给前端。
    - 测试可注入 fetch(url, headers) -> (status, bytes) 替身，不联网。
"""

from __future__ import annotations

import base64
import hashlib
import json
import urllib.error
import urllib.request
from datetime import datetime, timezone
from urllib.parse import quote

DEFAULT_REPO = "confidentLYH/tfm-kb"
DEFAULT_PAGES = "https://confidentLYH.github.io/tfm-kb"
API = "https://api.github.com"
MAX_CLOUD_FILE_BYTES = 512 * 1024  # 云端文件读取上限：足够看 meta/manifest/api，不把整包拖进内存


class CloudError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message

    def to_dict(self) -> dict:
        return {"code": self.code, "message": self.message}


def _urllib_fetch(url: str, headers: dict | None = None, timeout: float = 10.0):
    h = {"User-Agent": "tfm-local/1", "Accept": "application/vnd.github+json"}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        try:
            body = e.read()
        except Exception:
            body = b""
        return e.code, body


class CloudConnector:
    """最近一次连接结果保存在内存；令牌不保留。"""

    def __init__(self, *, fetch=None, repo: str = DEFAULT_REPO,
                 pages_base: str = DEFAULT_PAGES, timeout: float = 10.0):
        self._fetch = fetch or (lambda url, headers=None: _urllib_fetch(url, headers, timeout))
        self.repo = repo
        self.pages_base = pages_base.rstrip("/")
        self._state: dict = {"connected": False}
        # N122：连接成功时记住清单里登记的文件路径与 sha256，供 /api/cloud/file 白名单校验；
        # 不保存令牌（边界与 N120 相同）。
        self._file_hashes: dict[str, str] = {}
        self._allowed_paths: set[str] = set()
        # N123：清单里每份文件的元信息（路径/字节/行数/sha256），供页面下拉选择读取
        self._file_index: list[dict] = []

    # ------------------------------------------------------------ 查询
    def status(self) -> dict:
        return json.loads(json.dumps(self._state, ensure_ascii=False))

    def disconnect(self) -> dict:
        self._state = {"connected": False}
        self._file_hashes = {}
        self._allowed_paths = set()
        self._file_index = []
        return self.status()

    # ------------------------------------------------------------ N123：云端文件列表
    def files(self) -> list[dict]:
        """返回线上清单里登记的可读文件列表（只读，不含令牌）；未连接时抛 CloudError。"""
        if not self._state.get("connected"):
            raise CloudError("cloud_not_connected", "尚未连接 GitHub 云端，请先登录或连接 GitHub 账号")
        return [dict(x) for x in self._file_index]

    # ------------------------------------------------------------ N122：读取云端内容
    def fetch_file(self, rel_path: str) -> dict:
        """读取 GitHub 云端已发布清单里登记的某个文件，并按清单 sha256 校验。

        只允许清单登记的文件（外加 data/manifest.json），避免把本机接口变成任意 URL 代理；
        读取走公开的 GitHub Pages，不需要也不能携带令牌。
        """
        if not self._state.get("connected"):
            raise CloudError("cloud_not_connected", "尚未连接 GitHub 云端，请先登录或连接 GitHub 账号")
        rel = (rel_path or "").strip().lstrip("/")
        if (not rel or "\\" in rel or "?" in rel or "#" in rel
                or any(seg in ("..", ".") for seg in rel.split("/"))):
            raise CloudError("file_not_allowed", "云端文件路径不合法")
        if rel not in self._allowed_paths:
            sample = "、".join(sorted(self._allowed_paths)[:4]) or "（当前清单为空）"
            raise CloudError("file_not_allowed", f"只能读取已发布清单登记的文件，例如 {sample}；{rel} 不在清单内")
        st, body = self._call(f"{self.pages_base}/{quote(rel, safe='/')}", None)
        if st != 200:
            raise CloudError("file_unavailable", f"GitHub Pages 读取失败（HTTP {st}）：{rel}")
        if len(body) > MAX_CLOUD_FILE_BYTES:
            raise CloudError("file_too_large", f"云端文件超过 {MAX_CLOUD_FILE_BYTES // 1024} KB 读取上限：{rel}")
        sha = hashlib.sha256(body).hexdigest()
        expected = self._file_hashes.get(rel)
        out = {
            "path": rel,
            "bytes": len(body),
            "sha256": sha,
            "expected_sha256": expected,
            "sha256_ok": (sha == expected) if expected else None,
            "source": "pages",
            "fetched_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        }
        if rel.endswith(".json"):
            try:
                parsed = json.loads(body.decode("utf-8"))
                if isinstance(parsed, dict) and len(body) <= 256 * 1024:
                    out["json"] = parsed
            except Exception:
                out["sha256_ok"] = False if expected else None
        return out

    # ------------------------------------------------------------ 连接
    def connect(self, username: str, token: str, repo: str | None = None) -> dict:
        username = (username or "").strip()
        token = (token or "").strip()
        repo = (repo or self.repo or DEFAULT_REPO).strip().strip("/")
        if not username or not token:
            raise CloudError("missing_credentials", "请填写 GitHub 用户名和个人访问令牌")
        if repo.count("/") != 1:
            raise CloudError("bad_repo", "仓库格式应为 owner/repo")
        auth = {"Authorization": f"Bearer {token}"}

        # 1) 验证令牌属于这个账号
        st, body = self._call(f"{API}/user", auth)
        if st == 401:
            raise CloudError("github_unauthorized", "用户名或令牌不正确（请使用 Personal Access Token，不是登录密码）")
        if st != 200:
            raise CloudError("github_error", f"GitHub 用户校验失败（HTTP {st}）")
        try:
            me = json.loads(body.decode("utf-8"))
        except Exception:
            raise CloudError("github_error", "GitHub 返回了无法解析的内容") from None
        login = str(me.get("login") or "")
        if login.lower() != username.lower():
            raise CloudError("github_user_mismatch", "令牌不属于所填的 GitHub 用户名")

        # 2) 确认仓库可访问
        st, body = self._call(f"{API}/repos/{repo}", auth)
        if st == 404:
            raise CloudError("repo_not_found", f"找不到仓库或令牌无权访问：{repo}")
        if st in (401, 403):
            raise CloudError("github_forbidden", "令牌没有读取该仓库的权限")
        if st != 200:
            raise CloudError("github_error", f"仓库校验失败（HTTP {st}）")
        try:
            rj = json.loads(body.decode("utf-8"))
        except Exception:
            rj = {}

        # 3) 读线上接口清单：先 Pages（公开），失败再走 GitHub API（私有仓库也能读）
        manifest, source = None, ""
        st, body = self._call(f"{self.pages_base}/data/manifest.json", None)
        if st == 200:
            try:
                manifest, source = json.loads(body.decode("utf-8")), "pages"
            except Exception:
                manifest = None
        if manifest is None:
            st, body = self._call(
                f"{API}/repos/{repo}/contents/web/data/manifest.json", auth)
            if st != 200:
                st, body = self._call(
                    f"{API}/repos/{repo}/contents/data/manifest.json?ref=gh-pages", auth)
            if st == 200:
                try:
                    cj = json.loads(body.decode("utf-8"))
                    manifest = json.loads(base64.b64decode(cj.get("content", "")).decode("utf-8"))
                    source = "github_api"
                except Exception:
                    manifest = None

        msum = None
        hashes: dict[str, str] = {}
        file_index: list[dict] = []
        if isinstance(manifest, dict):
            files = manifest.get("files") or {}
            if isinstance(files, dict):
                for k, info in files.items():
                    if isinstance(info, dict) and info.get("path") and info.get("sha256"):
                        hashes[str(info["path"])] = str(info["sha256"])
                        file_index.append({"key": str(k), "kind": "data", "path": str(info["path"]),
                                           "bytes": int(info.get("bytes") or 0),
                                           "rows": info.get("rows"),
                                           "sha256": str(info["sha256"])})
            api_info = manifest.get("api")
            if isinstance(api_info, dict) and api_info.get("path") and api_info.get("sha256"):
                hashes[str(api_info["path"])] = str(api_info["sha256"])
                file_index.append({"key": "api", "kind": "api", "path": str(api_info["path"]),
                                   "bytes": int(api_info.get("bytes") or 0),
                                   "rows": api_info.get("rows"),
                                   "sha256": str(api_info["sha256"])})
            file_index.sort(key=lambda x: (0 if x["path"] == "data/meta.json" else 1, x["path"]))
            msum = {"schema": manifest.get("schema"), "generated_at": manifest.get("generated_at"),
                    "entry": manifest.get("entry"),
                    "files": len(files) if isinstance(files, dict) else 0,
                    "file_names": sorted(files.keys()) if isinstance(files, dict) else [],
                    "files_index": [dict(x) for x in file_index]}
        self._file_hashes = hashes
        self._allowed_paths = set(hashes) | {"data/manifest.json"}
        self._file_index = file_index

        self._state = {
            "connected": True,
            "user": login,
            "repo": str(rj.get("full_name") or repo),
            "private": bool(rj.get("private")),
            "source": source or "none",
            "manifest": msum,
            "files_verifiable": len(hashes),
            "api_base": f"{self.pages_base}/api.json",
            "checked_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        }
        return self.status()

    def _call(self, url: str, headers: dict | None):
        try:
            return self._fetch(url, headers)
        except Exception:
            raise CloudError("github_unreachable",
                             "连不上 GitHub（检查网络或系统代理），本地功能不受影响") from None


def contract(version: str = "N123", repo: str = DEFAULT_REPO,
             pages_base: str = DEFAULT_PAGES) -> dict:
    """接口契约（本机接口 + GitHub 静态数据接口），同时写进 web/api.json 并由 /api/contract 返回。"""
    return {
        "schema": "tfm-api/1",
        "version": version,
        "service": "基于TSRL的交通领域大模型 · 本机接口",
        "bind": "127.0.0.1",
        "auth": {
            "type": "bearer",
            "header": "Authorization: Bearer <token>",
            "login": "POST /api/auth/login",
            "register": "POST /api/auth/register",
            "logout": "POST /api/auth/logout",
            "status": "GET /api/auth/status",
            "note": ("N122 GitHub 云端账号：预置管理员 confidentLYH（别名 1436779982@qq.com）；"
                     "GitHub 用户名/别名 + GitHub Personal Access Token 登录并由服务端校验，"
                     "登录后自动连接该账号的 GitHub 云端清单；公开注册默认关闭，管理员开放后"
                     "新用户凭 GitHub 账号申请，申请写入 data/auth/accounts.json 并进入管理员通知队列，"
                     "审核通过前不能调用提问接口。令牌只在内存，重启失效。"),
        },
        "endpoints": [
            {"method": "GET", "path": "/api/health", "auth": False,
             "desc": "健康检查与会话策略"},
            {"method": "GET", "path": "/api/auth/status", "auth": False,
             "desc": "是否开启登录、当前令牌是否有效、角色/账号状态、注册开关与预置管理员提示"},
            {"method": "POST", "path": "/api/auth/register", "auth": False,
             "body": {"username": "GitHub 用户名", "password": "GitHub Personal Access Token", "note": "str?"},
             "desc": "公开注册（默认关闭；管理员开启后凭 GitHub PAT 申请，记录并通知管理员，待审核）"},
            {"method": "POST", "path": "/api/auth/login", "auth": False,
             "body": {"username": "GitHub 用户名或已绑定别名", "password": "GitHub PAT 或管理员本机密码"},
             "desc": "登录并（凭 GitHub PAT 时）自动连接 GitHub 云端，返回 Bearer 令牌"},
            {"method": "POST", "path": "/api/auth/logout", "auth": True, "desc": "注销当前令牌"},
            {"method": "POST", "path": "/api/ask", "auth": True,
             "body": {"id": "int", "question": "str", "session": "str?", "model": "str?",
                      "facts": ["str?"], "explain": "bool?"},
             "desc": "问答：判定 / 计算 / 释义 / 资料检索，返回四段追溯"},
            {"method": "GET", "path": "/api/materials?q=&top=", "auth": True,
             "desc": "资料库原文片段检索（N114 字符 n-gram，保持旧行为）"},
            {"method": "GET", "path": "/api/kb/search?q=&mode=&source=&top=", "auth": True,
             "desc": "N121 语料知识库检索：BM25F / 向量 / RRF 混合，返回逐字原文与完整追溯"},
            {"method": "GET", "path": "/api/kb/term?term=", "auth": True,
             "desc": "N121 规范词条查表（原文定义、出处、频次）"},
            {"method": "GET", "path": "/api/kb/neighbors?term=&top=", "auth": True,
             "desc": "N121 词向量近邻（统计相近词，不代表同义）"},
            {"method": "GET", "path": "/api/contract", "auth": False, "desc": "本接口契约"},
            {"method": "POST", "path": "/api/cloud/connect", "auth": True,
             "body": {"username": "GitHub 用户名", "token": "Personal Access Token", "repo": "owner/repo?"},
             "desc": "验证 GitHub 令牌并读取线上接口清单；令牌不落盘"},
            {"method": "GET", "path": "/api/cloud/status", "auth": True, "desc": "最近一次云端连接状态"},
            {"method": "POST", "path": "/api/cloud/disconnect", "auth": True, "desc": "断开云端连接记录"},
            {"method": "GET", "path": "/api/cloud/file?path=data/meta.json", "auth": True,
             "desc": "N122 读取 GitHub 云端已发布清单登记的文件，并按清单 sha256 校验"},
            {"method": "GET", "path": "/api/cloud/files", "auth": True,
             "desc": "N123 列出 GitHub 云端清单登记的可读文件（路径/字节/行数/sha256，供页面下拉选择读取）"},
            {"method": "GET", "path": "/api/admin/registrations", "auth": True,
             "desc": "N122 管理员查看注册申请、待审核数、通知队列与 Webhook 配置（仅 owner）"},
            {"method": "POST", "path": "/api/admin/registrations/{id}/approve", "auth": True,
             "desc": "N122 管理员通过注册申请（仅 owner）"},
            {"method": "POST", "path": "/api/admin/registrations/{id}/reject", "auth": True,
             "desc": "N122 管理员拒绝注册申请（仅 owner）"},
            {"method": "GET", "path": "/api/admin/registration-policy", "auth": True,
             "desc": "N122 查看公开注册开关与通知队列（仅 owner）"},
            {"method": "POST", "path": "/api/admin/registration-policy", "auth": True,
             "body": {"registration": "closed | open", "webhook_url": "str?（http/https，留空清除）"},
             "desc": "N122/N123 管理员开启/关闭公开注册、配置通知 Webhook（仅 owner）"},
            {"method": "GET", "path": "/api/admin/notifications", "auth": True,
             "desc": "N122 发给管理员的通知记录（仅 owner）"},
        ],
        "github": {
            "repo": repo,
            "pages_base": pages_base,
            "static": [
                {"path": "api.json", "desc": "本契约的静态副本"},
                {"path": "index.html", "desc": "单文件网页界面（静态浏览，不含推理）"},
                {"path": "data/manifest.json", "desc": "数据清单与 sha256"},
                {"path": "data/kb_terms.json", "desc": "N118 语料知识库词条索引（421 条，原文定义+出处）"},
                {"path": "data/kb_embeddings.json", "desc": "N119 语料知识库向量（422 词条 × 128 维，纯静态数据）"},
            ],
            "note": "GitHub Pages 只托管静态数据与接口契约，不做推理；推理在本机 127.0.0.1 服务完成。",
        },
    }