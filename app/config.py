"""
配置加载器
读取 config/ 目录下的 YAML 标准和提示词模板
修改 config/ 文件后重启服务即可生效，无需改代码
"""
import os
import yaml
from pathlib import Path

BASE = Path(__file__).parent.parent / "config"


def load_criteria() -> dict:
    """加载有效需求判断标准"""
    path = BASE / "criteria" / "valid_requirements.yaml"
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_prompt(name: str, variables: dict = None) -> str:
    """
    加载提示词模板并替换变量
    name: 文件名（不含 .txt），如 'extraction_prompt'
    variables: 要替换的变量字典
    """
    path = BASE / "prompts" / f"{name}.txt"
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if variables:
        for key, value in variables.items():
            text = text.replace("{" + key + "}", str(value))
    return text


def build_extraction_prompt(transcription: str) -> str:
    """构建需求提取提示词"""
    criteria = load_criteria()

    fields_text = "\n".join(
        f'- {f["name"]}：{f["description"]}' for f in criteria.get("output_fields", [])
    )
    exclude_text = "、".join(criteria.get("exclude_topics", []))
    context_note = criteria.get("context_note", "")

    return load_prompt("extraction_prompt", {
        "context_note": context_note,
        "exclude_topics": exclude_text,
        "output_fields": fields_text,
        "transcription": transcription,
    })


def build_qa_prompt(question: str, transcription: str) -> str:
    """构建 Q&A 提示词"""
    return load_prompt("qa_prompt", {
        "question": question,
        "transcription": transcription,
    })


def build_client_detect_prompt(transcription: str) -> str:
    """构建客户识别提示词"""
    return load_prompt("client_detect_prompt", {
        "transcription": transcription,
    })


def build_weekly_summary_prompt(requirements_text: str) -> str:
    """构建周报提示词"""
    return load_prompt("weekly_summary_prompt", {
        "requirements": requirements_text,
    })
