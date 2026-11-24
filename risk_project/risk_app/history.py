# -*- coding: utf-8 -*-
"""我的足迹：查询、对比、AI 预估的操作留痕。

每次带条件的查询、两家/多公司对比、AI 预估都会写一条 footprint；
「我的足迹」页面按时间倒序列出，点击即可回到当时的页面与结果。
多公司对比还会把 AI 评价结果一起存下来，点开即可看到当时的回答。
普通用户只能看到自己的记录，管理员可以看全部并删除。
"""
import json

from django.db import connection
from django.utils import timezone

DDL = """
CREATE TABLE IF NOT EXISTS footprint (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  username VARCHAR(150) NOT NULL,
  module VARCHAR(20) NOT NULL,
  title VARCHAR(200) NOT NULL,
  path VARCHAR(100) NOT NULL,
  query_string VARCHAR(800) NOT NULL,
  result_count INT NOT NULL DEFAULT 0,
  extra MEDIUMTEXT NULL,
  created_at DATETIME NOT NULL,
  KEY idx_user (user_id, created_at),
  KEY idx_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

MODULES = {
    "data": "数据总表",
    "enterprise": "企业信息",
    "risk": "风险指标",
    "compare": "两家对比",
    "compare_multi": "多公司对比",
    "predict": "AI 预估",
}

# 同一用户同一操作在 10 分钟内重复提交时，只更新时间，避免刷屏
DEDUP_SECONDS = 600


def ensure_table():
    with connection.cursor() as cur:
        cur.execute(DDL)


def record(request, module, title, path, result_count=0, extra=None):
    """写入一条足迹（仅登录用户），返回记录 id。"""
    user = getattr(request, "user", None)
    if not getattr(user, "is_authenticated", False):
        return None
    ensure_table()
    query_string = request.GET.urlencode()[:800]
    now = timezone.localtime().replace(tzinfo=None)
    payload = json.dumps(extra, ensure_ascii=False) if extra else None
    with connection.cursor() as cur:
        cur.execute(
            """SELECT id, created_at FROM footprint
               WHERE user_id = %s AND path = %s AND query_string = %s
               ORDER BY id DESC LIMIT 1""",
            [user.id, path, query_string])
        row = cur.fetchone()
        if row and (now - row[1]).total_seconds() < DEDUP_SECONDS:
            cur.execute(
                "UPDATE footprint SET created_at = %s, result_count = %s, extra = COALESCE(%s, extra) WHERE id = %s",
                [now, result_count, payload, row[0]])
            return row[0]
        cur.execute(
            """INSERT INTO footprint
               (user_id, username, module, title, path, query_string, result_count, extra, created_at)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            [user.id, user.username, module, title[:200], path, query_string,
             result_count, payload, now])
        return cur.lastrowid


def update_extra(footprint_id, extra):
    """把 AI 回答等附加信息合并进已有足迹。"""
    ensure_table()
    with connection.cursor() as cur:
        cur.execute("SELECT extra FROM footprint WHERE id = %s", [footprint_id])
        row = cur.fetchone()
        if not row:
            return False
        data = {}
        if row[0]:
            try:
                data = json.loads(row[0]) or {}
            except (ValueError, TypeError):
                data = {}
        if isinstance(extra, dict):
            data.update(extra)
        cur.execute("UPDATE footprint SET extra = %s WHERE id = %s",
                    [json.dumps(data, ensure_ascii=False), footprint_id])
        return True


def get_footprint(footprint_id):
    ensure_table()
    with connection.cursor() as cur:
        cur.execute(
            """SELECT id, user_id, username, module, title, path, query_string,
                      result_count, extra, created_at
               FROM footprint WHERE id = %s""", [footprint_id])
        row = cur.fetchone()
    if not row:
        return None
    extra = {}
    if row[8]:
        try:
            extra = json.loads(row[8]) or {}
        except (ValueError, TypeError):
            extra = {}
    return {"id": row[0], "user_id": row[1], "username": row[2], "module": row[3],
            "title": row[4], "path": row[5], "query_string": row[6],
            "result_count": row[7], "extra": extra, "created_at": row[9]}


def list_footprints(user, is_admin=False, username="", module="", page=1, size=15):
    ensure_table()
    where, params = [], []
    if not is_admin:
        where.append("user_id = %s")
        params.append(user.id)
    elif username:
        where.append("username LIKE %s")
        params.append("%" + username + "%")
    if module in MODULES:
        where.append("module = %s")
        params.append(module)
    cond = (" WHERE " + " AND ".join(where)) if where else ""

    with connection.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM footprint" + cond, params)
        total = cur.fetchone()[0]
        pages = max(1, (total + size - 1) // size)
        page = min(max(1, page), pages)
        cur.execute(
            """SELECT id, username, module, title, path, query_string,
                      result_count, extra, created_at
               FROM footprint""" + cond +
            " ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s",
            params + [size, (page - 1) * size])
        rows = cur.fetchall()
        users = []
        if is_admin:
            cur.execute("SELECT DISTINCT username FROM footprint ORDER BY username")
            users = [r[0] for r in cur.fetchall()]

    records = []
    for r in rows:
        url = r[4] + ("?" + r[5] if r[5] else "")
        has_ai = False
        if r[7]:
            try:
                has_ai = bool((json.loads(r[7]) or {}).get("ai"))
            except (ValueError, TypeError):
                has_ai = False
        if r[2] == "compare_multi":
            url += ("&" if r[5] else "?") + "snap=%s" % r[0]
        records.append({
            "id": r[0], "username": r[1], "module": r[2],
            "module_text": MODULES.get(r[2], r[2]),
            "title": r[3], "url": url, "result_count": r[6],
            "has_ai": has_ai, "created_at": r[8],
        })
    page_obj = {"number": page, "pages": pages, "total": total,
                "has_prev": page > 1, "has_next": page < pages,
                "prev": page - 1, "next": page + 1}
    return records, page_obj, users


def delete_footprint(footprint_id, user, is_admin=False):
    ensure_table()
    with connection.cursor() as cur:
        if is_admin:
            cur.execute("DELETE FROM footprint WHERE id = %s", [footprint_id])
        else:
            cur.execute("DELETE FROM footprint WHERE id = %s AND user_id = %s",
                        [footprint_id, user.id])
        return cur.rowcount > 0


def clear_footprints(user):
    ensure_table()
    with connection.cursor() as cur:
        cur.execute("DELETE FROM footprint WHERE user_id = %s", [user.id])
        return cur.rowcount
