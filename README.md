# B站直播数据可视化系统

基于 B站开放平台 API + WebSocket 协议分析的双源混合数据采集架构，实现直播数据分析与可视化系统。

**目标用户**：B站主播、MCN机构、直播运营人员、学术研究者
**核心价值**：从海量弹幕数据中提取有价值的信息，帮助用户理解观众行为、评估直播效果、优化内容策略

## 技术栈

| 层级 | 技术选型 | 说明 |
|------|----------|------|
| 实时数据 | 异步 WebSocket（B站协议分析） | 实时弹幕、礼物、舰长、醒目留言、入场事件 |
| 并发采集 | asyncio + aiohttp | 单线程事件循环管理多房间连接 |
| 后端 | Python Flask (MVC) + MySQL 连接池 | 数据存储与 REST API |
| 实时推送 | Server-Sent Events (SSE) | 弹幕实时推送到前端 |
| 数据分析 | jieba 分词 + snownlp/BosonNLP | 词频统计、弹幕情感分析 |
| 语音转写 | FFmpeg + faster-whisper | 直播音频采集与中文 ASR 转写 |
| 前端 | HTML/JS + ECharts + echarts-wordcloud | 可视化展示 |
| 定时更新 | APScheduler | 数据持久化与清理 |

## 项目结构

```
graduation_project/
├── backend/                          # Flask 后端
│   ├── app.py                        # Flask 应用入口（Blueprint 注册、DB 自动初始化）
│   ├── config.py                     # 全局配置（DB、B站 API、爬虫参数）
│   ├── scheduler.py                  # APScheduler 定时任务调度器
│   ├── init_db.py                    # 数据库初始化脚本
│   ├── fix_session_stats.py          # 修复会话统计数据工具
│   ├── models/                       # 数据访问层（每个表一个 Model）
│   │   ├── base.py                  # 连接池管理 + 通用 CRUD 基类
│   │   ├── live_room.py             # 直播间基础信息
│   │   ├── live_stats.py            # 热度历史数据
│   │   ├── interaction.py           # 互动数据（弹幕/礼物/舰长/醒目留言/入场）
│   │   ├── monitored_room.py        # 监控房间持久化
│   │   ├── crawl_session.py         # 采集会话管理
│   │   └── voice_transcript.py      # 语音转写数据
│   ├── routes/                       # Flask Blueprint（每类资源一个文件）
│   │   ├── lives.py                 # 直播间信息查询
│   │   ├── stats.py                # 统计数据查询
│   │   ├── crawl.py                # 爬虫控制 + SSE 实时推送 + 排行榜采集
│   │   ├── sessions.py             # 采集会话 CRUD
│   │   ├── analysis.py             # 会话级深度数据分析
│   │   ├── word.py                 # 弹幕词频分析
│   │   └── voice.py                # 语音-弹幕话题对齐分析
│   ├── services/                    # 业务逻辑层
│   │   ├── db_utils.py             # 数据库连接池 + 重试装饰器
│   │   ├── data_cleaner.py         # 数据清洗服务
│   │   ├── stats_service.py        # 统计计算服务
│   │   ├── sentiment_analyzer.py    # 弹幕情感分析器（5 层判断策略）
│   │   ├── session_analysis.py     # 会话多维度分析服务
│   │   ├── word_analyzer.py        # 弹幕词频分析服务（jieba 分词）
│   │   └── voice_danmu_alignment.py # 语音-弹幕话题对齐分析服务
│   ├── scripts/                      # 工具脚本
│   │   ├── gen_mock_voice_data.py   # 模拟语音转写数据生成脚本
│   │   └── backfill_room_info.py    # 批量回填直播间基础信息脚本
│   └── dicts/                        # 词典文件
│       ├── boson_sentiment.txt     # BosonNLP 情感词典（需手动下载）
│       └── README.md                # 词典下载说明
├── crawler/                           # 数据采集模块
│   ├── __init__.py
│   ├── protocol.py                   # B站弹幕协议解析器（二进制包打包/解包）
│   ├── websocket_client.py          # WebSocket 客户端（同步/多线程版）
│   ├── async_websocket_client.py   # WebSocket 客户端（异步版，主力使用）
│   ├── ws_spider.py                 # 爬虫主程序（异步并发 + 数据缓冲 + SSE 推送）
│   ├── bilibili_api.py             # B站开放平台 API（HMAC-SHA256 签名）
│   ├── ranking_crawler.py          # 排行榜爬虫（多源聚合：搜索 API + 推荐列表）
│   └── voice_capture.py            # 语音采集与 ASR 转写（FFmpeg + faster-whisper）
├── frontend/                         # 前端页面
│   ├── index.html                   # 仪表盘（数据概览、图表、热门排行、实时弹幕墙）
│   ├── analysis.html               # 分析报告页（会话选择、深度分析图表）
│   ├── sessions.html               # 采集记录页（一键全站采集、会话列表）
│   ├── monitor.html                 # 监控房间管理页（实时状态监控）
│   ├── css/
│   │   └── style.css               # 全局样式
│   └── js/
│       ├── api.js                  # 统一 API 客户端
│       ├── app.js                  # 仪表盘逻辑 + SSE 弹幕流 + 自动刷新
│       ├── charts/                 # ECharts 图表模块
│       │   ├── bar.js             # 分类热度柱状图
│       │   ├── line.js            # 热度变化折线图
│       │   └── pie.js             # 互动数据饼状图
│       └── pages/                 # 分页面逻辑
│           ├── analysis.js        # 分析报告页逻辑
│           ├── sessions.js        # 采集记录页逻辑
│           └── monitor.js         # 监控房间管理页逻辑
├── boson_temp/                       # 原始情感词典素材（参考）
│   └── 情感极性词典/
│       ├── 程度副词.txt
│       ├── 否定词.txt
│       ├── 负面情绪词.txt
│       └── 正面情绪词.txt
├── .cursor/rules/                    # Cursor IDE AI 编程规则
│   └── cursor-rules.md
└── requirements.txt
```

