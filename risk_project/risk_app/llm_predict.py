# -*- coding: utf-8 -*-
"""大模型风险评估（项目 16）：提示词构造、API 调用、结果解析、失败降级。

调用任意兼容 OpenAI Chat Completions 协议的开源大模型服务，
默认指向本地 Ollama（http://127.0.0.1:11434/v1，模型 qwen2.5:7b）。
未部署大模型或调用超时（30 秒）时，自动降级为基于评分规则的本地分析，
保证页面始终有结果输出。可用环境变量配置：

    LLM_API_BASE  http://127.0.0.1:11434/v1
    LLM_API_KEY   （本地 Ollama 可留空）
    LLM_MODEL     qwen2.5:7b
    LLM_TIMEOUT   30
"""
import json
import os
import re
from pathlib import Path

import requests

from .risk_calc import (DIMENSIONS, RISK_LEVEL_LABEL, build_advice, calc_risk,
                        risk_row_to_dict)

# 配置文件优先于代码默认值，环境变量优先级最高
CONFIG_FILE = Path(__file__).resolve().parent.parent / "llm_config.json"


def _load_config():
    """读取项目根目录 llm_config.json（可选），格式：
    {"base_url": "...", "api_key": "...", "model": "...", "timeout": 30}
    """
    if not CONFIG_FILE.exists():
        return {}
    try:
        return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {}


_CONFIG = _load_config()
_LOCAL_CFG = _CONFIG.get("local") or {}

# 两套模型服务：云端（DeepSeek 等）与本地（Ollama），均走 OpenAI 兼容协议
PROVIDERS = {
    "cloud": {
        "base_url": (os.environ.get("LLM_API_BASE") or _CONFIG.get("base_url")
                     or "https://api.deepseek.com/v1").rstrip("/"),
        "api_key": os.environ.get("LLM_API_KEY") or _CONFIG.get("api_key") or "",
        "model": os.environ.get("LLM_MODEL") or _CONFIG.get("model") or "deepseek-chat",
        "timeout": float(os.environ.get("LLM_TIMEOUT") or _CONFIG.get("timeout") or 30),
    },
    "local": {
        "base_url": (os.environ.get("LOCAL_LLM_API_BASE")
                     or _LOCAL_CFG.get("base_url")
                     or "http://127.0.0.1:11434/v1").rstrip("/"),
        "api_key": os.environ.get("LOCAL_LLM_API_KEY") or _LOCAL_CFG.get("api_key") or "ollama",
        "model": os.environ.get("LOCAL_LLM_MODEL") or _LOCAL_CFG.get("model") or "qwen2.5:0.5b",
        "timeout": float(os.environ.get("LOCAL_LLM_TIMEOUT") or _LOCAL_CFG.get("timeout") or 120),
    },
}
# 兼容旧调用：默认云端
LLM_API_BASE = PROVIDERS["cloud"]["base_url"]
LLM_API_KEY = PROVIDERS["cloud"]["api_key"]
LLM_MODEL = PROVIDERS["cloud"]["model"]
LLM_TIMEOUT = PROVIDERS["cloud"]["timeout"]


def build_prompt(enterprise, risk):
    """把企业工商信息与 12 项风险指标封装成中文提示词。"""
    ent = enterprise
    name = (getattr(ent, "firm_name", None) or getattr(risk, "name", "") or "未知企业")
    status = getattr(ent, "status_text", "—") if ent else "—"
    capital = getattr(ent, "reg_cap", None) if ent else getattr(risk, "zhuce_money", None)
    risk_data = risk_row_to_dict(risk)
    calc = calc_risk(risk_data)

    indicator_lines = []
    for key, (label, fields) in DIMENSIONS.items():
        vals = "、".join(str(int(risk_data[f] or 0)) for f in fields)
        indicator_lines.append(f"- {label}维度（近1/2/3年）：{vals}（该维度得分 {calc[key]:.1f}/25）")

    return (
        "你是一名企业风控分析师。请依据下列企业信息与近三年司法、经营数据，"
        "输出一份简洁的中文风险评估。\n"
        f"企业名称：{name}\n"
        f"经营状态：{status}\n"
        f"注册资本：{capital if capital is not None else '未披露'}\n"
        f"系统评分：综合 {calc['total']:.2f}/100，等级 {RISK_LEVEL_LABEL[calc['level']]}，"
        f"主要失分维度 {min(DIMENSIONS, key=lambda k: calc[k])}\n"
        + "\n".join(indicator_lines) + "\n\n"
        "要求：只输出 JSON，不要额外解释。格式：\n"
        '{"summary": "80字以内风险概述", "level": "low/medium/high", '
        '"suggestions": ["建议1", "建议2", "建议3"]}'
    )


