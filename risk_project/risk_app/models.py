"""ORM 模型：3 张表（表已在 MySQL 中建好，故 managed = False）。"""
from django.db import models

# 经营状态编码 → 中文（源数据为 1/2/3 等编码）
STATUS_MAP = {"1": "在营", "2": "注销", "3": "吊销", "4": "迁出", "5": "其他"}


class Enterprise(models.Model):
    """企业基础信息（enterprise 表）。"""

    id = models.CharField(max_length=64, primary_key=True, verbose_name="企业ID")
    firm_eid = models.CharField(max_length=64, blank=True, null=True, verbose_name="企业EID")
    usc_code = models.CharField(max_length=32, blank=True, null=True, verbose_name="统一社会信用代码")
    firm_name = models.CharField(max_length=200, verbose_name="企业名称")
    legal_rep = models.CharField(max_length=50, blank=True, null=True, verbose_name="法定代表人")
    ope_status = models.CharField(max_length=2, blank=True, null=True, verbose_name="经营状态")
    est_date = models.DateField(blank=True, null=True, verbose_name="成立日期")
    reg_cap = models.DecimalField(max_digits=20, decimal_places=6, blank=True, null=True, verbose_name="注册资本")
    reg_agency = models.CharField(max_length=200, blank=True, null=True, verbose_name="登记机关")
    firm_category = models.CharField(max_length=2, blank=True, null=True, verbose_name="企业类别")
    province = models.CharField(max_length=6, blank=True, null=True, verbose_name="省份代码")
    city = models.CharField(max_length=6, blank=True, null=True, verbose_name="城市代码")
    district = models.CharField(max_length=6, blank=True, null=True, verbose_name="区县代码")
    is_history = models.IntegerField(blank=True, null=True, verbose_name="是否历史")

    class Meta:
        managed = False
        db_table = "enterprise"
        verbose_name = "企业基础信息"

    @property
    def status_text(self):
        """把编码转成中文，模板里直接显示。"""
        return STATUS_MAP.get(str(self.ope_status or ""), self.ope_status or "—")


class RiskIndicator(models.Model):
    """企业风险指标（risk_indicator 表，29 个字段，含四维评分结果）。"""

    id = models.BigAutoField(primary_key=True, verbose_name="风险记录ID")
    enterprise = models.ForeignKey(Enterprise, db_column="enterprise_id", to_field="id",
                                   on_delete=models.DO_NOTHING, null=True, blank=True,
                                   related_name="risks", verbose_name="所属企业")
    name = models.CharField(max_length=200, blank=True, null=True, verbose_name="企业名称")
    cai_1 = models.IntegerField(default=0, verbose_name="近1年裁判次数")
    cai_2 = models.IntegerField(default=0, verbose_name="近2年裁判次数")
    cai_3 = models.IntegerField(default=0, verbose_name="近3年裁判次数")
    s_an_1 = models.IntegerField(default=0, verbose_name="近1年立案数")
    s_an_2 = models.IntegerField(default=0, verbose_name="近2年立案数")
    s_an_3 = models.IntegerField(default=0, verbose_name="近3年立案数")
    li_an_1 = models.IntegerField(default=0, verbose_name="近1年被立案数")
    li_an_2 = models.IntegerField(default=0, verbose_name="近2年被立案数")
    li_an_3 = models.IntegerField(default=0, verbose_name="近3年被立案数")
    zhi_1 = models.IntegerField(default=0, verbose_name="近1年被执行数")
    zhi_2 = models.IntegerField(default=0, verbose_name="近2年被执行数")
    zhi_3 = models.IntegerField(default=0, verbose_name="近3年被执行数")
    f_ren = models.CharField(max_length=50, blank=True, null=True, verbose_name="法人")
    zhuce_money = models.DecimalField(max_digits=20, decimal_places=6, blank=True, null=True, verbose_name="注册资金")
    jing_fan = models.TextField(blank=True, null=True, verbose_name="经营范围")
    qiye_type = models.CharField(max_length=100, blank=True, null=True, verbose_name="企业类型")
    financial_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, verbose_name="财务维度得分")
    operation_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, verbose_name="经营维度得分")
    legal_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, verbose_name="法律维度得分")
    relation_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, verbose_name="关联维度得分")
    total_risk_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, verbose_name="综合得分")
    risk_level = models.CharField(max_length=10, blank=True, null=True, verbose_name="风险等级")
    calc_time = models.DateTimeField(null=True, blank=True, verbose_name="计算时间")
    calc_by = models.IntegerField(null=True, blank=True, verbose_name="计算人")
    is_latest = models.IntegerField(default=1, verbose_name="是否最新")
    remark = models.CharField(max_length=255, blank=True, null=True, verbose_name="备注")

    class Meta:
        managed = False
        db_table = "risk_indicator"
        verbose_name = "风险指标数据"

    @property
    def level_text(self):
        """等级代码 → 中文。"""
        return {"low": "低风险", "medium": "中风险", "high": "高风险"}.get(
            str(self.risk_level or ""), self.risk_level or "—")

    @property
    def total_count(self):
        """12 项指标合计。"""
        vals = [self.cai_1, self.cai_2, self.cai_3, self.s_an_1, self.s_an_2, self.s_an_3,
                self.li_an_1, self.li_an_2, self.li_an_3, self.zhi_1, self.zhi_2, self.zhi_3]
        return sum(int(v or 0) for v in vals)


class UserProfile(models.Model):
    """用户扩展信息（user_profile 表），与 auth_user 一对一。"""

    user = models.OneToOneField("auth.User", on_delete=models.CASCADE, related_name="profile")
    role = models.CharField(max_length=20, default="normal", verbose_name="角色")
    department = models.CharField(max_length=100, blank=True, default="", verbose_name="部门")
    phone = models.CharField(max_length=20, blank=True, default="", verbose_name="电话")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="创建时间")

    class Meta:
        managed = False
        db_table = "user_profile"
        verbose_name = "用户扩展信息"

    @property
    def role_text(self):
        """角色代码 → 中文。"""
        return {"admin": "管理员", "user": "普通用户", "normal": "普通用户"}.get(
            self.role, self.role)
