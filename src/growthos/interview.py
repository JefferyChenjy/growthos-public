"""Fixed merchant questions and evidence-backed report projections."""

from typing import Literal
from uuid import uuid4
from pathlib import Path
from pydantic import Field
from . import store
from .report.model import Action, Model, Report
from .pipeline import normalize

ROUNDS = [
    "Your business|了解业务",
    "Customer sources|获客渠道",
    "Buying journey|购买流程",
    "Your priorities|行动目标",
]
QUESTIONS = [
    ("What is your public website?|公开网站地址是什么？",),
    (
        "What do you sell?|您销售什么？",
        "Products|商品",
        "Services|服务",
        "Subscriptions|订阅",
    ),
    (
        "Who buys from you?|客户是谁？",
        "Individuals|个人",
        "Businesses|企业",
        "Both|两者都有",
    ),
    (
        "How do you position your prices?|价格定位如何？",
        "Value|实惠",
        "Mid-range|中档",
        "Premium|高端",
    ),
    (
        "How do you earn revenue?|收入方式是什么？",
        "Online checkout|在线付款",
        "Quotes|询价",
        "Bookings|预约",
    ),
    (
        "Where do customers find you?|客户如何找到您？",
        "Search|搜索",
        "Social|社交平台",
        "Referrals|推荐",
        "Ads|广告",
    ),
    (
        "Which market matters most?|主要市场是哪里？",
        "Local|本地",
        "US & Canada|美加",
        "International|全球",
    ),
    (
        "Where do visitors arrive?|访客先到哪里？",
        "Homepage|首页",
        "Product pages|商品页",
        "Articles|文章",
    ),
    (
        "What do you track?|使用哪些分析工具？",
        "Search Console|搜索控制台",
        "GA4|谷歌分析",
        "Both|两者都有",
        "Neither|都不用",
    ),
    (
        "What feels hardest?|获客难点是什么？",
        "Being found|被发现",
        "Getting clicks|获得点击",
        "Relevant visits|吸引目标访客",
    ),
    (
        "What should visitors do?|希望访客做什么？",
        "Buy|购买",
        "Contact|联系",
        "Book|预约",
    ),
    (
        "Where do people hesitate?|访客在哪里犹豫？",
        "Offer|了解商品",
        "Cart|购物车",
        "Checkout|结账",
    ),
    (
        "What worries buyers?|买家担心什么？",
        "Price|价格",
        "Trust|信任",
        "Delivery|配送",
    ),
    (
        "Which device matters most?|主要设备是什么？",
        "Mobile|手机",
        "Desktop|电脑",
        "Both|两者都有",
    ),
    (
        "What needs a closer look?|想重点检查什么？",
        "Buttons|按钮",
        "Contact links|联系方式",
        "Policies|政策",
    ),
    (
        "What is your goal?|目标是什么？",
        "More orders|增加订单",
        "More traffic|增加流量",
        "More enquiries|增加咨询",
        "Site reliability|网站稳定",
    ),
    (
        "How much time do you have?|能投入多少时间？",
        "One hour|一小时",
        "One day|一天",
        "Several days|几天",
    ),
    (
        "What can you edit?|您能编辑什么？",
        "Text only|仅文案",
        "Store settings|商店设置",
        "Code|代码",
    ),
    (
        "What is your budget?|预算如何？",
        "No spend|零预算",
        "Limited|有限",
        "Flexible|灵活",
    ),
    (
        "Which change would you start with?|想先改哪里？",
        "Product copy|商品文案",
        "Buying flow|购买流程",
        "Site setup|网站设置",
    ),
]
BLOCKS = [
    "Business profile|业务概况",
    "Site health|网站健康",
    "Traffic diagnosis|流量诊断",
    "Conversion diagnosis|转化诊断",
    "Action plan|行动计划",
]
STATES = {
    "locked": "Locked|未解锁",
    "analyzing": "Analyzing|分析中",
    "done": "Done|已完成",
    "insufficient-data": "Insufficient data|数据不足",
}
ZH = {
    f"{prefix}-{i:03}": step
    for prefix, steps in {
        "TECH": "设置永久 HTTPS 跳转|检查证书并开启自动续期|检查响应并更新失效地址|直接链接到最终地址|检查根目录 robots.txt 和站点地图声明|重新生成并核对站点地图|核对规范网址|检查索引设置并保留隐私限制|设置移动端视口|精简页面 HTML 并复测|修复或移除失效链接|添加相关页面内链|从菜单或分类页直接链接|验证结构化数据",
        "CONT": "用顾客用语描述页面标题|精简标题并突出商品|补充搜索描述和行动提示|检查主标题与层次|补充图片说明或标记装饰图|补充价格、库存或流程信息|对比重复页面并选择主版本",
        "CONV": "在商品旁添加行动按钮|用具体动作替换模糊按钮文案|让联系方式可点击|在购买位置链接真实的顾客指南|核对标题与首段的商品信息",
        "GEO": "核对爬虫权限并保留隐私限制|按需添加公共资源链接|用简短列表说明事实并注明来源|核对各分店信息",
        "SAFE": "核对异常指令的来源",
        "DATA": "对照搜索意图改写标题与描述|加强查询相关内容与内链|检查商品与行动按钮|核对搜索意图和索引状态",
    }.items()
    for i, step in enumerate(steps.split("|"), 1)
}