## 快速开始

### 1. 创建虚拟环境并安装依赖

```bash
# 创建虚拟环境（Python 3.10+ 推荐）
python -m venv .venv

# 激活虚拟环境
# Windows:
.venv\Scripts\activate
# Linux/Mac:
source .venv/bin/activate

# 安装依赖
pip install -r requirements.txt
```

### 2. 下载 BosonNLP 情感词典（如需情感分析功能）

情感分析模块依赖 BosonNLP 情感词典，需要手动下载：

```bash
# 下载地址：
# https://raw.githubusercontent.com/flingjie/words_image/master/sentiment/BosonNLP_sentiment_score.txt

# 下载后保存到：
# backend/dicts/boson_sentiment.txt
```

或者访问 `backend/dicts/README.md` 查看详细说明。

### 3. 配置环境变量

复制环境变量模板文件，填入实际值：

```bash
copy .env.example .env
```

编辑 `.env` 文件，填入以下必填项：

| 配置项 | 说明 |
|--------|------|
| `DB_PASSWORD` | MySQL 密码（必填） |
| `SECRET_KEY` | Flask 加密密钥（必填），可使用 `python -c "import secrets; print(secrets.token_hex(32))"` 生成 |
| `BILI_APP_SECRET` | B站开放平台密钥（可选，不影响 WebSocket 弹幕采集） |

其余配置均有默认值，可按需覆盖。`DEBUG` 默认为 `true`，生产环境请设为 `false`。

或通过系统环境变量导出：

```bash
$env:DB_PASSWORD="你的密码"
$env:SECRET_KEY="你的随机密钥"
$env:DEBUG="true"
```

### 4. 初始化数据库

```bash
.venv\Scripts\python.exe backend\init_db.py
```

预期输出：

```
==================================================
|B站直播数据可视化系统 - 数据库初始化
==================================================
✓ 数据库 bilibili_live 创建成功
✓ 直播间表 live_rooms 初始化成功
✓ 热度历史表 live_stats_history 初始化成功
✓ 互动数据表 live_interactions 初始化成功
✓ 监控房间表 monitored_rooms 初始化成功
✓ 采集会话表 crawl_sessions 初始化成功
==================================================
数据库初始化完成！
==================================================
```

### 5. 启动系统

