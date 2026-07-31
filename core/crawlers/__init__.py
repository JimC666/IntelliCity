"""爬虫子包：按数据维度组织，每个模块负责一类数据的抓取与兜底。"""

from .base import BaseCrawler
from .weather import WeatherCrawler
from .economy import EconomyCrawler
from .energy import EnergyCrawler
from .news import NewsCrawler
from .housing import HousingCrawler
from .population import PopulationCrawler

CRAWLERS = {
    "weather": WeatherCrawler,
    "economy": EconomyCrawler,
    "energy": EnergyCrawler,
    "news": NewsCrawler,
    "housing": HousingCrawler,
    "population": PopulationCrawler,
}

__all__ = [
    "BaseCrawler",
    "WeatherCrawler",
    "EconomyCrawler",
    "EnergyCrawler",
    "NewsCrawler",
    "HousingCrawler",
    "PopulationCrawler",
    "CRAWLERS",
]
