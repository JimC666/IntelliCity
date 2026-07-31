"""新闻热点爬虫。

真实数据源：360 资讯搜索 `https://news.so.com/ns?q=<城市>&pn=<页>`。
- 360 资讯对常规 UA 稳定可用，结果含正规媒体（中国新闻网、南方网、各地政府网等）。
- 解析每条结果的发布时间，过滤超过 30 天的旧闻与推广/软文内容。
- 多查询词回退策略（城市名 → 城市+政府 → 城市+资讯），解决部分城市首页被房产推广刷屏。
- 过滤后按发布时间倒序排列，目标 15 条；不足 3 条则进入兜底。

payload 结构
------------
{
  "hotspots": [
    {"title": str, "summary": str, "source": str, "time": str, "url": str},
    ... 最多 15 条（按时间倒序）
  ]
}
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import quote

from bs4 import BeautifulSoup

from ..cities import CityInfo
from ..models import DataType
from .base import BaseCrawler

# 近期新闻的时间窗口（天）；超出此窗口的旧闻一律丢弃
RECENT_DAYS = 30
# 过滤后剩余有效新闻不足此数则视为抓取失败，进入兜底
MIN_VALID_NEWS = 3
# 目标条数：过滤后保留前 N 条
TARGET_COUNT = 15

# 推广/软文特征词：标题含这些词的多为广告或低质自媒体内容
PROMO_KEYWORDS = (
    "搬迁", "搬家", "招聘", "加盟", "代理", "招租", "出租", "回收", "安装",
    # 房产类推广（360 自媒体最常见的软文类型）
    "置业", "楼盘", "首付", "新房", "二手房", "学区房", "红盘", "得房",
    "改善", "豪宅", "别墅", "公寓", "房产", "房价", "楼市", "小区",
    "公积金贷款", "月供", "房贷",
    # 金融/商业推广
    "信用卡", "理财", "招商", "批发", "直销", "报价", "费用", "多少钱",
    "哪家好", "排行榜", "十大", "TOP", "top",
    # 其他常见软文模板词
    "回收商行", "安装流程", "设计方案", "招租信息", "置业指南", "新房保值",
    "价值回归", "高性价比置换", "必看", "测评", "揭秘", "最优解",
    "三强对决", "深度解析", "榜单", "请收好",
    # 厂商/供应商类推广
    "厂家", "商行", "供应商", "生产商", "制造商", "经销商", "门市", "直销店",
)
# 低质来源：360 自媒体平台（内容质量参差，多为软文）
LOW_QUALITY_SOURCES = {"西瓜视频", "哔哩哔哩"}


class NewsCrawler(BaseCrawler):
    data_type = DataType.NEWS

    def _fetch_real(self, city: CityInfo) -> dict[str, Any]:
        # 多查询词回退策略：城市名 → 城市+政府 → 城市+资讯
        # 大部分城市用名字首页即可拿够；被房产推广刷屏的城市（如珠海、东莞）用后两个查询词
        # 为减少请求、避免触发反爬，每个查询词先抓首页，不足时才抓第 2 页
        queries = [city.name, f"{city.name} 政府", f"{city.name} 资讯"]
        all_raw: list[dict[str, Any]] = []
        seen_titles_raw: set[str] = set()
        # 充足阈值：非推广结果达到 TARGET_COUNT 即停止抓取
        # 跨城对比批量刷新时由 DataManager 加请求间隔避免反爬

        for q in queries:
            for page in (1, 2):
                url = f"https://news.so.com/ns?q={quote(q)}&pn={page}"
                html = self._get(url, headers={"Referer": "https://news.so.com/"})
                soup = BeautifulSoup(html, "lxml")
                page_items = self._parse_items(soup)
                if not page_items:
                    break
                for item in page_items:
                    if item["title"] not in seen_titles_raw:
                        all_raw.append(item)
                        seen_titles_raw.add(item["title"])
                # 非推广结果已充足则停止抓取
                if self._count_valid(all_raw) >= TARGET_COUNT:
                    break
            if self._count_valid(all_raw) >= TARGET_COUNT:
                break

        if not all_raw:
            raise ValueError("未解析到新闻结果（可能被反爬拦截）")

        # ---- 过滤 1：丢弃推广/软文 ----
        filtered = [
            h for h in all_raw
            if not _is_promo(h["title"]) and h["source"] not in LOW_QUALITY_SOURCES
        ]

        # ---- 过滤 2：解析时间 + 丢弃超过 30 天的旧闻 ----
        now = datetime.now()
        with_time: list[tuple[datetime, dict[str, Any]]] = []
        no_time_recent: list[dict[str, Any]] = []  # 时间无法解析但文本暗示近期
        seen_titles: set[str] = set()
        for h in filtered:
            if h["title"] in seen_titles:
                continue
            dt = _parse_news_time(h["time"], now)
            if dt is None:
                # 文本含「小时前/分钟前/今天/昨天」则视为近期，保留
                if any(k in h["time"] for k in ("小时前", "分钟前", "今天", "昨天", "刚刚", "前天", "天前")):
                    no_time_recent.append(h)
                    seen_titles.add(h["title"])
                continue
            age_days = (now - dt).days
            if 0 <= age_days <= RECENT_DAYS:
                h_copy = dict(h)
                h_copy["_dt"] = dt
                with_time.append((dt, h_copy))
                seen_titles.add(h["title"])

        # ---- 按发布时间倒序排列 ----
        with_time.sort(key=lambda x: x[0], reverse=True)
        # 近期但无绝对时间的，排在最后
        ordered = [h for _, h in with_time] + no_time_recent

        if len(ordered) < MIN_VALID_NEWS:
            raise ValueError(
                f"近期新闻不足 {MIN_VALID_NEWS} 条（仅 {len(ordered)} 条），进入兜底"
            )

        # 清理内部字段，取前 TARGET_COUNT 条
        hotspots = []
        for h in ordered[:TARGET_COUNT]:
            h_clean = {k: v for k, v in h.items() if k != "_dt"}
            # 摘要兜底：若无摘要则用标题前段
            if not h_clean.get("summary"):
                h_clean["summary"] = h_clean.get("title", "")
            hotspots.append(h_clean)
        return {"hotspots": hotspots}

    def _parse_items(self, soup: BeautifulSoup) -> list[dict[str, Any]]:
        """从 360 资讯页面的 BeautifulSoup 对象解析新闻条目。"""
        raw: list[dict[str, Any]] = []
        for item in soup.select("li.res-list"):
            h3 = item.select_one("h3.g-title, h3")
            if not h3:
                continue
            title = h3.get_text(strip=True)
            if not title:
                continue
            a = item.select_one("a[href]")
            link = a.get("href", "") if a else ""
            site_el = item.select_one("cite.sitename")
            source = site_el.get_text(strip=True) if site_el else "网络"
            time_el = item.select_one("span.time, span.g-linkinfo-txt")
            time_str = time_el.get_text(strip=True) if time_el else ""
            # 摘要：p.summary
            summary_el = item.select_one("p.summary, .g-figure-caption .summary")
            summary = summary_el.get_text(strip=True) if summary_el else ""
            raw.append({
                "title": title[:100],
                "summary": summary[:200],
                "source": source,
                "time": time_str,
                "url": link,
            })
        return raw

    def _count_valid(self, raw: list[dict[str, Any]]) -> int:
        """快速统计 raw 中非推广、非低质来源的条数。"""
        return sum(1 for h in raw
                   if not _is_promo(h["title"]) and h["source"] not in LOW_QUALITY_SOURCES)

    # ------------------------------------------------------------------ fallback
    _DEMO_TEMPLATES = [
        ("{city}地铁新线开通在即，沿线楼市与交通格局生变",
         "{city}轨道交通近期迎来新进展，多条地铁线路进入联调联试阶段，预计年内具备开通条件。",
         "南方日报"),
        ("{city}发布上半年经济数据，GDP 同比增长 5.3%",
         "据{city}统计局公布数据，上半年全市地区生产总值同比增长 5.3%，工业生产与消费市场稳步回暖。",
         "广州日报"),
        ("{city}启动城市更新专项行动，聚焦老旧小区改造",
         "{city}印发城市更新专项行动方案，年内计划改造老旧小区 50 个以上，惠及居民逾 5 万户。",
         "羊城晚报"),
        ("{city}空气质量持续改善，AQI 月均下降 12%",
         "生态环境部门通报，{city}本月空气质量指数（AQI）月均值同比下降 12%，优良天数比例达 92%。",
         "中国环境报"),
        ("{city}智慧城市建设项目获省级资金支持",
         "省发改委下达智慧城市建设专项资金，{city}申报的政务数据中台等 3 个项目获批支持。",
         "南方都市报"),
        ("{city}强化人才引进政策，落户门槛进一步放宽",
         "{city}出台新一轮人才引进政策，对本科及以上学历毕业生放开落户，配套租房与创业补贴。",
         "人民日报"),
        ("{city}夏季用电负荷创新高，电网运行平稳",
         "受持续高温影响，{city}电网最大负荷创历史新高，电力部门称供需总体平衡、运行平稳。",
         "经济日报"),
        ("{city}推进产业集群建设，战略性新兴产业提速",
         "{city}召开产业集群推进会，明确新一代信息技术、新能源等战略性新兴产业年度建设目标。",
         "第一财经"),
        ("{city}跨城通勤数据出炉，都市圈一体化成效显现",
         "最新通勤大数据显示，{city}与周边城市跨城通勤量同比增长 15%，都市圈一体化持续推进。",
         "21世纪经济报道"),
        ("{city}开展交通拥堵综合治理，多条主干道提速",
         "{city}交警部门启动交通拥堵综合治理行动，通过信号灯优化与潮汐车道设置，多条主干道通行提速。",
         "中国交通报"),
        ("{city}获批设立跨境电商综合试验区",
         "国务院批复同意在{city}设立跨境电子商务综合试验区，助力外贸新业态发展。",
         "经济参考报"),
        ("{city}发布防汛防台风应急预案，强化汛期安全",
         "{city}应急管理局发布防汛防台风应急预案，明确响应等级与各部门职责，确保汛期安全。",
         "中国应急管理报"),
        ("{city}推进义务教育优质均衡发展，新增学位 3 万个",
         "{city}教育局披露，今年新建改扩建中小学 20 所，新增义务教育阶段学位约 3 万个。",
         "中国教育报"),
        ("{city}数字经济核心产业增加值突破千亿",
         "{city}统计局数据，上半年数字经济核心产业增加值同比增长 8.7%，占 GDP 比重持续提升。",
         "南方日报"),
        ("{city}启动绿色建筑行动计划，新建建筑全执行新标",
         "{city}住建局印发绿色建筑行动计划，要求新建民用建筑全面执行绿色建筑标准。",
         "中国建设报"),
    ]

    def _fallback(self, city: CityInfo) -> dict[str, Any]:
        rng = self._rng(city)
        templates = list(self._DEMO_TEMPLATES)
        rng.shuffle(templates)
        hotspots = []
        for title_tpl, summary_tpl, src in templates[:12]:
            hours = rng.randint(1, 24)
            hotspots.append({
                "title": title_tpl.format(city=city.name),
                "summary": summary_tpl.format(city=city.name),
                "source": src,
                "time": f"{hours}小时前",
                "url": "",
            })
        return {"hotspots": hotspots}


def _is_promo(title: str) -> bool:
    """判断标题是否为推广/软文。"""
    return any(k in title for k in PROMO_KEYWORDS)


def _parse_news_time(text: str, now: datetime) -> datetime | None:
    """解析新闻时间文本为 datetime，失败返回 None。

    支持格式：
      - "刚刚" / "X分钟前" / "X小时前" / "X天前" → 相对时间
      - "今天" / "昨天" / "前天" → 当日 00:00 起
      - "MM月DD日" → 当前年（月份大于当前月则去年）
      - "YYYY年MM月DD日" → 绝对日期
      - "YYYY-MM-DD" / "YYYY.MM.DD" / "YYYY/MM/DD" → 绝对日期
      - "YYYY-MM-DD HH:MM" → 绝对日期时间
    """
    if not text:
        return None
    text = text.strip()

    # 相对时间
    if "刚刚" in text:
        return now
    m = re.search(r"(\d+)\s*分钟前", text)
    if m:
        return now - timedelta(minutes=int(m.group(1)))
    m = re.search(r"(\d+)\s*小时前", text)
    if m:
        return now - timedelta(hours=int(m.group(1)))
    m = re.search(r"(\d+)\s*天前", text)
    if m:
        return now - timedelta(days=int(m.group(1)))

    # 中文相对日
    if "今天" in text:
        return now.replace(hour=0, minute=0, second=0, microsecond=0)
    if "昨天" in text:
        return (now - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    if "前天" in text:
        return (now - timedelta(days=2)).replace(hour=0, minute=0, second=0, microsecond=0)

    # YYYY年MM月DD日
    m = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日", text)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None

    # MM月DD日（缺年份，按当前年；若月份大于当前月则视为去年）
    m = re.search(r"(\d{1,2})月(\d{1,2})日", text)
    if m:
        month, day = int(m.group(1)), int(m.group(2))
        year = now.year
        if month > now.month or (month == now.month and day > now.day):
            year -= 1
        try:
            return datetime(year, month, day)
        except ValueError:
            return None

    # YYYY-MM-DD HH:MM 或 YYYY-MM-DD
    m = re.search(r"(\d{4})[-./](\d{1,2})[-./](\d{1,2})(?:\s+(\d{1,2}):(\d{2}))?", text)
    if m:
        try:
            if m.group(4) and m.group(5):
                return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)),
                                int(m.group(4)), int(m.group(5)))
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None

    return None