```bash
# 一体化启动（后端 API + 前端页面 + 定时调度器）
.venv\Scripts\python.exe backend\app.py --scheduler --serve-frontend

# 仅后端 API（前后端分离模式）
.venv\Scripts\python.exe backend\app.py

# 仅后端 API + 定时调度器
.venv\Scripts\python.exe backend\app.py --scheduler
```

启动后访问 http://127.0.0.1:5000 即可使用前端界面。

### 6. 验证系统（可选）

```bash
# 系统功能测试（需要先启动服务）
.venv\Scripts\python.exe backend\test_system.py
```

## 页面说明

系统包含四个页面，通过顶部导航栏切换：

### 仪表盘（index.html）

- **数据概览卡片**：正在直播数、累计观看人数、互动总数、最后更新时间
- **分类热度柱状图**：各分区平均/峰值在线人数对比
- **热度趋势折线图**：选择直播间查看实时热度变化
- **互动数据饼图**：弹幕/礼物/入场等互动类型占比
- **TOP 10 热门房间**：排名表格，含主播、标题、分类、实时在线人数
- **实时弹幕墙**：通过 SSE 实时显示弹幕、礼物、舰长、醒目留言、入场事件
- **监控房间管理**：添加/移除监控房间，一键清空，全站采集（从排行榜拉取房间）

### 采集记录（sessions.html）

- **一键全站采集**：选择 Top N 房间数量（10/20/30/50/100/200），命名会话，自动从 B站排行榜拉取房间并开始采集
- **采集预览**：点击"开始采集"前显示排行榜房间预览列表
- **会话列表**：显示所有采集会话，支持搜索/筛选，含状态徽章、统计数据、操作按钮

### 监控房间（monitor.html）

- **实时房间列表**：展示所有监控房间的实时状态（房间号、主播、在线人数、弹幕密度）
- **会话关联**：选择当前监控房间关联的采集会话
- **一键启停**：快速开始/停止监控，支持批量操作

### 分析报告（analysis.html）

选择任意采集会话后，展示该会话的完整分析报告：

- **会话概览**：时长、峰值在线、弹幕/礼物/舰长数、互动率、互动指数、综合评分、情感得分、正面率
- **热度趋势图**：分钟级热度曲线，支持数据缩放
- **弹幕词云**：高频词可视化（echarts-wordcloud）
- **互动类型分布**：饼图展示各类型占比
- **弹幕情感分布**：正面/中性/负面占比饼图
- **情感变化趋势**：情感得分折线 + 正面/负面弹幕堆叠柱状图，含阈值参考线
- **礼物排行榜**：TOP 10 礼物用户
- **房间横向对比**：多房间的峰值/平均在线、弹幕数对比表
- **异常事件检测**：热度暴涨/暴跌、弹幕暴增、情感负面告警卡片
- **情感样例展示**：正面/中性/负面弹幕典型样例
- **用户画像**：参与度分布、发言长度分布、时段活跃分布、付费用户分析、弹幕活跃用户排行
- **语音-弹幕话题对齐分析**：语音概览（片段数/总时长/平均语速）、话题重叠率与扩散率柱状图、对齐明细表（时间窗口/主播话题词/弹幕话题词/重叠率/扩散率/情感对比）、话题爆发时间线

## API 接口

### 健康检查

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/health` | GET | 健康检查 |

### 直播间

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/lives/` | GET | 获取直播列表（支持 `live_only`、`limit` 参数） |
| `/api/lives/<room_id>` | GET | 获取指定直播间信息 |
| `/api/lives/top` | GET | 获取热门直播间 TOP |
| `/api/lives/with-stats` | GET | 获取有热度统计数据的直播间（用于下拉选择） |
| `/api/lives/<room_id>/history` | GET | 获取指定房间热度历史（支持 `minutes` 参数） |

