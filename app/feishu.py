"""
飞书 API 封装（纯 HTTP，无第三方 SDK）
所有飞书 API 调用都在这里
"""
import json
import os
import time
import logging
import httpx

logger = logging.getLogger(__name__)

BASE = "https://open.feishu.cn/open-apis"

# ─── Token 缓存 ─────────────────────────────────────────────────────────────

_token_cache: dict = {"token": "", "expires_at": 0}


def get_token() -> str:
    """获取 tenant_access_token，自动缓存（有效期约 2 小时）"""
    if time.time() < _token_cache["expires_at"] - 60:
        return _token_cache["token"]

    resp = httpx.post(
        f"{BASE}/auth/v3/tenant_access_token/internal",
        json={
            "app_id": os.environ["FEISHU_APP_ID"],
            "app_secret": os.environ["FEISHU_APP_SECRET"],
        },
        timeout=10,
    )
    data = resp.json()
    if data.get("code") != 0:
        raise RuntimeError(f"获取飞书 Token 失败: {data}")
    _token_cache["token"] = data["tenant_access_token"]
    _token_cache["expires_at"] = time.time() + data.get("expire", 7200)
    return _token_cache["token"]


def _headers() -> dict:
    return {"Authorization": f"Bearer {get_token()}", "Content-Type": "application/json"}


# ─── 消息发送 ────────────────────────────────────────────────────────────────

def send_text(chat_id: str, text: str) -> str:
    """发送纯文本消息，返回 message_id"""
    resp = httpx.post(
        f"{BASE}/im/v1/messages?receive_id_type=chat_id",
        headers=_headers(),
        json={"receive_id": chat_id, "msg_type": "text", "content": json.dumps({"text": text})},
        timeout=10,
    )
    data = resp.json()
    if data.get("code") != 0:
        logger.error("send_text 失败: %s", data)
        return ""
    return data["data"]["message_id"]


def send_text_by_open_id(open_id: str, text: str) -> str:
    """通过 open_id 发送纯文本消息（用于私聊场景）"""
    resp = httpx.post(
        f"{BASE}/im/v1/messages?receive_id_type=open_id",
        headers=_headers(),
        json={"receive_id": open_id, "msg_type": "text", "content": json.dumps({"text": text})},
        timeout=10,
    )
    data = resp.json()
    if data.get("code") != 0:
        logger.error("send_text_by_open_id 失败: %s", data)
        return ""
    return data["data"]["message_id"]


def send_card(chat_id: str, card: dict) -> str:
    """发送消息卡片，返回 message_id"""
    resp = httpx.post(
        f"{BASE}/im/v1/messages?receive_id_type=chat_id",
        headers=_headers(),
        json={"receive_id": chat_id, "msg_type": "interactive", "content": json.dumps(card)},
        timeout=10,
    )
    data = resp.json()
    if data.get("code") != 0:
        logger.error("send_card 失败: %s", data)
        return ""
    return data["data"]["message_id"]


def update_card(message_id: str, card: dict) -> bool:
    """更新已发送的消息卡片"""
    resp = httpx.patch(
        f"{BASE}/im/v1/messages/{message_id}",
        headers=_headers(),
        json={"content": json.dumps(card)},
        timeout=10,
    )
    data = resp.json()
    if data.get("code") != 0:
        logger.error("update_card 失败: %s", data)
        return False
    return True


def reply_text(message_id: str, text: str) -> str:
    """回复某条消息"""
    resp = httpx.post(
        f"{BASE}/im/v1/messages/{message_id}/reply",
        headers=_headers(),
        json={"msg_type": "text", "content": json.dumps({"text": text})},
        timeout=10,
    )
    data = resp.json()
    if data.get("code") != 0:
        logger.error("reply_text 失败: %s", data)
        return ""
    return data["data"]["message_id"]


# ─── 文件下载 ─────────────────────────────────────────────────────────────────

def download_file(message_id: str, file_key: str) -> bytes:
    """从飞书下载消息中的文件，返回二进制内容"""
    resp = httpx.get(
        f"{BASE}/im/v1/messages/{message_id}/resources/{file_key}?type=file",
        headers={"Authorization": f"Bearer {get_token()}"},
        timeout=60,
        follow_redirects=True,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"飞书文件下载失败: HTTP {resp.status_code}")
    return resp.content


# ─── 多维表格（Bitable）─────────────────────────────────────────────────────

def _bitable_token() -> str:
    return os.environ.get("BITABLE_APP_TOKEN", "")


