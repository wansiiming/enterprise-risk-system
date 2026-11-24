# -*- coding: utf-8 -*-
"""本地 NLP 文本风险识别（项目 17）：调用 Docker 化的 Flask + jieba 微服务，
服务不可用时自动降级为同口径的本地关键词规则，保证页面可用。

环境变量：NLP_SERVICE_URL，默认 http://127.0.0.1:5000
"""
import os
import re

import requests

NLP_SERVICE_URL = os.environ.get("NLP_SERVICE_URL", "http://127.0.0.1:5001").rstrip("/")

# 与 nlp_service/app.py 保持一致的规则词典
RISK_WORDS = {
    "司法": ["起诉", "判决", "执行", "失信", "仲裁", "法院"],
    "经营": ["停业", "亏损", "欠薪", "裁员", "破产", "异常"],
    "监管": ["处罚", "罚款", "整改", "约谈", "违规", "抽查"],
    "关联": ["担保", "关联方", "股权冻结", "质押", "实际控制人"],
}

# 否定表达：关键词前 8 个字内出现否定词即视为“否认风险”，不计入命中
NEGATIONS = ("未发现", "未查到", "未查出", "未出现", "未涉及", "未受到", "未发生",
             "未检出", "未见", "没有", "不存在", "免于", "不予", "无")
WU_EXCEPTIONS = ("无证", "无照", "无资", "无效", "无偿")
# 否定只在同一分句内生效；顿号不切分，保证“未发现诉讼、处罚或欠薪”整体被否定
PUNCT_RE = re.compile(r"[，。；！？,.;!?\s]")
NEG_WINDOW = 16
NEG_MAX_GAP = 12


def _negation_before(text, pos):
    """判断 pos 处的关键词是否被否定，返回否定词或空串（与微服务同口径）。"""
    clause = PUNCT_RE.split(text[max(0, pos - NEG_WINDOW):pos])[-1]
    for word in NEGATIONS:
        idx = clause.rfind(word)
        if idx < 0 or len(clause) - (idx + len(word)) > NEG_MAX_GAP:
            continue
        if word == "无" and clause[idx:idx + 2] in WU_EXCEPTIONS:
            continue
        return word
    return ""


def service_status(timeout=2):
    """健康检查：返回 {'online': bool, 'detail': str}。"""
    try:
        resp = requests.get(f"{NLP_SERVICE_URL}/health", timeout=timeout)
        resp.raise_for_status()
        return {"online": True, "detail": resp.json(), "url": NLP_SERVICE_URL}
    except Exception as exc:
        return {"online": False, "detail": f"{type(exc).__name__}: {exc}"[:160],
                "url": NLP_SERVICE_URL}


def local_analyze(text):
    """本地降级规则：关键词命中（排除否定表达）+ 标签汇总 + 0~1 风险分值。"""
    clean = re.sub(r"\s+", "", text or "")
    labels, hits, negated = [], [], []
    for label, keywords in RISK_WORDS.items():
        for keyword in keywords:
            start = 0
            while True:
                pos = clean.find(keyword, start)
                if pos < 0:
                    break
                negation = _negation_before(clean, pos)
                if negation:
                    negated.append({"label": label, "word": keyword, "negation": negation,
                                    "context": clean[max(0, pos - 8):pos + len(keyword) + 2]})
                elif keyword not in hits:
                    hits.append(keyword)
                start = pos + len(keyword)
    for label, keywords in RISK_WORDS.items():
        if any(k in hits for k in keywords):
            labels.append(label)
    return {"labels": labels, "keywords": sorted(hits), "negated": negated,
            "score": round(min(len(hits) / 6, 1.0), 2)}


def analyze_text(text):
    """优先调用本地 NLP 微服务，失败时降级为本地规则分析。"""
    clean = (text or "").strip()
    if not clean:
        return {"code": 400, "message": "请输入待识别的企业舆情文本。", "source": "none"}

    try:
        resp = requests.post(f"{NLP_SERVICE_URL}/analyze", json={"text": clean},
                             timeout=(2, 10))
        resp.raise_for_status()
        body = resp.json()
        if body.get("code") == 0:
            data = body.get("data", {})
            return {
                "code": 0,
                "source": "service",
                "labels": data.get("labels", []),
                "keywords": data.get("keywords", []),
                "negated": data.get("negated", []),
                "score": data.get("score", 0),
            }
    except Exception as exc:
        local = local_analyze(clean)
        return {
            "code": 0,
            "source": "local",
            "labels": local["labels"],
            "keywords": local["keywords"],
            "negated": local["negated"],
            "score": local["score"],
            "fallback_reason": f"{type(exc).__name__}: {exc}"[:160],
        }

    return {"code": -1, "message": "NLP 服务返回格式异常", "source": "none"}
