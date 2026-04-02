"""
会话状态管理（内存存储）
跟踪每个用户当前处于什么模式（普通 / Q&A）
服务重启后会话清空，这对 Phase 1 是可接受的
"""
from dataclasses import dataclass, field


@dataclass
class Session:
    mode: str = "normal"           # "normal" 或 "qa"
    recording_id: str = ""         # 当前关联的录音 ID
    transcript: str = ""           # 缓存的转文字内容（避免重复查询）
    qa_history: list = field(default_factory=list)  # Q&A 历史 [{"role":..., "content":...}]


# chat_id → Session
_store: dict = {}


def get(chat_id: str) -> Session:
    if chat_id not in _store:
        _store[chat_id] = Session()
    return _store[chat_id]


def set_qa_mode(chat_id: str, recording_id: str, transcript: str):
    s = get(chat_id)
    s.mode = "qa"
    s.recording_id = recording_id
    s.transcript = transcript
    s.qa_history = []


def add_qa_turn(chat_id: str, question: str, answer: str):
    s = get(chat_id)
    s.qa_history.append({"role": "user", "content": question})
    s.qa_history.append({"role": "assistant", "content": answer})
    # 最多保留最近 20 轮（40 条消息）
    if len(s.qa_history) > 40:
        s.qa_history = s.qa_history[-40:]


def exit_qa(chat_id: str):
    s = get(chat_id)
    s.mode = "normal"
    s.qa_history = []


def is_qa_mode(chat_id: str) -> bool:
    return get(chat_id).mode == "qa"
