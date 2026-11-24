# -*- coding: utf-8 -*-
"""本地大模型服务（项目 17 进阶）：Qwen2.5-0.5B-Instruct + Docker。

对外暴露 OpenAI 兼容接口，供 Django 端 provider=local 调用：
    GET  /health
    POST /v1/chat/completions   {"model": "...", "messages": [...], "max_tokens": 512}

模型从宿主机 HF 缓存挂载（只读），容器内离线加载，不访问外网。
"""
import os
import time

import torch
from flask import Flask, jsonify, request
from transformers import AutoModelForCausalLM, AutoTokenizer

MODEL_ID = os.environ.get("LOCAL_MODEL", "Qwen/Qwen2.5-0.5B-Instruct")
STARTED = time.time()

tokenizer = AutoTokenizer.from_pretrained(MODEL_ID)
model = AutoModelForCausalLM.from_pretrained(MODEL_ID, torch_dtype="auto")
model.eval()

app = Flask(__name__)


@app.get("/health")
def health():
    return jsonify({"status": "ok", "model": MODEL_ID, "engine": "transformers",
                    "uptime": round(time.time() - STARTED, 1)})


@app.post("/v1/chat/completions")
def chat_completions():
    data = request.get_json(force=True, silent=True) or {}
    messages = data.get("messages") or [{"role": "user", "content": ""}]
    max_new = int(data.get("max_tokens") or 512)

    text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    inputs = tokenizer(text, return_tensors="pt")
    with torch.no_grad():
        output = model.generate(**inputs, max_new_tokens=max_new, do_sample=False)
    content = tokenizer.decode(output[0][inputs["input_ids"].shape[1]:],
                               skip_special_tokens=True)

    return jsonify({
        "id": "local-%d" % int(time.time()),
        "object": "chat.completion",
        "model": MODEL_ID,
        "choices": [{"index": 0, "finish_reason": "stop",
                     "message": {"role": "assistant", "content": content}}],
        "usage": {"prompt_tokens": int(inputs["input_ids"].shape[1]),
                  "completion_tokens": int(output.shape[1] - inputs["input_ids"].shape[1])},
    })


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "11434")))
