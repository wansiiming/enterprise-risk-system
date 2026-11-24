# -*- coding: utf-8 -*-
"""初始化演示账号（幂等）：管理员 admin / 普通用户 demo。

用法：python create_demo_users.py
"""
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "risk_project.settings")

import django  # noqa: E402

django.setup()

from django.contrib.auth.models import User  # noqa: E402

from risk_app.models import UserProfile  # noqa: E402


def ensure_user(username, password, role, email=""):
    """创建或更新演示账号，并保证 user_profile 中有对应角色记录。"""
    user, created = User.objects.get_or_create(
        username=username, defaults={"email": email})
    if created:
        user.set_password(password)
        user.is_staff = role == "admin"
        user.is_superuser = role == "admin"
        user.save()
    else:
        user.is_active = True
        user.save(update_fields=["is_active"])

    profile = getattr(user, "profile", None)
    if profile is None:
        UserProfile.objects.create(user=user, role=role)
    elif profile.role != role:
        profile.role = role
        profile.save(update_fields=["role"])
    print(f"{username} / {password}  角色={role}  {'新建' if created else '已存在'}")


if __name__ == "__main__":
    ensure_user("admin", "admin123456", "admin", "admin@example.com")
    ensure_user("demo", "demo123456", "user", "demo@example.com")
    print("演示账号初始化完成。")
