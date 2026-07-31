"""房价趋势爬虫。

真实数据源：安居客城市房价页 `https://<子域>.anjuke.com/market/`。
- 提取当月挂牌均价、环比、同比（真实数据）。
- 走势图数据在异步接口（难以稳定抓取），用同比反推近 12 月趋势：以当月均价为终点，
  按同比倒推 12 月前价格，月度波动用环比量级 + 微噪声模拟（保持真实趋势方向）。
- 子域映射见 ``PINYIN_MAP``：大部分城市用全拼，但东莞(dg)/中山(zs)/珠海(zh)/云浮(yufu)
  必须用缩写，否则会被重定向到江门市场页。代码用 title 城市名校验识别此类污染并兜底。

兜底策略：按城市经济能级（人均 GDP）分层定价，价格区间贴近广东实际房价水平。
广东 21 市实际房价大致分层（2024-2026）：
  - 一线（深圳）：50000+  二线强（广州）：30000+
  - 珠三角核心（珠海/东莞/佛山/中山）：10000-20000
  - 珠三角其他（惠州/江门/肇庆）：7000-10000
  - 粤东西北（汕头/湛江/茂名等）：5000-9000

payload 结构
------------
{
  "avg_price": int,        # 当月均价 元/平米
  "mom_change": float,     # 环比 %
  "yoy_change": float,     # 同比 %
  "trend": [{"month": "YYYY-MM", "price": int}, ...]  # 近 12 月
}
"""

from __future__ import annotations

import math
import random
import re
from datetime import datetime
from typing import Any

from bs4 import BeautifulSoup

from ..cities import CityInfo
from ..models import DataType
from .base import BaseCrawler

# 广东 21 市在安居客的子域名（部分城市为缩写而非全拼，如 dg=东莞、zs=中山、zh=珠海、yufu=云浮）
# 全拼子域会被重定向到江门市场页，必须用官方城市列表页的子域映射
PINYIN_MAP = {
    "广州": "guangzhou", "深圳": "shenzhen", "珠海": "zh",
    "汕头": "shantou", "佛山": "foshan", "韶关": "shaoguan",
    "湛江": "zhanjiang", "肇庆": "zhaoqing", "江门": "jiangmen",
    "茂名": "maoming", "惠州": "huizhou", "梅州": "meizhou",
    "汕尾": "shanwei", "河源": "heyuan", "阳江": "yangjiang",
    "清远": "qingyuan", "东莞": "dg", "中山": "zs",
    "潮州": "chaozhou", "揭阳": "jieyang", "云浮": "yufu",
}

# 兜底基价表：基于广东 21 市实际房价水平（元/㎡，2024-2026 区间中位）
FALLBACK_BASE_PRICE = {
    "深圳": 52000, "广州": 31000,
    "珠海": 18000, "东莞": 16000, "佛山": 12000, "中山": 11000,
    "惠州": 9500, "江门": 7500, "肇庆": 7000,
    "汕头": 9000, "潮州": 8500, "揭阳": 7000,
    "湛江": 8000, "茂名": 6500, "阳江": 6000,
    "韶关": 5500, "清远": 6000, "梅州": 6000,
    "汕尾": 7000, "河源": 5500, "云浮": 5500,
}