class Session(Model):
    key: str = Field(default_factory=lambda: uuid4().hex, pattern=r"^[0-9a-f]{32}$")
    lang: Literal["en", "zh"] = "en"
    answers: dict[str, str] = {}
    completed: int = 0
    revision: int = 0
    base: str = Field("", pattern=r"^([0-9a-f]{32})?$")
    report: str = Field("", pattern=r"^([0-9a-f]{32})?$")
    pending: int = 0
    error: str = ""
    followup: str = ""

    def t(self, pair: str) -> str:
        return pair.split("|")[self.lang == "zh"]

    def answer(self, i: int) -> str:
        return self.answers.get(str(i), "")

    def submit(self, n: int, form: dict) -> None:
        if (
            not 1 <= n <= min(4, self.completed + 1)
            or int(form["revision"]) != self.revision
        ):
            raise ValueError()
        self.lang = form["lang"]
        fields = {"revision", "lang", "csrf"} | {
            f"q{i}" for i in range(5 * n - 5, 5 * n)
        }
        if n == 2:
            fields.add("google")
        if n == 4:
            fields.add("ai")
        if (
            self.lang not in ("en", "zh")
            or form.keys() - fields
            or form.get("ai", "on") != "on"
        ):
            raise ValueError()
        for i in range(5 * n - 5, 5 * n):
            value = form.get("q" + str(i), "")
            if i == 0:
                if "?" in value or "#" in value:
                    raise ValueError()
                value = normalize(value.strip())
                if len(value) > 2048:
                    raise ValueError()
            elif value and value not in [str(j) for j in range(1, len(QUESTIONS[i]))]:
                raise ValueError()
            self.answers[str(i)] = value
        self.revision += 1
        self.error = self.followup = ""
        if n == 1:
            self.base = self.report = ""
        if n == 2:
            self.report = self.base
        self.completed = n - 1
        self.pending = n

    def save(self, directory: Path) -> None:
        with store.database(directory) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS interviews (id TEXT PRIMARY KEY,data TEXT)"
            )
            db.execute(
                "INSERT OR REPLACE INTO interviews VALUES (?,?)",
                (self.key, self.model_dump_json()),
            )

    def conversion_focus(self) -> str:
        if self.answer(14):
            return {"1": "CONV-001", "2": "CONV-003", "3": "CONV-004"}[self.answer(14)]
        if self.answer(12) in ("2", "3") or self.answer(3) == "3":
            return "CONV-004"
        if self.answer(10) == "2" or self.answer(4) == "2":
            return "CONV-003"
        return "CONV-001" if self.answer(4) == "1" else ""

    def rank(self, r: Report) -> list[Action]:
        findings = {f.finding_id: f for f in r.findings}
        goal = {
            "1": "conversion",
            "2": "content",
            "3": "conversion",
            "4": "technical",
        }.get(self.answer(15))
        preference = {"1": "content", "2": "conversion", "3": "technical"}.get(
            self.answer(19)
        )
        focus = self.conversion_focus()
        limited = self.answer(16) == "1" or self.answer(18) in ("1", "2")

        def priority(a):
            f = findings[a.finding_ids[0]]
            return (
                f.severity != "critical",
                a.category != goal,
                limited and a.effort != "low",
                self.answer(17) == "1" and a.category == "technical",
                f.rule_id != focus,
                a.category != preference,
                self.answer(5) == "1"
                and f.rule_id not in ("DATA-001", "DATA-002", "DATA-004"),
                a.priority_rank,
            )

        return sorted(r.action_plan, key=priority)[:3]


def sessions(directory: Path, key: str = "") -> list[Session]:
    with store.database(directory) as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS interviews (id TEXT PRIMARY KEY,data TEXT)"
        )
        rows = db.execute(
            "SELECT data FROM interviews WHERE ?='' OR id=? ORDER BY rowid DESC LIMIT 50",
            (key, key),
        )
        return [Session.model_validate_json(row[0]) for row in rows]


def traffic_rows(s: Session, r: Report) -> list[dict]:
    labels = {
        "page": "Search page|搜索页面",
        "query": "Search query|搜索词",
        "sessionDefaultChannelGroup": "Channel|渠道",
        "landingPage": "Landing page|着陆页",
        "clicks": "Clicks|点击",
        "impressions": "Impressions|展示",
        "sessions": "Sessions|会话",
        "keyEvents": "Key events|关键事件",
    }
    preferred = "gsc" if s.answer(5) == "1" or s.answer(9) in ("1", "2") else "ga4"
    rows = []
    for m in sorted(r.measurements, key=lambda m: m.source != preferred):
        if m.dataset not in labels or not m.measurement_id:
            continue
        first = m.rows[0]
        metrics = [
            s.t(labels[k]) + " " + str(first[k])
            for k in ("clicks", "impressions", "sessions", "keyEvents")
            if k in first
        ]
        if metrics:
            subject = first.get(m.dataset, "")
            text = f"{m.source.upper()} · {s.t(labels[m.dataset])} · {subject} · {m.start_date} – {m.end_date}"
            rows.append(
                dict(text=" · ".join([text] + metrics), ids=[m.measurement_id + "[0]"])
            )
    return rows


