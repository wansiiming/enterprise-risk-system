# 本地大模型服务镜像：基于课程实验镜像（已含 PyTorch），补装 transformers 与 flask
# 构建：docker build -t risk-local-llm:1.0 .
# 运行：docker run -d --name risk-local-llm -p 11434:11434 ^
#         -v %USERPROFILE%\.cache\huggingface:/root/.cache/huggingface:ro ^
#         -e TRANSFORMERS_OFFLINE=1 risk-local-llm:1.0
FROM week3-emotion:latest

RUN pip install -q --disable-pip-version-check \
    -i https://pypi.tuna.tsinghua.edu.cn/simple \
    transformers==4.57.1 flask==3.0.3

WORKDIR /app
COPY app.py /app/app.py

ENV TRANSFORMERS_OFFLINE=1 \
    HF_HUB_OFFLINE=1 \
    LOCAL_MODEL=Qwen/Qwen2.5-0.5B-Instruct

EXPOSE 11434
CMD ["python", "app.py"]
