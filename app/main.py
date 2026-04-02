"""
飞书产品需求识别助手 — 主入口
FastAPI + 飞书 Webhook 事件处理
"""
import hashlib
import hmac
import json
import logging
import os
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta

from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, Request, Response

load_dotenv()

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"),
                    format="%(asctime)s %(levelname)s %(name)s — %(message)s")
logger = logging.getLogger(__name__)

from . import feishu, ai, cards, sessions

# ─── 飞书消息去重（内存）────────────────────────────────────────────────────
_seen_event_ids: set = set()


def _is_duplicate(event_id: str) -> bool:
    if event_id in _seen_event_ids:
        return True
    _seen_event_ids.add(event_id)
    if len(_seen_event_ids) > 5000:
        _seen_event_ids.clear()
    return False


# ─── 飞书消息解密 ────────────────────────────────────────────────────────────
def _decrypt_feishu(encrypt: str) -> dict:
    """解密飞书加密消息（如果配置了 ENCRYPT_KEY）"""
    key = os.environ.get("FEISHU_ENCRYPT_KEY", "")
    if not key:
        raise ValueError("无 ENCRYPT_KEY")
    try:
        from Crypto.Cipher import AES
        import base64
        key_bs = hashlib.sha256(key.encode()).digest()
        enc = base64.b64decode(encrypt)
        iv, cipher_text = enc[:16], enc[16:]
        cipher = AES.new(key_bs, AES.MODE_CBC, iv)
        raw = cipher.decrypt(cipher_text)
        pad = raw[-1]
        raw = raw[:-pad]
        return json.loads(raw)
    except Exception as e:
        raise RuntimeError(f"解密失败: {e}")


# ─── FastAPI ─────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("🚀 飞书产品需求助手启动")
    yield
    logger.info("服务停止")


app = FastAPI(lifespan=lifespan)


@app.get("/")
def health():
    return {"status": "ok", "service": "feishu-sales-bot"}


# ─── 飞书 Webhook 主入口 ─────────────────────────────────────────────────────
@app.post("/webhook/feishu")
async def webhook(request: Request, background_tasks: BackgroundTasks):
    body = await request.body()
    data = json.loads(body)

    # 1. 处理加密消息
    if "encrypt" in data:
        try:
            data = _decrypt_feishu(data["encrypt"])
        except Exception as e:
            logger.error("消息解密失败: %s", e)
            return Response(status_code=400)

    # 2. URL 验证（飞书首次配置 Webhook 时会发这个）
    if data.get("type") == "url_verification":
        return {"challenge": data["challenge"]}

    # 3. Schema 2.0 事件
    schema = data.get("schema", "")
    header = data.get("header", {})
    event_type = header.get("event_type", "") or data.get("event", {}).get("type", "")
    event_id = header.get("event_id", "") or data.get("header", {}).get("event_id", "")

    logger.info("📨 Webhook 事件 - schema=%s, event_type=%s, event_id=%s", schema, event_type, event_id)
    logger.info("   完整数据: %s", json.dumps(data, ensure_ascii=False)[:500])

    # 去重
    if event_id and _is_duplicate(event_id):
        return {"code": 0}

    event = data.get("event", {})

    # 4. 路由事件
    if event_type == "im.message.receive_v1":
        logger.info("✅ 处理消息事件")
        background_tasks.add_task(_handle_message, event)
    elif event_type == "im.chat.access_event.bot_p2p_chat_entered_v1":
        logger.info("✅ 用户进入机器人对话，发送欢迎消息")
        background_tasks.add_task(_handle_bot_entered, event)
    elif event_type == "card.action.trigger":
        logger.info("✅ 处理卡片按钮事件")
        background_tasks.add_task(_handle_card_action, data)
    else:
        logger.info("⚠️ 收到其他事件类型: %s", event_type)
        logger.info("   完整数据: %s", json.dumps(data, ensure_ascii=False)[:500])

    # 必须在 3 秒内返回 200
    return {"code": 0}


