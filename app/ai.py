"""
AI 服务封装
- 转文字：通义 DashScope（qwen-audio-turbo）
- 需求提取 / Q&A / 周报：DeepSeek API（OpenAI 兼容格式）
"""
import base64
import json
import os
import logging
import httpx

from . import config

logger = logging.getLogger(__name__)

DEEPSEEK_URL = "https://api.deepseek.com/chat/completions"
DASHSCOPE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"


# ─── 工具函数 ────────────────────────────────────────────────────────────────

def _deepseek(system: str, user: str, temperature: float = 0.3) -> str:
    """调用 DeepSeek，返回回复文本"""
    api_key = os.environ.get("DEEPSEEK_API_KEY", "")
    if not api_key:
        raise RuntimeError("DEEPSEEK_API_KEY 未配置")
    resp = httpx.post(
        DEEPSEEK_URL,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": "deepseek-chat",
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": temperature,
        },
        timeout=60,
    )
    data = resp.json()
    if "error" in data:
        raise RuntimeError(f"DeepSeek API 错误: {data['error']}")
    return data["choices"][0]["message"]["content"].strip()


def _deepseek_multi(messages: list, temperature: float = 0.3) -> str:
    """调用 DeepSeek，支持多轮对话"""
    api_key = os.environ.get("DEEPSEEK_API_KEY", "")
    if not api_key:
        raise RuntimeError("DEEPSEEK_API_KEY 未配置")
    resp = httpx.post(
        DEEPSEEK_URL,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={"model": "deepseek-chat", "messages": messages, "temperature": temperature},
        timeout=60,
    )
    data = resp.json()
    if "error" in data:
        raise RuntimeError(f"DeepSeek API 错误: {data['error']}")
    return data["choices"][0]["message"]["content"].strip()


# ─── 录音转文字 ───────────────────────────────────────────────────────────────

def transcribe(audio_bytes: bytes, filename: str = "audio.m4a") -> str:
    """
    将音频文件转为文字（使用通义 qwen-audio-turbo）
    支持 m4a / mp3 / wav / mp4，文件大小建议 < 25MB
    """
    api_key = os.environ.get("DASHSCOPE_API_KEY", "")
    if not api_key:
        raise RuntimeError("DASHSCOPE_API_KEY 未配置")

    # 判断 MIME 类型
    ext = filename.rsplit(".", 1)[-1].lower()
    mime_map = {"m4a": "audio/mp4", "mp3": "audio/mpeg", "wav": "audio/wav",
                "mp4": "audio/mp4", "aac": "audio/aac", "ogg": "audio/ogg"}
    mime = mime_map.get(ext, "audio/mpeg")

    # base64 编码
    b64 = base64.b64encode(audio_bytes).decode()
    audio_url = f"data:{mime};base64,{b64}"

    resp = httpx.post(
        DASHSCOPE_URL,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": "qwen-audio-turbo",
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "audio_url", "audio_url": {"url": audio_url}},
                        {"type": "text", "text": "请将这段录音完整转写为文字，保留所有内容，不要总结或省略。只输出转写文字，不要加任何说明。"},
                    ],
                }
            ],
        },
        timeout=300,  # 转写可能需要较长时间
    )
    data = resp.json()
    if "error" in data:
        raise RuntimeError(f"转写失败: {data['error']}")
    return data["choices"][0]["message"]["content"].strip()


# ─── 需求提取 ────────────────────────────────────────────────────────────────

def extract_requirements(transcription: str) -> list:
    """
    从转文字内容中提取有效产品需求
    返回需求字典列表
    """
    prompt = config.build_extraction_prompt(transcription)
    result = _deepseek(
        system="你是一名专业的产品需求分析师，严格按照用户要求提取需求，只返回 JSON。",
        user=prompt,
        temperature=0.1,
    )

    # 清理可能的 markdown 代码块
    result = result.strip()
    if result.startswith("```"):
        lines = result.split("\n")
        result = "\n".join(lines[1:-1])

    try:
        items = json.loads(result)
        return items if isinstance(items, list) else []
    except json.JSONDecodeError:
        logger.error("需求提取 JSON 解析失败: %s", result[:200])
        return []


# ─── 录音问答（Q&A 模式）────────────────────────────────────────────────────

def answer_question(question: str, transcription: str, history: list) -> str:
    """
    基于录音转文字回答用户提问
    history: 历史对话 [{"role": "user/assistant", "content": "..."}]
    """
    system = config.load_prompt("qa_prompt", {"transcription": transcription})
    messages = [{"role": "system", "content": system}] + history + [
        {"role": "user", "content": question}
    ]
    return _deepseek_multi(messages, temperature=0.5)


# ─── 客户识别 ────────────────────────────────────────────────────────────────

def detect_client(transcription: str) -> str:
    """
    从对话内容中识别客户公司名称
    返回客户名称，无法识别时返回空字符串
    """
    prompt = config.build_client_detect_prompt(transcription)
    result = _deepseek(
        system="你是一名销售数据分析师，从通话记录中识别客户信息，只输出 JSON。",
        user=prompt,
        temperature=0.1,
    )
    result = result.strip()
    if result.startswith("```"):
        lines = result.split("\n")
        result = "\n".join(lines[1:-1])
    try:
        data = json.loads(result)
        return data.get("client_name", "")
    except json.JSONDecodeError:
        return ""


# ─── 周报生成 ────────────────────────────────────────────────────────────────

def generate_weekly_report(requirements: list) -> str:
    """
    基于需求列表生成周报文本
    requirements: bitable 记录列表
    """
    if not requirements:
        return "本周暂无已提取的产品需求记录。"

    # 格式化需求为文本
    lines = []
    for i, r in enumerate(requirements, 1):
        lines.append(f"{i}. 客户：{r.get('客户名称', '未知')} | 需求：{r.get('需求描述', '')} | 优先级：{r.get('优先级', '')} | 模块：{r.get('涉及模块', '')}")
    requirements_text = "\n".join(lines)

    prompt = config.build_weekly_summary_prompt(requirements_text)
    return _deepseek(
        system="你是产品经理助手，根据需求列表生成结构清晰的周报。",
        user=prompt,
        temperature=0.4,
    )
