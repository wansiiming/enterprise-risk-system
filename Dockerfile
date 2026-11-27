# 企业风险评估系统 —— 单镜像部署
# 只装运行期依赖；PyMySQL 是纯 Python 实现，不需要编译 mysqlclient
FROM python:3.10-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=Asia/Shanghai

WORKDIR /app

# 先拷依赖清单，利用镜像层缓存：代码改动不会重装依赖
COPY requirements.txt .
RUN pip install -r requirements.txt

# 再拷工程代码
COPY risk_project/ ./risk_project/

WORKDIR /app/risk_project

EXPOSE 8001

# 入口脚本负责：等 MySQL → 建表 → 灌演示数据 → 收集静态文件 → 起 gunicorn
ENTRYPOINT ["bash", "entrypoint.sh"]