# ─── 用户进入对话 → 主动发送欢迎消息 ──────────────────────────────────────────
async def _handle_bot_entered(event: dict):
    """用户首次进入机器人对话时，主动发送引导消息"""
    logger.info("🔹 bot_entered 事件数据: %s", json.dumps(event, ensure_ascii=False)[:500])

    # 尝试从 event 中获取 chat_id（Schema 2.0 格式）
    chat_id = event.get("chat_id", "")

    # 如果没有 chat_id，尝试用 open_id 发送
    open_id = ""
    if not chat_id:
        operator = event.get("operator_id", {})
        if isinstance(operator, dict):
            open_id = operator.get("open_id", "")
        else:
            open_id = event.get("open_id", "")

    greeting = (
        "您好！我是您的专属产品需求助手 🤖\n\n"
        "请将需要提取分析需求的录音或文字发送给我，"
        "我会自动阅读并输出产品需求反馈分析报告，"
        "并将文件归类到对应客户的文件夹中。\n\n"
        "💡 您可以：\n"
        "• 发送录音文件（m4a/mp3/wav）→ 自动转文字并提取需求\n"
        "• 发送文字内容 → 直接分析需求\n"
        "• 发送「周报」→ 生成本周需求总结"
    )

    try:
        if chat_id:
            feishu.send_text(chat_id, greeting)
            logger.info("✅ 欢迎消息已发送 (chat_id=%s)", chat_id)
        elif open_id:
            feishu.send_text_by_open_id(open_id, greeting)
            logger.info("✅ 欢迎消息已发送 (open_id=%s)", open_id)
        else:
            logger.warning("❌ 无法获取 chat_id 或 open_id: %s", event)
    except Exception as e:
        logger.error("❌ 发送欢迎消息失败: %s", e, exc_info=True)


# ─── 消息处理 ────────────────────────────────────────────────────────────────
async def _handle_message(event: dict):
    """处理用户发送的消息（文件 / 文字）"""
    logger.info("🔹 处理消息事件: %s", json.dumps(event, ensure_ascii=False)[:200])
    msg = event.get("message", {})
    chat_id = msg.get("chat_id", "")
    msg_type = msg.get("message_type", "")
    message_id = msg.get("message_id", "")
    logger.info("  chat_id=%s, msg_type=%s", chat_id, msg_type)

    try:
        content = json.loads(msg.get("content", "{}"))
    except Exception:
        content = {}

    # ── 文件消息 → 录音处理
    if msg_type == "file":
        file_key = content.get("file_key", "")
        filename = content.get("file_name", "audio.m4a")
        if file_key:
            await _process_audio(chat_id, message_id, file_key, filename)
        return

    # ── 文字消息
    if msg_type == "text":
        text = content.get("text", "").strip()

        # 关键词：周报
        if any(kw in text for kw in ["周报", "本周总结", "这周需求", "一周总结"]):
            await _generate_weekly_report(chat_id)
            return

        # Q&A 模式：直接回答问题
        if sessions.is_qa_mode(chat_id):
            await _answer_question(chat_id, text)
            return

        # 关键词：提取需求
        if any(kw in text for kw in ["提取需求", "所有需求", "需求列表"]):
            sess = sessions.get(chat_id)
            if sess.recording_id and sess.transcript:
                await _do_extract(chat_id, sess.recording_id, sess.transcript)
            else:
                feishu.send_text(chat_id, "请先上传一段录音，我会为你提取需求。")
            return

        # 默认：发送引导卡片
        logger.info("📤 发送欢迎卡片 to chat_id=%s", chat_id)
        try:
            result = feishu.send_card(chat_id, cards.card_welcome())
            logger.info("✅ 卡片发送成功，message_id=%s", result)
        except Exception as e:
            logger.error("❌ 卡片发送失败: %s", e, exc_info=True)


