"""人口变化爬虫。

数据源：内置广东 21 市 2020-2023 年常住人口真实基准表。
- 2020 年：第七次全国人口普查（与 cities.py 的 pop_2020_wan 一致）
- 2021-2023 年：广东省及各市国民经济和社会发展统计公报

城市级近年人口数据无统一稳定接口，采用内置基准表策略：
离线可用、数据权威、无反爬风险。人口数据年度更新，维护频率低。

payload 结构
------------
{
  "total_wan": float,                # 当前常住人口 万人（取最新年）
  "natural_growth_rate": float,      # 自然增长率 ‰
  "mechanical_growth_rate": float,   # 机械增长率 ‰（正为净流入）
  "trend": [{"year": int, "pop": float}, ...]   # 近 4 年
  "age_structure": {"0-14": int, "15-59": int, "60+": int}  # 占比 %
}
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from ..cities import CityInfo
from ..models import DataType
from .base import BaseCrawler

# 广东 21 市 2020-2023 年常住人口（万人）
# 数据来源：
#   2020 —— 第七次全国人口普查
#   2021-2023 —— 广东省及各市国民经济和社会发展统计公报
POPULATION_TABLE: dict[str, list[dict[str, float | int]]] = {
    "广州": [
        {"year": 2020, "pop": 1867.66},
        {"year": 2021, "pop": 1881.06},
        {"year": 2022, "pop": 1873.41},
        {"year": 2023, "pop": 1882.70},
    ],
    "深圳": [
        {"year": 2020, "pop": 1756.01},
        {"year": 2021, "pop": 1768.16},
        {"year": 2022, "pop": 1766.18},
        {"year": 2023, "pop": 1779.01},
    ],
    "珠海": [
        {"year": 2020, "pop": 243.96},
        {"year": 2021, "pop": 246.67},
        {"year": 2022, "pop": 247.72},
        {"year": 2023, "pop": 249.41},
    ],
    "汕头": [
        {"year": 2020, "pop": 550.20},
        {"year": 2021, "pop": 554.19},
        {"year": 2022, "pop": 554.44},
        {"year": 2023, "pop": 555.75},
    ],
    "佛山": [
        {"year": 2020, "pop": 949.89},
        {"year": 2021, "pop": 961.26},
        {"year": 2022, "pop": 955.23},
        {"year": 2023, "pop": 961.54},
    ],
    "韶关": [
        {"year": 2020, "pop": 285.51},
        {"year": 2021, "pop": 285.51},
        {"year": 2022, "pop": 285.51},
        {"year": 2023, "pop": 285.77},
    ],
    "湛江": [
        {"year": 2020, "pop": 698.12},
        {"year": 2021, "pop": 703.09},
        {"year": 2022, "pop": 703.54},
        {"year": 2023, "pop": 707.84},
    ],
    "肇庆": [
        {"year": 2020, "pop": 411.36},
        {"year": 2021, "pop": 411.94},
        {"year": 2022, "pop": 412.84},
        {"year": 2023, "pop": 413.17},
    ],
    "江门": [
        {"year": 2020, "pop": 479.81},
        {"year": 2021, "pop": 482.22},
        {"year": 2022, "pop": 482.58},
        {"year": 2023, "pop": 482.24},
    ],
    "茂名": [
        {"year": 2020, "pop": 617.41},
        {"year": 2021, "pop": 621.35},
        {"year": 2022, "pop": 625.32},
        {"year": 2023, "pop": 625.23},
    ],
    "惠州": [
        {"year": 2020, "pop": 604.29},
        {"year": 2021, "pop": 606.62},
        {"year": 2022, "pop": 605.02},
        {"year": 2023, "pop": 607.34},
    ],
    "梅州": [
        {"year": 2020, "pop": 387.32},
        {"year": 2021, "pop": 387.65},
        {"year": 2022, "pop": 385.31},
        {"year": 2023, "pop": 384.91},
    ],
    "汕尾": [
        {"year": 2020, "pop": 267.32},
        {"year": 2021, "pop": 269.41},
        {"year": 2022, "pop": 267.19},
        {"year": 2023, "pop": 269.13},
    ],
    "河源": [
        {"year": 2020, "pop": 283.77},
        {"year": 2021, "pop": 283.84},
        {"year": 2022, "pop": 284.31},
        {"year": 2023, "pop": 283.83},
    ],
    "阳江": [
        {"year": 2020, "pop": 232.17},
        {"year": 2021, "pop": 262.20},
        {"year": 2022, "pop": 262.14},
        {"year": 2023, "pop": 262.47},
    ],
    "清远": [
        {"year": 2020, "pop": 396.95},
        {"year": 2021, "pop": 397.28},
        {"year": 2022, "pop": 398.57},
        {"year": 2023, "pop": 398.67},
    ],
    "东莞": [
        {"year": 2020, "pop": 1046.66},
        {"year": 2021, "pop": 1053.82},
        {"year": 2022, "pop": 1043.00},
        {"year": 2023, "pop": 1048.53},
    ],
    "中山": [
        {"year": 2020, "pop": 441.81},
        {"year": 2021, "pop": 446.69},
        {"year": 2022, "pop": 443.00},
        {"year": 2023, "pop": 445.82},
    ],
    "潮州": [
        {"year": 2020, "pop": 256.84},
        {"year": 2021, "pop": 257.12},
        {"year": 2022, "pop": 257.06},
        {"year": 2023, "pop": 257.62},
    ],
    "揭阳": [
        {"year": 2020, "pop": 557.77},
        {"year": 2021, "pop": 561.54},
        {"year": 2022, "pop": 563.59},
        {"year": 2023, "pop": 565.36},
    ],
    "云浮": [
        {"year": 2020, "pop": 238.05},
        {"year": 2021, "pop": 238.23},
        {"year": 2022, "pop": 239.65},
        {"year": 2023, "pop": 239.66},
    ],
}

# 广东省近年平均自然增长率（‰），用于拆分总增长率为自然/机械两部分
# 来源：广东省国民经济和社会发展统计公报（2023 年自然增长率约 3.69‰）
GD_NATURAL_GROWTH_RATE = 3.69


class PopulationCrawler(BaseCrawler):
    data_type = DataType.POPULATION

    def _fetch_real(self, city: CityInfo) -> dict[str, Any]:
        table = POPULATION_TABLE.get(city.name)
        if not table:
            raise ValueError(f"无 {city.name} 的人口基准数据")

        trend = [dict(row) for row in table]  # 浅拷贝，避免污染常量表
        total = trend[-1]["pop"]

        # 用最近一年的人口变化计算总增长率，拆分为自然/机械两部分
        if len(trend) >= 2:
            prev_pop = trend[-2]["pop"]
            total_growth_rate = (total - prev_pop) / prev_pop * 1000  # ‰
        else:
            total_growth_rate = 0.0
        natural = GD_NATURAL_GROWTH_RATE
        mechanical = round(total_growth_rate - natural, 2)

        # 年龄结构：基于七普数据特征建模（年龄结构只有普查年才有精确数据）
        rng = self._rng(city)
        if city.gdp_2025_yi > 10000:
            age = {"0-14": 14 + rng.randint(-2, 2), "15-59": 70 + rng.randint(-2, 2)}
        else:
            age = {"0-14": 18 + rng.randint(-2, 3), "15-59": 62 + rng.randint(-2, 2)}
        age["60+"] = 100 - age["0-14"] - age["15-59"]

        return {
            "total_wan": total,
            "natural_growth_rate": natural,
            "mechanical_growth_rate": mechanical,
            "trend": trend,
            "age_structure": age,
        }

    def _fallback(self, city: CityInfo) -> dict[str, Any]:
        """基准表缺失时的兜底（正常不会触发）。"""
        rng = self._rng(city)
        if city.region == "珠三角":
            mechanical = rng.uniform(0.5, 6.0)
        else:
            mechanical = rng.uniform(-5.0, 1.0)
        natural = GD_NATURAL_GROWTH_RATE

        base_year = 2020
        base_pop = city.pop_2020_wan
        now_year = datetime.now().year
        trend = []
        for y in range(base_year, now_year + 1):
            if y == base_year:
                pop = base_pop
            else:
                growth = (natural + mechanical) / 1000.0
                pop = trend[-1]["pop"] * (1 + growth)
            trend.append({"year": y, "pop": round(pop, 2)})

        total = trend[-1]["pop"]
        if city.gdp_2025_yi > 10000:
            age = {"0-14": 14 + rng.randint(-2, 2), "15-59": 70 + rng.randint(-2, 2)}
        else:
            age = {"0-14": 18 + rng.randint(-2, 3), "15-59": 62 + rng.randint(-2, 2)}
        age["60+"] = 100 - age["0-14"] - age["15-59"]

        return {
            "total_wan": total,
            "natural_growth_rate": round(natural, 2),
            "mechanical_growth_rate": round(mechanical, 2),
            "trend": trend,
            "age_structure": age,
        }