def bitable_add_record(table_id: str, fields: dict) -> str:
    """新增一条记录，返回 record_id"""
    app_token = _bitable_token()
    if not app_token:
        logger.warning("BITABLE_APP_TOKEN 未配置，跳过写入")
        return ""
    resp = httpx.post(
        f"{BASE}/bitable/v1/apps/{app_token}/tables/{table_id}/records",
        headers=_headers(),
        json={"fields": fields},
        timeout=10,
    )
    data = resp.json()
    if data.get("code") != 0:
        logger.error("bitable_add_record 失败: %s", data)
        return ""
    return data["data"]["record"]["record_id"]


def bitable_update_record(table_id: str, record_id: str, fields: dict) -> bool:
    """更新一条记录"""
    app_token = _bitable_token()
    if not app_token:
        return False
    resp = httpx.put(
        f"{BASE}/bitable/v1/apps/{app_token}/tables/{table_id}/records/{record_id}",
        headers=_headers(),
        json={"fields": fields},
        timeout=10,
    )
    data = resp.json()
    if data.get("code") != 0:
        logger.error("bitable_update_record 失败: %s", data)
        return False
    return True


def bitable_list_records(table_id: str, filter_formula: str = "") -> list:
    """查询记录，返回 fields 列表"""
    app_token = _bitable_token()
    if not app_token:
        return []
    params = {"page_size": 500}
    if filter_formula:
        params["filter"] = filter_formula
    resp = httpx.get(
        f"{BASE}/bitable/v1/apps/{app_token}/tables/{table_id}/records",
        headers=_headers(),
        params=params,
        timeout=10,
    )
    data = resp.json()
    if data.get("code") != 0:
        logger.error("bitable_list_records 失败: %s", data)
        return []
    items = data.get("data", {}).get("items", []) or []
    return [{"record_id": r["record_id"], **r["fields"]} for r in items]


# ─── 云盘文件夹 ───────────────────────────────────────────────────────────────

def drive_find_or_create_folder(name: str, parent_token: str) -> str:
    """查找或创建子文件夹，返回 folder_token"""
    # 先列出父文件夹内容
    resp = httpx.get(
        f"{BASE}/drive/v1/files",
        headers=_headers(),
        params={"folder_token": parent_token},
        timeout=10,
    )
    data = resp.json()
    if data.get("code") == 0:
        for item in data.get("data", {}).get("files", []):
            if item.get("name") == name and item.get("type") == "folder":
                return item["token"]

    # 没找到则创建
    resp2 = httpx.post(
        f"{BASE}/drive/v1/files/create_folder",
        headers=_headers(),
        json={"name": name, "folder_token": parent_token},
        timeout=10,
    )
    data2 = resp2.json()
    if data2.get("code") != 0:
        logger.error("drive_create_folder 失败: %s", data2)
        return ""
    return data2["data"]["token"]


# ─── 飞书文档 ────────────────────────────────────────────────────────────────

def doc_create(title: str, folder_token: str = "") -> tuple:
    """创建飞书文档，返回 (document_id, doc_url)"""
    body = {"title": title}
    if folder_token:
        body["folder_token"] = folder_token
    resp = httpx.post(
        f"{BASE}/docx/v1/documents",
        headers=_headers(),
        json=body,
        timeout=10,
    )
    data = resp.json()
    if data.get("code") != 0:
        logger.error("doc_create 失败: %s", data)
        return "", ""
    doc_id = data["data"]["document"]["document_id"]
    return doc_id, f"https://feishu.cn/docx/{doc_id}"


def doc_append_markdown(document_id: str, text: str) -> bool:
    """向文档追加文本内容（按段落写入）"""
    paragraphs = [p for p in text.split("\n") if p.strip()]
    if not paragraphs:
        return True

    children = []
    for para in paragraphs:
        if para.startswith("# "):
            children.append({"block_type": 3, "heading1": {"elements": [
                {"type": 0, "text_run": {"content": para[2:]}}
            ]}})
        elif para.startswith("## "):
            children.append({"block_type": 4, "heading2": {"elements": [
                {"type": 0, "text_run": {"content": para[3:]}}
            ]}})
        else:
            children.append({"block_type": 2, "paragraph": {"elements": [
                {"type": 0, "text_run": {"content": para, "text_element_style": {}}}
            ]}})

    resp = httpx.post(
        f"{BASE}/docx/v1/documents/{document_id}/blocks/{document_id}/children",
        headers=_headers(),
        json={"children": children, "index": -1},
        timeout=15,
    )
    data = resp.json()
    if data.get("code") != 0:
        logger.error("doc_append 失败: %s", data)
        return False
    return True
