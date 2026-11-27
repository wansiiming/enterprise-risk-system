# -*- coding: utf-8 -*-
"""生成演示数据：企业 + 风险指标 + 演示账号。

数据完全随机，只用于本地或公开演示，不代表任何真实企业。
四维得分直接调用 risk_calc，保证演示数据和页面展示口径一致。

用法：
    python manage.py seed_demo                # 默认 200 家企业
    python manage.py seed_demo --count 50
    python manage.py seed_demo --if-empty     # 库里已有数据则跳过（容器启动用）
"""
import random
import uuid
from datetime import date, timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.utils import timezone

from risk_app.models import Enterprise, RiskIndicator, UserProfile
from risk_app.risk_calc import build_remark, calc_risk

PREFIX = ["华信", "中恒", "北方", "蓝海", "启明", "鼎盛", "新元", "同创", "博远", "晟通",
          "远洋", "金桥", "天成", "瑞和", "嘉合", "东方", "汇通", "安泰", "宏图", "聚力"]
SUFFIX = ["科技有限公司", "贸易有限公司", "建筑工程有限公司", "物流有限公司",
          "信息技术有限公司", "机械制造有限公司", "能源有限公司", "医药有限公司"]
TYPES = ["有限责任公司", "股份有限公司", "个人独资企业", "合伙企业"]
# 省份代码 / 城市代码 / 区县代码
REGIONS = [("110000", "110100", "110105"), ("310000", "310100", "310104"),
           ("440000", "440300", "440304"), ("320000", "320100", "320102"),
           ("510000", "510100", "510107"), ("420000", "420100", "420102")]
TOTAL_FIELDS = ["cai_1", "cai_2", "cai_3", "s_an_1", "s_an_2", "s_an_3",
                "li_an_1", "li_an_2", "li_an_3", "zhi_1", "zhi_2", "zhi_3"]


def random_triple(rng, high=30):
    """生成满足累计口径的三年值：近 3 年 ≥ 近 2 年 ≥ 近 1 年。"""
    v1 = rng.randint(0, high)
    v2 = v1 + rng.randint(0, 8)
    v3 = v2 + rng.randint(0, 8)
    return v1, v2, v3


class Command(BaseCommand):
    help = "生成演示用的企业与风险指标数据"

    def add_arguments(self, parser):
        parser.add_argument("--count", type=int, default=200, help="生成企业数量，默认 200")
        parser.add_argument("--if-empty", action="store_true", help="库中已有数据时跳过")

    def handle(self, *args, **options):
        if options["if_empty"] and RiskIndicator.objects.exists():
            self.stdout.write("库中已有风险数据，跳过演示数据生成")
            return

        rng = random.Random(2026)
        today = date.today()
        now = timezone.now()
        count = options["count"]
        created = 0

        for i in range(count):
            ent_id = uuid.uuid4().hex
            name = f"{rng.choice(PREFIX)}{rng.choice(SUFFIX)}{i + 1}"
            province, city, district = rng.choice(REGIONS)
            ent = Enterprise.objects.create(
                id=ent_id,
                firm_eid=ent_id,
                usc_code=f"91{rng.randint(100000, 999999)}{rng.randint(1000000000, 9999999999)}",
                firm_name=name,
                legal_rep=f"法人{i + 1:03d}",
                ope_status=rng.choice(["1", "1", "1", "2", "3"]),
                est_date=today - timedelta(days=rng.randint(365 * 2, 365 * 25)),
                reg_cap=rng.randint(50, 20000),
                reg_agency="市场监督管理局",
                firm_category="1",
                province=province,
                city=city,
                district=district,
                is_history=0,
            )

            values = {}
            for base in ("cai", "s_an", "li_an", "zhi"):
                v1, v2, v3 = random_triple(rng)
                values[f"{base}_1"], values[f"{base}_2"], values[f"{base}_3"] = v1, v2, v3

            result = calc_risk(values)
            RiskIndicator.objects.create(
                enterprise=ent,
                name=name,
                qiye_type=rng.choice(TYPES),
                f_ren=ent.legal_rep,
                zhuce_money=ent.reg_cap,
                financial_score=round(result["financial"], 2),
                operation_score=round(result["operation"], 2),
                legal_score=round(result["legal"], 2),
                relation_score=round(result["relation"], 2),
                total_risk_score=result["total"],
                risk_level=result["level"],
                remark=build_remark(result),
                calc_time=now,
                calc_by=1,
                is_latest=1,
                **values,
            )
            created += 1

        self._ensure_user("admin", "admin123456", is_superuser=True, role="admin")
        self._ensure_user("demo", "demo123456", is_superuser=False, role="normal")
        self.stdout.write(self.style.SUCCESS(
            f"演示数据生成完成：企业 {created} 家，风险记录 {created} 条"))

    def _ensure_user(self, username, password, is_superuser, role):
        """创建演示账号；已存在则只补 profile，不覆盖密码。"""
        user, created = User.objects.get_or_create(
            username=username,
            defaults={"is_staff": is_superuser, "is_superuser": is_superuser})
        if created:
            user.set_password(password)
            user.save()
        UserProfile.objects.get_or_create(user=user, defaults={"role": role})