### 统计数据

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/stats/category` | GET | 分类热度数据（柱状图） |
| `/api/stats/trend/<room_id>` | GET | 热度变化趋势（折线图，支持 `points` 参数） |
| `/api/stats/interaction` | GET | 互动数据（饼状图，支持 `room_id`、`minutes`） |
| `/api/stats/top` | GET | TOP10 热门主播（仅返回有统计数据的房间） |
| `/api/stats/summary` | GET | 系统总览数据 |

### 爬虫控制

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/crawl/trigger` | POST | 触发爬虫采集（兼容旧接口） |
| `/api/crawl/stop` | POST | 停止爬虫 |
| `/api/crawl/status` | GET | 获取爬虫状态（含队列大小） |
| `/api/crawl/rooms` | GET | 获取监控房间列表（含实时数据） |
| `/api/crawl/rooms` | POST | 添加监控房间 |
| `/api/crawl/rooms/<room_id>` | DELETE | 移除指定监控房间 |
| `/api/crawl/rooms` | DELETE | 清空所有监控房间 |
| `/api/crawl/stream` | GET | **SSE 实时弹幕推送流**（EventSource 订阅） |
| `/api/crawl/rankings` | GET | 获取 B站排行榜（支持 `top_n` 参数） |
| `/api/crawl/rankings/full` | GET | 获取完整排行榜（全平台 + 各分类） |
| `/api/crawl/startSession` | POST | 新建采集会话并启动爬虫（推荐，支持 `monitor`/`ranking` 两种模式） |

### 采集会话

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/sessions/` | GET | 获取会话列表（支持 `limit`、`status` 参数） |
| `/api/sessions/` | POST | 创建采集会话 |
| `/api/sessions/<session_id>` | GET | 获取会话详情 |
| `/api/sessions/<session_id>/end` | POST | 结束会话 |
| `/api/sessions/<session_id>` | DELETE | 删除会话及关联数据 |

### 会话分析

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/analysis/session/<session_id>` | GET | 完整分析报告 |
| `/api/analysis/session/<session_id>/overview` | GET | 会话概览数据 |
| `/api/analysis/session/<session_id>/trend` | GET | 热度变化趋势 |
| `/api/analysis/session/<session_id>/interaction` | GET | 互动分析（含词频统计） |
| `/api/analysis/session/<session_id>/rooms` | GET | 房间横向对比 |
| `/api/analysis/session/<session_id>/anomaly` | GET | 异常事件检测 |
| `/api/analysis/session/<session_id>/sentiment` | GET | 弹幕情感分析（分布 + 样例） |
| `/api/analysis/session/<session_id>/sentiment/trend` | GET | 情感变化趋势 |
| `/api/analysis/session/<session_id>/user-profile` | GET | 用户画像分析 |

### 词频分析

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/word/top-words` | GET | 获取弹幕高频词统计 |
| `/api/word/word-trend` | GET | 获取关键词趋势 |
| `/api/word/word-cloud` | GET | 获取词云数据 |

### 语音-弹幕话题对齐分析

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/analysis/session/<session_id>/voice/status` | GET | 语音采集状态 |
| `/api/analysis/session/<session_id>/voice/overview` | GET | 语音转写概览（片段数/总时长/平均语速） |
| `/api/analysis/session/<session_id>/voice/alignment` | GET | 话题对齐分析（核心 API） |
| `/api/analysis/session/<session_id>/voice/recent` | GET | 最近 N 条转写文本预览 |

## 数据说明

系统使用两条数据采集路线：

1. **Web 端弹幕协议**（无需申请）— 直接连接 `wss://broadcastlv.chat.bilibili.com/sub`，无需开放平台密钥即可正常采集弹幕和热度数据
2. **B站开放平台 API**（需要申请）— https://open-live.bilibili.com/，需要通过 HMAC-SHA256 签名认证获取 access_token，可获取更丰富的数据（注意：应用完成上传前仅能获取本人直播间的数据）

**并发采集能力**：使用 asyncio 事件循环 + Semaphore(max_concurrency=30) 单线程管理多房间 WebSocket 连接，最多同时监控 30 个房间。

**采集数据类型**：弹幕(DANMU_MSG)、礼物(SEND_GIFT)、舰长(GUARD_BUY)、醒目留言(SUPER_CHAT_MESSAGE)、用户入场(INTERACT_WORD)、热度值(ROOM_REAL_TIME_INFO_UPDATE)。

## 定时任务

系统通过 APScheduler 管理以下定时任务：