def call_llm(prompt, provider="cloud"):
    """调用大模型接口，返回纯文本；连接或超时错误向上抛出由上层降级。"""
    cfg = PROVIDERS.get(provider, PROVIDERS["cloud"])
    headers = {"Content-Type": "application/json"}
    if cfg["api_key"]:
        headers["Authorization"] = f"Bearer {cfg['api_key']}"
    payload = {
        "model": cfg["model"],
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.3,
        "stream": False,
    }
    resp = requests.post(f"{cfg['base_url']}/chat/completions", json=payload,
                         headers=headers, timeout=(5, cfg["timeout"]))
    resp.raise_for_status()
    data = resp.json()
    return data["choices"][0]["message"]["content"]


def parse_llm_result(text):
    """解析模型返回内容：优先提取 JSON，失败则按纯文本处理。"""
    text = (text or "").strip()
    match = re.search(r"\{[\s\S]*\}", text)
    if match:
        try:
            data = json.loads(match.group(0))
            suggestions = data.get("suggestions") or []
            if isinstance(suggestions, str):
                suggestions = [suggestions]
            return {
                "summary": str(data.get("summary") or text)[:500],
                "level": str(data.get("level") or "").lower(),
                "suggestions": [str(s)[:200] for s in suggestions][:5],
            }
        except (ValueError, TypeError):
            pass
    lines = [line.strip(" -•\t") for line in text.splitlines() if line.strip()]
    return {"summary": lines[0][:500] if lines else text[:500],
            "level": "", "suggestions": lines[1:4]}


def rule_based_predict(enterprise, risk):
    """本地降级分析：完全基于四维评分与指标数据，不依赖外部服务。"""
    data = risk_row_to_dict(risk)
    calc = calc_risk(data)
    name = (getattr(enterprise, "firm_name", None) or getattr(risk, "name", "") or "该企业")
    weakest = min(DIMENSIONS, key=lambda k: calc[k])
    weak_label = DIMENSIONS[weakest][0]

    summary = (
        f"{name}综合风险得分 {calc['total']:.2f}/100，判定为"
        f"{RISK_LEVEL_LABEL[calc['level']]}。四维得分中{weak_label}维度最低"
        f"（{calc[weakest]:.1f}/25），近三年相关记录较集中，是主要风险来源。"
    )
    return {
        "summary": summary,
        "level": calc["level"],
        "suggestions": build_advice(calc),
        "scores": {k: round(calc[k], 2) for k in DIMENSIONS},
        "total": calc["total"],
    }


def predict_risk(enterprise, risk, provider="cloud"):
    """对外入口：先尝试指定模型（cloud/local），异常或超时降级为本地规则分析。"""
    cfg = PROVIDERS.get(provider, PROVIDERS["cloud"])
    result = rule_based_predict(enterprise, risk)
    result["provider"] = provider if provider in PROVIDERS else "cloud"
    try:
        raw = call_llm(build_prompt(enterprise, risk), provider=result["provider"])
        parsed = parse_llm_result(raw)
        if parsed["summary"]:
            result["summary"] = parsed["summary"]
            if parsed["suggestions"]:
                result["suggestions"] = parsed["suggestions"]
            result["source"] = "llm" if result["provider"] == "cloud" else "local_llm"
            result["model"] = cfg["model"]
            return result
    except Exception as exc:  # 连接失败、超时、鉴权失败等统一降级
        result["fallback_reason"] = f"{type(exc).__name__}: {exc}"[:200]
    result["source"] = "local"
    result["model"] = "本地规则引擎"
    return result


