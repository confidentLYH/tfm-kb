"""N123：云端文件与管理员面板接口的响应装配 + GET 路由（从 http.py 拆出，避免单文件超 800 行 god-module 上限）。

这些函数只做“把 store / connector 的只读状态拼成可直接 JSON 序列化的 dict”并按需写响应，
不做写状态；鉴权与错误映射复用传入的 handler ``h``（``_require_auth`` / ``_json`` / ``_error``）。
"""

from __future__ import annotations

import os
from urllib.parse import parse_qs

from .cloud import CloudError

CLOUD_HTTP_STATUS = {
    "missing_credentials": 400, "bad_repo": 400,
    "github_unauthorized": 401, "github_user_mismatch": 401,
    "github_forbidden": 403, "repo_not_found": 404,
    "github_unreachable": 502, "github_error": 502,
    "github_timeout": 502,
    "file_not_allowed": 400, "cloud_not_connected": 409,
    "file_unavailable": 502, "file_too_large": 413,
}

_CLOUD_NOT_CONNECTED = "尚未连接 GitHub 云端，请先登录或连接 GitHub 账号"


def _webhook_env_set() -> bool:
    return bool((os.environ.get("TFM_ADMIN_WEBHOOK") or "").strip())


def cloud_files_payload(cloud) -> dict:
    """GET /api/cloud/files：云端清单登记的可读文件（仅白名单元信息，不读正文）。未连接时 cloud.files() 抛 CloudError。"""
    files = cloud.files()
    st = cloud.status()
    return {"ok": True, "repo": st.get("repo"), "user": st.get("user"),
            "count": len(files), "files": files}


def admin_registrations_payload(auth, status_f) -> dict:
    """GET /api/admin/registrations：注册申请列表 + 最近通知队列 + Webhook 配置态。"""
    rows = auth.list_registrations(status_f) if auth is not None else []
    inbox = auth.inbox(20) if auth is not None else []
    return {"ok": True, "registration_mode": auth.registration_mode() if auth else "closed",
            "pending": auth.pending_count() if auth else 0, "registrations": rows,
            "notifications": inbox,
            "webhook_url": (auth.policy().get("webhook_url") if auth else "") or "",
            "webhook_env": _webhook_env_set()}


def admin_policy_payload(auth, st) -> dict:
    """GET /api/admin/registration-policy：策略快照（调用方已在锁内取 st）。"""
    return {"ok": True, "policy": st,
            "registration_mode": st.get("registration", "closed"),
            "pending": auth.pending_count() if auth is not None else 0,
            "webhook_env": _webhook_env_set()}


def handle_cloud_admin_get(h, path: str, parts, cloud, auth, lock) -> bool:
    """处理 /api/cloud/file、/api/cloud/files 与 /api/admin/{registrations,registration-policy,notifications} 的 GET。

    已处理（含鉴权失败已写错误响应）返回 True；不是这些路径返回 False。
    """
    if path == "/api/cloud/file":
        if not h._require_auth()[0]:
            return True
        rel = (parse_qs(parts.query).get("path") or [""])[0].strip()
        if cloud is None:
            h._error(409, "cloud_not_connected", _CLOUD_NOT_CONNECTED)
            return True
        try:
            res = cloud.fetch_file(rel)
        except CloudError as exc:
            h._error(CLOUD_HTTP_STATUS.get(exc.code, 502), exc.code, exc.message)
            return True
        h._json(200, {"ok": True, "cloud_file": res})
        return True
    if path == "/api/cloud/files":
        if not h._require_auth()[0]:
            return True
        if cloud is None:
            h._error(409, "cloud_not_connected", _CLOUD_NOT_CONNECTED)
            return True
        try:
            body = cloud_files_payload(cloud)
        except CloudError as exc:
            h._error(CLOUD_HTTP_STATUS.get(exc.code, 502), exc.code, exc.message)
            return True
        h._json(200, body)
        return True
    if path == "/api/admin/registrations":
        if not h._require_auth(owner_only=True)[0]:
            return True
        qs = parse_qs(parts.query)
        status_f = (qs.get("status") or [""])[0].strip().lower() or None
        h._json(200, admin_registrations_payload(auth, status_f))
        return True
    if path == "/api/admin/registration-policy":
        if not h._require_auth(owner_only=True)[0]:
            return True
        with lock:
            st = auth.policy() if auth is not None else {}
        h._json(200, admin_policy_payload(auth, st))
        return True
    if path == "/api/admin/notifications":
        if not h._require_auth(owner_only=True)[0]:
            return True
        qs = parse_qs(parts.query)
        try:
            lim = max(1, min(200, int((qs.get("limit") or ["50"])[0])))
        except ValueError:
            lim = 50
        h._json(200, {"ok": True, "notifications": auth.inbox(lim) if auth is not None else []})
        return True
    return False