def blocks(s: Session, r: Report | None) -> list[dict]:
    t = s.t
    result = []
    for i, title in enumerate(BLOCKS):
        n = max(1, i)
        state = (
            "done" if s.completed >= n else "analyzing" if s.pending == n else "locked"
        )
        answers = []
        if i != 1:
            for j in range(n * 5 - 5, n * 5):
                value = s.answer(j)
                if value:
                    answers.append(
                        t(QUESTIONS[j][0])
                        + " "
                        + (t(QUESTIONS[j][int(value)]) if j else value)
                    )
        rows = []
        note = ""
        if state == "done" and r:
            if i == 0:
                claim = r.business_profile.title
                if claim and claim.source == "crawler":
                    rows.append(
                        dict(
                            text=t("Page title · |网页标题 · ") + claim.value,
                            ids=claim.evidence_ids,
                        )
                    )
                note = t(
                    "A page title cannot verify your customers or revenue.|网页标题不能证明客户或收入。"
                )
            elif i == 4:
                note = t(
                    "Critical issues first, then your goal, time, budget, skills and preferences. Review before changing anything.|先处理严重问题，再考虑目标、时间、预算、技能与偏好。修改前请核实。"
                )
                for a in s.rank(r):
                    f = next(f for f in r.findings if f.finding_id in a.finding_ids)
                    zh = ZH[f.rule_id]
                    rows.append(
                        dict(
                            text=f.rule_id
                            + " · "
                            + (zh if s.lang == "zh" else a.title),
                            ids=a.evidence_ids,
                            steps=a.steps
                            if s.lang == "en"
                            else ["核实证据中的页面或数据。", zh],
                            verification=a.verification
                            if s.lang == "en"
                            else (
                                "修改后对比相同时长的指标。"
                                if f.rule_id.startswith("DATA")
                                else "重新检查网站并核对 " + f.rule_id
                            ),
                        )
                    )
                    rows[-1]["why"] = t(
                        {
                            "conversion": "Check whether shoppers can take the next step.|确认顾客能否顺利完成下一步。",
                            "technical": "Check access and page settings before changing the offer.|调整商品前先检查访问和页面设置。",
                            "content": "Check whether the page describes the offer in customer language.|检查页面是否用顾客熟悉的词语说明商品。",
                            "geo_readiness": "Check whether automated readers can interpret the page. This does not measure AI visibility.|检查机器能否理解页面，这不能衡量 AI 可见度。",
                        }[a.category]
                    )
                    if s.followup in a.evidence_ids:
                        rows[-1]["followup"] = t(
                            "AI-selected follow-up · Who can verify this change with you?|AI 选择的追问 · 谁可以和您一起验证这项修改？"
                        )
            else:
                if i == 1:
                    matches = [
                        f
                        for f in r.findings
                        if f.category != "conversion"
                        and not f.rule_id.startswith("DATA")
                    ]
                    if r.page_evidence:
                        rows.append(
                            dict(
                                text=t("Pages inspected|已检查网页")
                                + " · "
                                + str(len(r.page_evidence)),
                                ids=[e.evidence_id for e in r.page_evidence],
                            )
                        )
                    note = (
                        t(
                            "Partial crawl. See full audit for limits.|仅完成部分抓取，详情见完整报告。"
                        )
                        if r.meta.mode.partial
                        else t(
                            "Public HTML only. Script-rendered content may be missed.|仅检查公开 HTML，可能遗漏动态内容。"
                        )
                    )
                elif i == 2:
                    matches = [
                        f
                        for f in r.findings
                        if f.rule_id.startswith("DATA") and f.rule_id != "DATA-003"
                    ]
                    note = t(
                        "No channel attribution from a crawl. Connect Google for measured rows.|抓取不能证明渠道来源，请连接 Google 获取实测数据。"
                    )
                    rows.extend(traffic_rows(s, r))
                    if rows:
                        note = t(
                            "First row per dataset. Lists can overlap. See full audit for limits.|每组仅展示首行，列表可能重叠，限制见完整报告。"
                        )
                else:
                    matches = [f for f in r.findings if f.category == "conversion"]
                    focus = s.conversion_focus()
                    matches.sort(key=lambda f: f.rule_id != focus)
                    note = t(
                        "Signals for review cannot establish why a buyer left.|这些线索不能证明顾客离开的原因。"
                    )
                for f in matches[:3]:
                    rows.append(
                        dict(
                            text=f.rule_id
                            + " · "
                            + (ZH[f.rule_id] if s.lang == "zh" else f.title),
                            ids=[e.evidence_id for e in f.evidence],
                        )
                    )
            if not rows:
                state = "insufficient-data"
        result.append(
            dict(title=t(title), state=state, answers=answers, rows=rows, note=note)
        )
    return result