# ─── 卡片按钮处理 ────────────────────────────────────────────────────────────
async def _handle_card_action(data: dict):
    """处理用户点击消息卡片按钮"""
    event = data.get("event", {})
    action_value = event.get("action", {}).get("value", {})
    action = action_value.get("action", "")
    recording_id = action_value.get("recording_id", "")
    open_id = event.get("operator", {}).get("open_id", "")

    # 获取 chat_id（卡片动作通过 open_id 识别，需从 context 取 chat_id）
    chat_id = event.get("context", {}).get("open_chat_id", "")
    if not chat_id:
        chat_id = event.get("open_chat_id", "")

    if not chat_id:
        logger.warning("卡片动作未能获取 chat_id: %s", data)
        return

    sess = sessions.get(chat_id)

    if action == "qa_mode":
        transcript = sess.transcript if sess.recording_id == recording_id else ""
        if not transcript:
            feishu.send_text(chat_id, "录音会话已过期，请重新上传录音文件。")
            return
        sessions.set_qa_mode(chat_id, recording_id, transcript)
        feishu.send_card(chat_id, cards.card_qa_mode(recording_id))

    elif action == "extract":
        transcript = sess.transcript if sess.recording_id == recording_id else ""
        if not transcript:
            feishu.send_text(chat_id, "录音会话已过期，请重新上传录音文件。")
            return
        await _do_extract(chat_id, recording_id, transcript)

    elif action == "archive_client":
        transcript = sess.transcript if sess.recording_id == recording_id else ""
        if not transcript:
            feishu.send_text(chat_id, "录音会话已过期，请重新上传录音文件。")
            return
        await _archive_client(chat_id, recording_id, transcript)

    elif action == "exit_qa":
        sessions.exit_qa(chat_id)
        feishu.send_text(chat_id, "已退出问答模式。如需继续，请上传录音或发送问题。")


# ─── 核心功能 ────────────────────────────────────────────────────────────────

async def _process_audio(chat_id: str, message_id: str, file_key: str, filename: str):
    """下载录音 → 转文字 → 保存 → 发送结果卡片"""
    # 发送"处理中"卡片
    card_msg_id = feishu.send_card(chat_id, cards.card_processing(filename))
    recording_id = str(uuid.uuid4())[:8]

    try:
        # 下载文件
        logger.info("开始下载文件 %s", filename)
        audio_bytes = feishu.download_file(message_id, file_key)
        logger.info("文件大小 %.1f MB", len(audio_bytes) / 1024 / 1024)

        # 转文字
        logger.info("开始转文字")
        transcript = ai.transcribe(audio_bytes, filename)
        logger.info("转文字完成，字符数: %d", len(transcript))

        # 保存到多维表格
        table_id = os.environ.get("BITABLE_RECORDING_TABLE_ID", "")
        record_id = ""
        if table_id:
            record_id = feishu.bitable_add_record(table_id, {
                "recording_id": recording_id,
                "文件名": filename,
                "上传时间": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "转文字内容": transcript,
                "状态": "转写完成",
            })

        # 缓存到会话
        sess = sessions.get(chat_id)
        sess.recording_id = recording_id
        sess.transcript = transcript
        sess.mode = "normal"

        # 更新卡片
        result_card = cards.card_transcription_done(filename, transcript, recording_id)
        if card_msg_id:
            feishu.update_card(card_msg_id, result_card)
        else:
            feishu.send_card(chat_id, result_card)

    except Exception as e:
        logger.exception("处理录音失败")
        error_card = cards.card_error(f"处理失败：{str(e)}\n\n请检查：\n• 文件格式是否为 m4a/mp3/wav/mp4\n• 文件大小是否 < 25MB")
        if card_msg_id:
            feishu.update_card(card_msg_id, error_card)
        else:
            feishu.send_card(chat_id, error_card)


