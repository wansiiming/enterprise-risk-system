# -*- coding: utf-8 -*-
"""按 ORM 模型创建业务表。

背景：enterprise / risk_indicator / user_profile 三张表在课程环境里是手写 SQL 建的，
模型上标了 managed = False，所以 `migrate` 不会创建它们。换一台机器部署时，
用这个命令直接按模型定义建表，避免再手工执行 SQL。

用法：
    python manage.py init_schema           # 表不存在就建，已存在则跳过
    python manage.py init_schema --drop    # 先删后建（清库，谨慎）
"""
from django.core.management.base import BaseCommand
from django.db import connection

from risk_app.models import Enterprise, RiskIndicator, UserProfile

MODELS = [Enterprise, RiskIndicator, UserProfile]


class Command(BaseCommand):
    help = "按模型定义创建 managed=False 的业务表"

    def add_arguments(self, parser):
        parser.add_argument("--drop", action="store_true", help="建表前先删除已有表")

    def handle(self, *args, **options):
        with connection.schema_editor() as editor:
            for model in MODELS:
                table = model._meta.db_table
                if options["drop"]:
                    try:
                        editor.delete_model(model)
                        self.stdout.write(f"已删除表 {table}")
                    except Exception:      # 表本来就不存在，忽略
                        pass
                try:
                    editor.create_model(model)
                    self.stdout.write(self.style.SUCCESS(f"建表成功：{table}"))
                except Exception as exc:   # 1050 Table already exists 等，跳过
                    self.stdout.write(f"跳过 {table}：{exc}")