# ------------------------------------------------------- 多公司对比评价（指标对比页）
def build_compare_prompt(rows):
    """把多家企业的四维评分压缩成提示词。rows 元素：
    {name, total, dims: {financial, operation, legal, relation}, level_text}
    """
    lines = []
    for i, r in enumerate(rows, 1):
        d = r["dims"]
        lines.append(
            "%d. %s｜综合 %.1f 分｜财务 %.0f/经营 %.0f/法律 %.0f/关联 %.0f｜%s"
            % (i, r["name"][:40], r["total"], d["financial"], d["operation"],
               d["legal"], d["relation"], r["level_text"]))
    return (
        "你是一名企业风控分析师。下面是 %d 家企业的四维风险评分"
        "（每维满分 25，综合满分 100，分数越低风险越高）。\n" % len(rows)
        + "\n".join(lines) +
        "\n请完成：1) 用 120 字总结这批企业的整体风险特征；"
        "2) 列出最需要关注的 3 家企业及原因；3) 给出 3 条组合管理建议。\n"
        "只输出 JSON，不要额外解释。格式：\n"
        '{"summary": "整体总结", "focus": ["企业名：原因", "企业名：原因", "企业名：原因"], '
        '"suggestions": ["建议1", "建议2", "建议3"]}'
    )


def rule_based_compare(rows):
    """AI 不可用时的降级评价：按得分与四维均值给出组合结论。"""
    if not rows:
        return {"summary": "未选择企业。", "focus": [], "suggestions": [],
                "provider": "cloud", "source": "local", "model": "本地规则引擎"}
    total = sum(r["total"] for r in rows)
    avg = total / len(rows)
    high = sum(1 for r in rows if r["level_text"] == "高风险")
    dim_avg = {k: sum(r["dims"][k] for r in rows) / len(rows) for k in DIMENSIONS}
    weakest = min(dim_avg, key=dim_avg.get)
    weakest_label = DIMENSIONS[weakest][0]
    worst = sorted(rows, key=lambda r: r["total"])[:3]

    summary = (
        "本次共对比 %d 家企业，平均综合得分 %.1f 分，其中高风险 %d 家。"
        "四维平均分最低的是%s维度（%.1f/25），说明该批企业的%s风险相对集中。"
        % (len(rows), avg, high, weakest_label, dim_avg[weakest], weakest_label))
    focus = ["%s：综合 %.1f 分，%s" % (r["name"][:30], r["total"],
                                     r["level_text"]) for r in worst]
    suggestions = [
        "优先对得分最低的 3 家企业开展专项核查，核实诉讼、被执行与行政处罚记录。",
        "针对%s维度得分偏低的企业，补充合同履约与合规审查材料。" % weakest_label,
        "建议按季度复评本批企业，得分下降超过 5 分时触发人工复核。",
    ]
    return {"summary": summary, "focus": focus, "suggestions": suggestions,
            "provider": "cloud", "source": "local", "model": "本地规则引擎"}


def parse_compare_result(text):
    """解析对比评价的 JSON；解析失败时按纯文本兜底。"""
    text = (text or "").strip()
    match = re.search(r"\{[\s\S]*\}", text)
    if match:
        try:
            data = json.loads(match.group(0))
            focus = data.get("focus") or []
            suggestions = data.get("suggestions") or []
            if isinstance(focus, str):
                focus = [focus]
            if isinstance(suggestions, str):
                suggestions = [suggestions]
            return {
                "summary": str(data.get("summary") or text)[:600],
                "focus": [str(x)[:200] for x in focus][:5],
                "suggestions": [str(x)[:200] for x in suggestions][:5],
            }
        except (ValueError, TypeError):
            pass
    lines = [line.strip(" -•\t") for line in text.splitlines() if line.strip()]
    return {"summary": lines[0][:600] if lines else text[:600],
            "focus": [], "suggestions": lines[1:5]}


def compare_companies(rows, provider="cloud"):
    """多公司对比评价：先调用大模型，失败降级为本地规则总结。"""
    cfg = PROVIDERS.get(provider, PROVIDERS["cloud"])
    result = rule_based_compare(rows)
    result["provider"] = provider if provider in PROVIDERS else "cloud"
    try:
        raw = call_llm(build_compare_prompt(rows), provider=result["provider"])
        parsed = parse_compare_result(raw)
        if parsed["summary"]:
            result.update(parsed)
            result["source"] = "llm" if result["provider"] == "cloud" else "local_llm"
            result["model"] = cfg["model"]
    except Exception as exc:
        result["fallback_reason"] = f"{type(exc).__name__}: {exc}"[:200]
    return result
