"""广东省 21 个地级市的元数据登记表。

包含城市中文名、拼音、行政层级、经纬度（粗略）以及若干基础统计，
供 GUI 展示与爬虫构造 URL 时使用。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CityInfo:
    """单个城市的基础信息。"""

    name: str          # 中文城市名，如「广州」
    pinyin: str        # 拼音（小写无空格），如「guangzhou」
    province: str = "广东"
    region: str = ""   # 经济区划：珠三角 / 粤东 / 粤西 / 粤北
    lon: float = 0.0   # 经度（粗略市中心）
    lat: float = 0.0   # 纬度
    # 2020 七普常住人口（万人），用作人口爬虫失败时的基线
    pop_2020_wan: float = 0.0
    # 2025 年 GDP（亿元），用作能源/经济基线
    # 数据来源：广东 21 地市 2025 年经济数据公告（2026 年 2 月发布）
    gdp_2025_yi: float = 0.0


# 广东省 21 个地级市
GUANGDONG_CITIES: tuple[CityInfo, ...] = (
    CityInfo("广州", "guangzhou", region="珠三角", lon=113.26, lat=23.13, pop_2020_wan=1867.66, gdp_2025_yi=32039.46),
    CityInfo("深圳", "shenzhen", region="珠三角", lon=114.06, lat=22.55, pop_2020_wan=1756.01, gdp_2025_yi=38731.80),
    CityInfo("珠海", "zhuhai",   region="珠三角", lon=113.58, lat=22.27, pop_2020_wan=243.96,  gdp_2025_yi=4573.10),
    CityInfo("汕头", "shantou",  region="粤东",   lon=116.68, lat=23.35, pop_2020_wan=550.20,  gdp_2025_yi=3023.83),
    CityInfo("佛山", "foshan",   region="珠三角", lon=113.12, lat=23.02, pop_2020_wan=949.89,  gdp_2025_yi=13157.35),
    CityInfo("韶关", "shaoguan", region="粤北",   lon=113.60, lat=24.81, pop_2020_wan=285.51,  gdp_2025_yi=1705.01),
    CityInfo("湛江", "zhanjiang",region="粤西",   lon=110.36, lat=21.27, pop_2020_wan=698.12,  gdp_2025_yi=3952.94),
    CityInfo("肇庆", "zhaoqing", region="珠三角", lon=112.47, lat=23.05, pop_2020_wan=411.36,  gdp_2025_yi=2974.84),
    CityInfo("江门", "jiangmen", region="珠三角", lon=113.08, lat=22.58, pop_2020_wan=479.81,  gdp_2025_yi=4293.91),
    CityInfo("茂名", "maoming",  region="粤西",   lon=110.93, lat=21.66, pop_2020_wan=617.41,  gdp_2025_yi=4106.40),
    CityInfo("惠州", "huizhou",  region="珠三角", lon=114.41, lat=23.11, pop_2020_wan=604.29,  gdp_2025_yi=6363.66),
    CityInfo("梅州", "meizhou",  region="粤东",   lon=116.12, lat=24.29, pop_2020_wan=387.32,  gdp_2025_yi=1583.23),
    CityInfo("汕尾", "shanwei",  region="粤东",   lon=115.37, lat=22.79, pop_2020_wan=267.32,  gdp_2025_yi=1546.30),
    CityInfo("河源", "heyuan",   region="粤北",   lon=114.70, lat=23.74, pop_2020_wan=283.77,  gdp_2025_yi=1434.57),
    CityInfo("阳江", "yangjiang",region="粤西",   lon=111.98, lat=21.86, pop_2020_wan=232.17,  gdp_2025_yi=1671.22),
    CityInfo("清远", "qingyuan", region="粤北",   lon=113.06, lat=23.68, pop_2020_wan=396.95,  gdp_2025_yi=2317.47),
    CityInfo("东莞", "dongguan", region="珠三角", lon=113.74, lat=23.05, pop_2020_wan=1046.66, gdp_2025_yi=12760.20),
    CityInfo("中山", "zhongshan",region="珠三角", lon=113.39, lat=22.52, pop_2020_wan=441.81,  gdp_2025_yi=4260.56),
    CityInfo("潮州", "chaozhou", region="粤东",   lon=116.63, lat=23.66, pop_2020_wan=256.84,  gdp_2025_yi=1452.17),
    CityInfo("揭阳", "jieyang",  region="粤东",   lon=116.37, lat=23.55, pop_2020_wan=557.77,  gdp_2025_yi=2553.75),
    CityInfo("云浮", "yunfu",    region="粤北",   lon=112.04, lat=22.93, pop_2020_wan=238.05,  gdp_2025_yi=1344.87),
)


def get_city_by_name(name: str) -> CityInfo | None:
    """按中文名查找城市信息。"""
    for c in GUANGDONG_CITIES:
        if c.name == name:
            return c
    return None
