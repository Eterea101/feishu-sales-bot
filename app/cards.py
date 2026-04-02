"""
飞书消息卡片构建器
所有卡片 JSON 模板在此统一管理
"""


def card_processing(filename: str) -> dict:
    """收到录音，处理中"""
    return {
        "config": {"wide_screen_mode": True},
        "header": {
            "title": {"tag": "plain_text", "content": "🎙️ 正在处理录音"},
            "template": "blue",
        },
        "elements": [
            {"tag": "div", "text": {"tag": "lark_md",
                "content": f"已收到录音：**{filename}**\n\n正在转文字，请稍候（约 1-3 分钟）..."}},
        ],
    }


def card_transcription_done(filename: str, transcript_preview: str, recording_id: str) -> dict:
    """转文字完成，提供操作按钮"""
    # 预览前 200 字
    preview = transcript_preview[:200] + ("..." if len(transcript_preview) > 200 else "")
    return {
        "config": {"wide_screen_mode": True},
        "header": {
            "title": {"tag": "plain_text", "content": "✅ 转文字完成"},
            "template": "green",
        },
        "elements": [
            {"tag": "div", "text": {"tag": "lark_md", "content": f"**文件：** {filename}"}},
            {"tag": "div", "text": {"tag": "lark_md",
                "content": f"**转文字预览：**\n{preview}"}},
            {"tag": "hr"},
            {"tag": "div", "text": {"tag": "lark_md", "content": "请选择下一步操作："}},
            {
                "tag": "action",
                "actions": [
                    {
                        "tag": "button",
                        "text": {"tag": "plain_text", "content": "📋 提取产品需求"},
                        "type": "primary",
                        "value": {"action": "extract", "recording_id": recording_id},
                    },
                    {
                        "tag": "button",
                        "text": {"tag": "plain_text", "content": "💬 对这段录音提问"},
                        "type": "default",
                        "value": {"action": "qa_mode", "recording_id": recording_id},
                    },
                    {
                        "tag": "button",
                        "text": {"tag": "plain_text", "content": "📁 识别并归档客户"},
                        "type": "default",
                        "value": {"action": "archive_client", "recording_id": recording_id},
                    },
                ],
            },
        ],
    }


def card_qa_mode(recording_id: str) -> dict:
    """进入问答模式"""
    return {
        "config": {"wide_screen_mode": True},
        "header": {
            "title": {"tag": "plain_text", "content": "💬 问答模式"},
            "template": "purple",
        },
        "elements": [
            {"tag": "div", "text": {"tag": "lark_md",
                "content": "已进入**问答模式**，直接发送你的问题，我会基于这段录音回答。\n\n**示例问题：**\n• 客户有没有提到前端界面的问题？\n• 这次通话中客户最关心什么功能？\n• 客户对我们产品有什么不满？"}},
            {"tag": "hr"},
            {
                "tag": "action",
                "actions": [
                    {
                        "tag": "button",
                        "text": {"tag": "plain_text", "content": "📋 提取所有需求"},
                        "type": "primary",
                        "value": {"action": "extract", "recording_id": recording_id},
                    },
                    {
                        "tag": "button",
                        "text": {"tag": "plain_text", "content": "❌ 退出问答模式"},
                        "type": "danger",
                        "value": {"action": "exit_qa", "recording_id": recording_id},
                    },
                ],
            },
        ],
    }


def card_requirements_table(requirements: list, recording_id: str) -> dict:
    """需求提取结果"""
    if not requirements:
        return {
            "config": {"wide_screen_mode": True},
            "header": {
                "title": {"tag": "plain_text", "content": "📋 需求提取结果"},
                "template": "yellow",
            },
            "elements": [
                {"tag": "div", "text": {"tag": "lark_md",
                    "content": "未在这段录音中发现符合标准的产品需求。\n\n如需调整判断标准，修改 `config/criteria/valid_requirements.yaml` 文件。"}},
            ],
        }

    rows = []
    for i, req in enumerate(requirements, 1):
        flag = " ⚠️待确认" if req.get("待确认") else ""
        rows.append(
            f"**{i}.** {req.get('需求描述', '')}{flag}\n"
            f"   优先级：{req.get('优先级', '-')} | 模块：{req.get('涉及模块', '-')} | 类型：{req.get('需求类型', '-')}\n"
            f"   > {req.get('客户原话', '')}"
        )

    content = "\n\n".join(rows)
    return {
        "config": {"wide_screen_mode": True},
        "header": {
            "title": {"tag": "plain_text", "content": f"📋 发现 {len(requirements)} 条产品需求"},
            "template": "green",
        },
        "elements": [
            {"tag": "div", "text": {"tag": "lark_md", "content": content}},
            {"tag": "hr"},
            {
                "tag": "action",
                "actions": [
                    {
                        "tag": "button",
                        "text": {"tag": "plain_text", "content": "💬 继续提问"},
                        "type": "default",
                        "value": {"action": "qa_mode", "recording_id": recording_id},
                    },
                    {
                        "tag": "button",
                        "text": {"tag": "plain_text", "content": "📁 归档到客户文件夹"},
                        "type": "primary",
                        "value": {"action": "archive_client", "recording_id": recording_id},
                    },
                ],
            },
        ],
    }


def card_client_archived(client_name: str, folder_url: str) -> dict:
    """客户归档完成"""
    return {
        "config": {"wide_screen_mode": True},
        "header": {
            "title": {"tag": "plain_text", "content": "📁 归档完成"},
            "template": "green",
        },
        "elements": [
            {"tag": "div", "text": {"tag": "lark_md",
                "content": f"已归档到客户：**{client_name}**\n\n[查看客户文件夹]({folder_url})"}},
        ],
    }


def card_weekly_report(summary: str, doc_url: str = "") -> dict:
    """周报卡片"""
    elements = [
        {"tag": "div", "text": {"tag": "lark_md", "content": summary[:1000]}},
    ]
    if doc_url:
        elements.append({"tag": "hr"})
        elements.append({"tag": "div", "text": {"tag": "lark_md",
            "content": f"[📄 查看完整周报文档]({doc_url})"}})
    return {
        "config": {"wide_screen_mode": True},
        "header": {
            "title": {"tag": "plain_text", "content": "📊 本周产品需求总结"},
            "template": "blue",
        },
        "elements": elements,
    }


def card_error(message: str) -> dict:
    """错误提示卡片"""
    return {
        "config": {"wide_screen_mode": True},
        "header": {
            "title": {"tag": "plain_text", "content": "❌ 出错了"},
            "template": "red",
        },
        "elements": [
            {"tag": "div", "text": {"tag": "lark_md", "content": message}},
        ],
    }


def card_welcome() -> dict:
    """欢迎/引导卡片"""
    return {
        "config": {"wide_screen_mode": True},
        "header": {
            "title": {"tag": "plain_text", "content": "👋 产品需求识别助手"},
            "template": "blue",
        },
        "elements": [
            {"tag": "div", "text": {"tag": "lark_md",
                "content": "我可以帮你：\n\n"
                           "🎙️ **上传录音** → 自动转文字，提取产品需求\n"
                           "💬 **对录音提问** → \"客户有没有提到前端问题？\"\n"
                           "📁 **批量归档** → 自动识别客户，整理到文件夹\n"
                           "📊 **生成周报** → 发送「周报」即可\n\n"
                           "**开始：直接上传一个录音文件试试！**"}},
        ],
    }
