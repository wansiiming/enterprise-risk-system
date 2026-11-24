# -*- coding: utf-8 -*-
"""本地 NLP 微服务：企业舆情文本 → 风险标签（Flask + jieba）。

接口：
    GET  /health   健康检查
    POST /analyze  {"text": "..."} → {"code": 0, "data": {"labels": [...], "keywords": [...], "score": 0.0}}

部署：docker build -t risk-nlp . && docker run -d -p 5001:5001 risk-nlp
说明：端口默认 5001（可用环境变量 PORT 覆盖）。5000 留给课程作业工程自带的
      同名微服务，两个服务可同时运行，避免端口冲突。
"""
import os
import re

import jieba
from flask import Flask, jsonify, request

app = Flask(__name__)

# 轻量规则词典：真实项目可替换为微调后的文本分类模型
RISK_WORDS = {
    "司法": ["起诉", "判决", "执行", "失信", "仲裁", "法院"],
    "经营": ["停业", "亏损", "欠薪", "裁员", "破产", "异常"],
    "监管": ["处罚", "罚款", "整改", "约谈", "违规", "抽查"],
    "关联": ["担保", "关联方", "股权冻结", "质押", "实际控制人"],
}

# 否定表达：命中关键词前 8 个字内出现这些词，则视为“否认风险”，不计入风险命中
NEGATIONS = ("未发现", "未查到", "未查出", "未出现", "未涉及", "未受到", "未发生",
             "未检出", "未见", "没有", "不存在", "免于", "不予", "无")
# 含“无”但并非否定的固定搭配，避免“无证经营”被误判为正常
WU_EXCEPTIONS = ("无证", "无照", "无资", "无效", "无偿")
# 否定只在同一分句内生效；顿号不切分，保证“未发现诉讼、处罚或欠薪”整体被否定
PUNCT_RE = re.compile(r"[，。；！？,.;!?\s]")
NEG_WINDOW = 16      # 关键词前最多回看的字数
NEG_MAX_GAP = 12     # 否定词与关键词之间允许的最大间隔（容纳并列枚举）


def _negation_before(text, pos):
    """判断 pos 处的关键词是否被否定，返回否定词或空串。

    在同一分句、关键词前 16 个字内查找否定词，且否定词到关键词之间不超过
    12 个字，可覆盖“未发现任何行政处罚”“未发现诉讼、处罚或欠薪”等写法。
    """
    clause = PUNCT_RE.split(text[max(0, pos - NEG_WINDOW):pos])[-1]
    for word in NEGATIONS:
        idx = clause.rfind(word)
        if idx < 0 or len(clause) - (idx + len(word)) > NEG_MAX_GAP:
            continue
        if word == "无" and clause[idx:idx + 2] in WU_EXCEPTIONS:
            continue
        return word
    return ""


def detect(text):
    """风险词典匹配：区分“命中”与“被否定”，返回标签、关键词、被排除项与分值。"""
    labels, hits, negated = [], [], []
    for label, keywords in RISK_WORDS.items():
        for keyword in keywords:
            start = 0
            while True:
                pos = text.find(keyword, start)
                if pos < 0:
                    break
                negation = _negation_before(text, pos)
                if negation:
                    negated.append({
                        "label": label, "word": keyword, "negation": negation,
                        "context": text[max(0, pos - 8):pos + len(keyword) + 2],
                    })
                elif keyword not in hits:
                    hits.append(keyword)
                start = pos + len(keyword)
    for label, keywords in RISK_WORDS.items():
        if any(k in hits for k in keywords):
            labels.append(label)
    return {
        "labels": labels,
        "keywords": sorted(hits),
        "negated": negated,
        "score": round(min(len(hits) / 6, 1.0), 2),
    }


@app.get("/health")
def health():
    """健康检查：Django 页面用该接口展示服务状态。"""
    return jsonify({"status": "ok", "service": "risk-nlp", "engine": "jieba-rules"})


@app.post("/analyze")
def analyze():
    """文本风险识别：jieba 分词 + 风险词典匹配。"""
    text = (request.get_json(silent=True) or {}).get("text", "")
    text = re.sub(r"\s+", "", text or "")
    if not text:
        return jsonify({"code": 400, "message": "text 不能为空"}), 400

    # jieba 分词后再拼接，去掉分词产生的空白，保持与词典匹配口径一致
    text = "".join(jieba.lcut(text))
    return jsonify({"code": 0, "data": detect(text)})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5001")))
