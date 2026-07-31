# IntelliCity · 广东省城市态势智能分析工具

基于 Python + Tkinter 的桌面应用，聚合广东省 21 个地级市的天气、经济、能源、新闻、房价、人口 6 大维度数据，结合地图可视化、跨城对比与 AI 智能问答，提供一站式城市态势分析。

## 功能特性

- **6 维度数据**：天气与 AQI、经济产业、能源消耗、新闻热点、房价趋势、人口变化
- **广东省地图**：悬停高亮 / 点击切换城市，边界数据自动下载缓存
- **跨城对比**：对任意维度在 21 市间横向对比排名
- **AI 助手**：支持 DeepSeek / 通义千问 / 智谱 GLM / Kimi 等国产大模型，通过 Function Calling 自主查询城市数据并分析
- **实时抓取**：所有维度数据即时抓取，无本地缓存（地图边界除外）

## 项目结构

```
IntelliCity/
├── main.py                  # 启动入口
├── requirements.txt
├── core/
│   ├── cities.py            # 21 市数据
│   ├── models.py            # 数据模型与枚举
│   ├── data_manager.py      # 数据管理器
│   ├── llm_client.py        # LLM 客户端（多模型 / 工具调用）
│   └── crawlers/            # 6 个维度爬虫
│       ├── weather.py
│       ├── economy.py
│       ├── energy.py
│       ├── news.py
│       ├── housing.py
│       └── population.py
├── gui/
│   ├── app.py               # 主窗口
│   ├── panels.py            # 各维度可视化面板 + 地图 + 对比
│   ├── robot_window.py      # AI 助手聊天窗口
│   ├── robot_config_dialog.py
│   └── theme.py             # 主题配色
├── robot/                   # 机器人状态图片
└── cache/                   # 运行时缓存（地图边界）
```

## 快速开始

### 环境要求

- Python 3.10+
- Windows / macOS / Linux

### 安装

```bash
git clone <仓库地址>
cd IntelliCity
pip install -r requirements.txt
```

### 运行

```bash
python main.py
```

### AI 助手配置

1. 启动后点击右上角「AI 助手」按钮
2. 在配置窗口选择模型（DeepSeek / 通义千问 / 智谱 GLM / Kimi 等）
3. 输入对应平台的 API Key
4. 点击「测试连接」→「激活助手」

> API Key 仅保存在内存中，关闭程序后自动清除。

## 技术栈

| 层 | 技术 |
|----|------|
| GUI | Tkinter + ttk + matplotlib |
| 地图 | geopandas + shapely + 阿里云 DataV 边界数据 |
| 爬虫 | requests + BeautifulSoup4 + lxml |
| AI | openai SDK（兼容多家国产模型） |

## 许可证

MIT License