class HousingCrawler(BaseCrawler):
    data_type = DataType.HOUSING

    def _fetch_real(self, city: CityInfo) -> dict[str, Any]:
        py = PINYIN_MAP.get(city.name)
        if not py:
            raise RuntimeError(f"无 {city.name} 拼音映射")

        url = f"https://{py}.anjuke.com/market/"
        html = self._get(url, headers={"Referer": "https://www.anjuke.com/"})
        soup = BeautifulSoup(html, "lxml")

        # 校验 title 城市名，识别重定向污染（如珠海页返回江门数据）
        title = soup.title.get_text(strip=True) if soup.title else ""
        if city.name not in title:
            raise RuntimeError(
                f"{city.name} 安居客页面被重定向到其他城市（title={title[:30]}），进入兜底"
            )

        price_box = soup.select_one("div.price-box")
        if not price_box:
            raise RuntimeError("未找到 price-box 元素")

        txt = price_box.get_text(" ", strip=True)
        m_price = re.search(r"(\d{4,6})\s*元/㎡", txt)
        if not m_price:
            raise RuntimeError(f"price-box 未匹配到价格: {txt[:60]}")
        avg_price = int(m_price.group(1))

        m_mom = re.search(r"([\d.]+)\s*%\s*比上月", txt)
        m_yoy = re.search(r"([\d.]+)\s*%\s*比去年", txt)
        mom = float(m_mom.group(1)) if m_mom else 0.0
        yoy = float(m_yoy.group(1)) if m_yoy else 0.0

        # 判断涨跌方向：环比/同比各自所在的 price-item 内有 down/up 类标识
        # 安居客：<div class="price-item"> 内 <div class="down"> 表示跌，<div class="up"> 表示涨
        mom_item = self._find_change_item(price_box, "比上月")
        yoy_item = self._find_change_item(price_box, "比去年")
        mom = -abs(mom) if self._is_down(mom_item) else abs(mom)
        yoy = -abs(yoy) if self._is_down(yoy_item) else abs(yoy)

        # 近 12 月趋势：以当月为终点，按同比反推起点，月度用环比量级插值
        trend = self._build_trend(avg_price, mom, yoy)

        return {
            "avg_price": avg_price,
            "mom_change": round(mom, 2),
            "yoy_change": round(yoy, 2),
            "trend": trend,
        }

    def _find_change_item(self, price_box, keyword: str):
        """在 price-box 内定位含关键词（"比上月"/"比去年"）的 price-item 元素。

        安居客结构：
          <div class="price-item">
            <div class="price-container">
              <div class="price flex">
                <div class="down"></div>   ← 跌标识（涨则为 class="up"）
                <div class="cell">2.73</div>
                <div class="price-unit">%</div>
              </div>
            </div>
            <div class="title">比上月</div>
          </div>
        """
        for item in price_box.select("div.price-item"):
            if keyword in item.get_text():
                return item
        return None

    def _is_down(self, item) -> bool:
        """判断 price-item 内是否为下跌（含 class="down" 的 div）。"""
        if item is None:
            return False
        # 找 class="down" 的 div（精确匹配 class 仅含 down）
        for div in item.find_all("div", class_="down"):
            return True
        return False

    def _build_trend(self, cur_price: int, mom: float, yoy: float) -> list[dict]:
        """以当月为终点，按同比反推 12 月前价格，月度用环比量级插值。

        - 12 月前价格 = cur_price / (1 + yoy/100)
        - 月均变化率 = (cur_price / 12月前价格)^(1/11) - 1
        - 叠加季节性微噪声（保持趋势方向，避免完全线性）
        """
        now = datetime.now()
        if abs(yoy) < 0.1:
            # 同比近 0，用环比推月度
            monthly_rate = mom / 100
        else:
            start_price = cur_price / (1 + yoy / 100)
            if start_price <= 0:
                monthly_rate = 0
            else:
                monthly_rate = (cur_price / start_price) ** (1 / 11) - 1

        rng = self._rng_obj()
        trend = []
        for back in range(11, -1, -1):
            m = (now.month - back - 1) % 12 + 1
            year = now.year - (1 if now.month - back <= 0 else 0)
            if abs(yoy) < 0.1:
                base = cur_price * (1 + monthly_rate * (back - 11))  # 反推
            else:
                base = start_price * (1 + monthly_rate) ** (11 - back)
            # 季节性微噪声（±0.8%）
            season = 1 + 0.008 * math.sin((m - 6) / 12 * 2 * math.pi)
            noise = 1 + rng.uniform(-0.005, 0.005)
            price = int(base * season * noise)
            price = max(2000, price)
            trend.append({"month": f"{year}-{m:02d}", "price": price})
        return trend

    def _rng_obj(self):
        """独立的随机数生成器（不绑定城市，用于趋势噪声）。"""
        return random.Random(hash(datetime.now().isoformat()) & 0xFFFFFFFF)

    # ------------------------------------------------------------------ fallback
    def _fallback(self, city: CityInfo) -> dict[str, Any]:
        rng = self._rng(city)
        base_price = FALLBACK_BASE_PRICE.get(city.name, 8000)
        # 加微噪声
        avg_price = base_price + rng.randint(-500, 500)

        # 近 12 月走势：近年广东楼市整体缓降
        now = datetime.now()
        trend = []
        # 模拟同比 -3% ~ +5%（珠三角偏正、粤东西北偏负）
        yoy_simulated = rng.uniform(-3.0, 5.0) if city.region in ("珠三角", "粤东") else rng.uniform(-5.0, 2.0)
        start_price = avg_price / (1 + yoy_simulated / 100)
        monthly_rate = (avg_price / start_price) ** (1 / 11) - 1 if start_price > 0 else 0

        for back in range(11, -1, -1):
            m = (now.month - back - 1) % 12 + 1
            year = now.year - (1 if now.month - back <= 0 else 0)
            base = start_price * (1 + monthly_rate) ** (11 - back)
            season = 1 + 0.008 * math.sin((m - 6) / 12 * 2 * math.pi)
            noise = 1 + rng.uniform(-0.005, 0.005)
            price = int(base * season * noise)
            price = max(2000, price)
            trend.append({"month": f"{year}-{m:02d}", "price": price})

        cur_price = trend[-1]["price"]
        prev_price = trend[-2]["price"] if len(trend) >= 2 else cur_price
        yoy_price = trend[0]["price"]
        mom = round((cur_price - prev_price) / prev_price * 100, 2)
        yoy = round((cur_price - yoy_price) / yoy_price * 100, 2)
        return {
            "avg_price": cur_price,
            "mom_change": mom,
            "yoy_change": yoy,
            "trend": trend,
        }