async def _do_extract(chat_id: str, recording_id: str, transcript: str):
    """提取需求 → 保存到多维表格 → 发送结果卡片"""
    feishu.send_text(chat_id, "正在提取产品需求，请稍候...")
    try:
        requirements = ai.extract_requirements(transcript)

        # 保存到多维表格
        table_id = os.environ.get("BITABLE_REQUIREMENT_TABLE_ID", "")
        if table_id and requirements:
            for req in requirements:
                feishu.bitable_add_record(table_id, {
                    "关联录音ID": recording_id,
                    "需求描述": req.get("需求描述", ""),
                    "优先级": req.get("优先级", ""),
                    "客户原话": req.get("客户原话", ""),
                    "涉及模块": req.get("涉及模块", ""),
                    "需求类型": req.get("需求类型", ""),
                    "提取时间": datetime.now().strftime("%Y-%m-%d %H:%M"),
                    "待确认": "是" if req.get("待确认") else "否",
                })

        feishu.send_card(chat_id, cards.card_requirements_table(requirements, recording_id))

    except Exception as e:
        logger.exception("需求提取失败")
        feishu.send_card(chat_id, cards.card_error(f"需求提取失败：{str(e)}"))


async def _answer_question(chat_id: str, question: str):
    """Q&A 模式：基于录音回答问题"""
    sess = sessions.get(chat_id)
    if not sess.transcript:
        feishu.send_text(chat_id, "录音会话已过期，请重新上传录音文件。")
        sessions.exit_qa(chat_id)
        return
    try:
        answer = ai.answer_question(question, sess.transcript, sess.qa_history)
        sessions.add_qa_turn(chat_id, question, answer)
        feishu.send_text(chat_id, answer)
    except Exception as e:
        logger.exception("问答失败")
        feishu.send_text(chat_id, f"回答失败：{str(e)}")


async def _archive_client(chat_id: str, recording_id: str, transcript: str):
    """识别客户 → 在云盘创建文件夹"""
    feishu.send_text(chat_id, "正在识别客户信息...")
    try:
        client_name = ai.detect_client(transcript)
        if not client_name:
            feishu.send_text(chat_id, "未能从录音中识别出客户名称，请手动告诉我客户名称。")
            return

        root_token = os.environ.get("DRIVE_ROOT_FOLDER_TOKEN", "")
        folder_token = ""
        folder_url = ""
        if root_token:
            folder_token = feishu.drive_find_or_create_folder(client_name, root_token)
            if folder_token:
                folder_url = f"https://feishu.cn/drive/folder/{folder_token}"

        feishu.send_card(chat_id, cards.card_client_archived(client_name, folder_url))

        # 更新多维表格中的客户名称
        table_id = os.environ.get("BITABLE_RECORDING_TABLE_ID", "")
        if table_id:
            records = feishu.bitable_list_records(table_id)
            for r in records:
                if r.get("recording_id") == recording_id:
                    feishu.bitable_update_record(table_id, r["record_id"], {"识别客户": client_name})
                    break

    except Exception as e:
        logger.exception("客户归档失败")
        feishu.send_card(chat_id, cards.card_error(f"客户识别失败：{str(e)}"))


async def _generate_weekly_report(chat_id: str):
    """生成本周需求周报"""
    feishu.send_text(chat_id, "正在生成本周需求总结...")
    try:
        # 查询 ±3 天范围的需求
        table_id = os.environ.get("BITABLE_REQUIREMENT_TABLE_ID", "")
        requirements = []
        if table_id:
            all_records = feishu.bitable_list_records(table_id)
            now = datetime.now()
            for r in all_records:
                t_str = r.get("提取时间", "")
                if t_str:
                    try:
                        t = datetime.strptime(t_str, "%Y-%m-%d %H:%M")
                        if abs((t - now).days) <= 3:
                            requirements.append(r)
                    except Exception:
                        requirements.append(r)  # 无法解析时间则包含

        # 生成周报文本
        summary = ai.generate_weekly_report(requirements)

        # 创建飞书文档
        doc_url = ""
        folder_token = os.environ.get("DRIVE_ROOT_FOLDER_TOKEN", "")
        week_title = f"产品需求周报 {datetime.now().strftime('%Y-W%V')}"
        doc_id, doc_url = feishu.doc_create(week_title, folder_token)
        if doc_id:
            feishu.doc_append_markdown(doc_id, summary)

        feishu.send_card(chat_id, cards.card_weekly_report(summary, doc_url))

    except Exception as e:
        logger.exception("周报生成失败")
        feishu.send_card(chat_id, cards.card_error(f"周报生成失败：{str(e)}"))
