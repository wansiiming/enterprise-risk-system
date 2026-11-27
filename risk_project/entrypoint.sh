#!/usr/bin/env bash
# 容器启动脚本：等数据库 → 建表 → 准备演示数据 → 收集静态文件 → 启动服务
set -e

DB_HOST="${DB_HOST:-db}"
DB_PORT="${DB_PORT:-3306}"

echo "[1/5] 等待 MySQL ${DB_HOST}:${DB_PORT} ..."
python - <<'PY'
import os
import socket
import time

host = os.environ.get("DB_HOST", "db")
port = int(os.environ.get("DB_PORT", "3306"))

for _ in range(60):
    try:
        socket.create_connection((host, port), timeout=2).close()
        print("MySQL 已就绪")
        break
    except OSError:
        time.sleep(1)
else:
    raise SystemExit("等待 MySQL 超时，请检查 db 服务是否正常")
PY

echo "[2/5] 执行 Django 内置迁移（auth / session 等）"
python manage.py migrate --noinput

echo "[3/5] 创建业务表（模型 managed=False，migrate 不会建）"
python manage.py init_schema

echo "[4/5] 准备演示数据（库中已有数据则跳过）"
python manage.py seed_demo --if-empty

echo "[5/5] 收集静态文件并启动"
python manage.py collectstatic --noinput
exec gunicorn risk_project.wsgi:application \
    --bind 0.0.0.0:8001 \
    --workers 3 \
    --timeout 120 \
    --access-logfile -