- **每 30 秒**：调用爬虫实例的 `_flush_all_stats()` 批量保存热度统计数据和互动数据到数据库
- **每天凌晨 3 点**：调用 `LiveStatsModel.cleanup_old_data()` 清理超过 30 天的历史数据

## 情感分析机制

弹幕情感分析采用五层判断策略，优先级从高到低：

1. **颜文字检测** — www/233/hhhh（笑）→ 正面；555/QAQ/TAT（哭）→ 负面
2. **谐音梗/缩写词检测** — 内置 50+ 网络缩写情感分数（yyds、xswl、awsl、emo 等）
3. **B站专用词典** — 5 档强度分级（STRONG_POSITIVE/MEDIUM_POSITIVE/WEAK_POSITIVE/NEGATIVE），含否定反转逻辑
4. **BosonNLP 词典** — 外部词典，延迟加载，线程安全，需要手动下载到 `backend/dicts/boson_sentiment.txt`
5. **SnowNLP 兜底** — snownlp 自然语言处理库，作为最后兜底方案

**分数语义**：0~1，越接近 1 越正面。阈值：>=0.65 正面，<=0.38 负面，中间中性。

## 系统亮点

1. **双源混合数据采集**：同时利用 B站官方开放平台 API 和协议分析获取数据
2. **异步并发采集**：asyncio 单线程事件循环管理多房间 WebSocket 连接，资源占用低
3. **实时数据管道**：WebSocket 长连接 + 定时轮询的混合实时方案
4. **B站协议解析**：自定义二进制协议解析器（16字节包头 + zlib/Brotli 压缩），理解 WebSocket 实时通信底层原理
5. **SSE 实时推送**：弹幕/礼物/舰长事件实时推送到前端弹幕墙，无轮询开销
6. **会话级分析**：每次采集为独立会话，支持会话间对比和历史分析
7. **弹幕情感分析**：五层判断策略，识别观众正面/中性/负面态度
8. **用户画像分析**：分析观众参与度、发言长度、时段分布、活跃用户排行
9. **异常事件检测**：自动检测热度暴涨/暴跌、弹幕暴增、情感负面等异常
10. **一鍵全站采集**：从 B站排行榜自动拉取 Top N 直播间，无需手动输入房间号
11. **语音-弹幕话题对齐分析**：FFmpeg 音频采集 + faster-whisper ASR 转写 + 30秒窗口话题对齐，量化话题重叠、扩散与分化
12. **轻量级 MVC**：简洁架构，易于理解和维护

## 发展阶段

### 第一阶段：基础功能（已完成）

- 弹幕、礼物、舰长实时采集
- 热度趋势可视化
- 互动类型占比分析
- 多房间监控管理
- 会话数据隔离存储

### 第二阶段：内容分析（已完成）

- 弹幕高频词统计
- 弹幕词云图可视化
- 互动指数计算（弹幕密度）
- 礼物价值排行榜

### 第三阶段：智能分析（已完成）

- 弹幕情感分析（正面/负面/中性）
- 情感变化趋势曲线
- 热度异常预警
- 用户行为画像
- 多维评估模型（雷达图）
- **语音-弹幕话题对齐分析**（30秒窗口话题重叠/扩散/爆发点检测）

### 第四阶段：高级功能（远期）

- 多直播间横向竞品对比
- 直播效果预测模型
- 数据导出（CSV/Excel/PDF 报告）
- API 开放（供第三方调用）

## 论文支撑

| 功能点 | 对应论文章节 | 状态 |
|--------|-------------|------|
| 系统架构设计 | 第三章 系统设计 | 已完成 |
| 数据采集模块 | 3.2 数据采集层 | 已完成 |
| 可视化展示 | 3.3 数据展示层 | 已完成 |
| 词频统计分析 | 4.2 词频分析算法 | 已完成 |
| 情感分析 | 4.3 情感分析算法 | 已完成 |
| 用户画像分析 | 4.4 用户画像算法 | 已完成 |
| 异常检测 | 4.5 异常检测算法 | 已完成 |
| 多维评估模型 | 4.6 评估模型设计 | 已完成 |
| **语音-弹幕话题对齐分析** | **5.6 语音话题对齐分析模块** | **已完成** |
