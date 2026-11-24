# -*- coding: utf-8 -*-
"""批量评分脚本（项目 14）：读取 risk_indicator，计算四维得分并写回。

用法：
    python calc_all_scores.py                  # 全量计算并写回
    python calc_all_scores.py --dry-run        # 只计算不写库
    python calc_all_scores.py --batch-size 500 # 分批大小
    python calc_all_scores.py --force          # 忽略“无变化”判断，全部重算
    python calc_all_scores.py --fix-cumulative # 先修正累计口径（近3年≥近2年≥近1年），再评分
"""
import argparse
import os
import sys
from decimal import Decimal
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "risk_project.settings")

import django  # noqa: E402

django.setup()

from django.db.models import Avg, Count  # noqa: E402
from django.utils import timezone  # noqa: E402

from risk_app.models import RiskIndicator  # noqa: E402
from risk_app.risk_calc import (DIMENSIONS, calc_scores_for_row,  # noqa: E402
                                normalize_cumulative)

SCORE_FIELDS = ("financial_score", "operation_score", "legal_score",
                "relation_score", "total_risk_score")
INDICATOR_FIELDS = [f for _, keys in DIMENSIONS.values() for f in keys]


def fix_cumulative(queryset, batch_size, dry_run):
    """把四组指标的 12 个字段修正为累计口径：近 3 年 ≥ 近 2 年 ≥ 近 1 年。"""
    fixed, batch = 0, []
    for row in queryset.iterator(chunk_size=batch_size):
        touched = False
        for _, keys in DIMENSIONS.values():
            raw = [getattr(row, k) or 0 for k in keys]
            values = normalize_cumulative(raw)
            for key, old, new in zip(keys, raw, values):
                if int(old) != int(new):
                    setattr(row, key, int(new))
                    touched = True
        if touched:
            fixed += 1
            batch.append(row)
        if len(batch) >= batch_size:
            if not dry_run:
                RiskIndicator.objects.bulk_update(batch, INDICATOR_FIELDS)
            batch.clear()
    if batch and not dry_run:
        RiskIndicator.objects.bulk_update(batch, INDICATOR_FIELDS)
    print(f"累计口径修正：{fixed} 条（dry-run={dry_run}）")


def compute_scores(row):
    """计算一条记录的四维得分、总分、等级与说明（键名与模型字段一致）。"""
    return calc_scores_for_row(row)


def is_changed(row, scores):
    """只更新有变化的记录，保证脚本可重复执行（幂等）。"""
    for field in SCORE_FIELDS:
        if abs(float(getattr(row, field) or 0) - float(scores[field])) > 0.001:
            return True
    return row.risk_level != scores["risk_level"]


def build_params(row, scores):
    """把计算结果写回 ORM 对象。"""
    for field in SCORE_FIELDS:
        setattr(row, field, Decimal(str(scores[field])))
    row.risk_level = scores["risk_level"]
    row.remark = scores["remark"][:255]
    row.calc_time = timezone.now()
    return row


def main():
    parser = argparse.ArgumentParser(description="全量风险评分")
    parser.add_argument("--dry-run", action="store_true", help="只计算不写库")
    parser.add_argument("--batch-size", type=int, default=1000)
    parser.add_argument("--force", action="store_true", help="忽略变化判断")
    parser.add_argument("--fix-cumulative", action="store_true",
                        help="先把 12 项指标修正为累计口径，再重新评分")
    args = parser.parse_args()

    queryset = RiskIndicator.objects.filter(is_latest=1).order_by("id")
    if args.fix_cumulative:
        fix_cumulative(queryset, args.batch_size, args.dry_run)
    total, changed, batch = queryset.count(), 0, []

    print(f"待评分记录：{total} 条（dry-run={args.dry_run}）")
    for row in queryset.iterator(chunk_size=args.batch_size):
        scores = compute_scores(row)
        if args.force or is_changed(row, scores):
            build_params(row, scores)
            batch.append(row)
            changed += 1
        if len(batch) >= args.batch_size:
            if not args.dry_run:
                RiskIndicator.objects.bulk_update(
                    batch, list(SCORE_FIELDS) + ["risk_level", "remark", "calc_time"])
            print(f"  已处理 {changed} 条…")
            batch.clear()

    if batch and not args.dry_run:
        RiskIndicator.objects.bulk_update(
            batch, list(SCORE_FIELDS) + ["risk_level", "remark", "calc_time"])

    print(f"完成：应评分 {total} 条，更新 {changed} 条。")

    stat = RiskIndicator.objects.filter(is_latest=1).aggregate(avg=Avg("total_risk_score"))
    levels = (RiskIndicator.objects.filter(is_latest=1)
              .values("risk_level").annotate(n=Count("id")).order_by("risk_level"))
    print("综合平均分：", round(float(stat["avg"] or 0), 2))
    print("等级分布：", {x["risk_level"]: x["n"] for x in levels})


if __name__ == "__main__":
    main()
