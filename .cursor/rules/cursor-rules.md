# Cursor Rules — B站直播数据分析系统

> 本文件为 Cursor IDE 的 AI 编程规则，全局指导本项目的所有代码修改。
> 文件路径: `C:\Users\UserX\.cursor\rules\cursor-rules.md`
> 使用方式: 将本文件放置在项目根目录的 `.cursor/rules/` 下，或通过 Cursor Settings > Rules 配置路径。

---

## 1. 项目概述

**项目名称**: B站直播数据分析系统
**技术栈**: Python (Flask) + MySQL + 异步 WebSocket 爬虫 + 原生 HTML/CSS/JS (ECharts)
**定位**: 毕业设计项目，面向主播/MCN机构/运营人员，提供直播间实时数据采集与可视化分析

### 核心数据流

```
B站 WebSocket 实时直播数据
  → async_websocket_client (协议解析)
    → ws_spider (数据缓冲)
      → MySQL (持久化)
        → Flask API (查询接口)
          → 前端 ECharts 图表 / 实时弹幕墙
```

---

## 2. 目录结构规范（环境都在.venv文件夹里，包括python）

```
crawler/                    # 爬虫核心
  async_websocket_client.py  # 异步 WebSocket 客户端（aiohttp + asyncio）
  websocket_client.py        # 同步备用客户端
  protocol.py               # B站弹幕协议解析器
  ws_spider.py              # 爬虫主程序（事件循环 + 数据缓冲）
  ranking_crawler.py        # 排行榜 API 爬虫（requests + ThreadPoolExecutor）
  bilibili_api.py           # B站开放平台 API（HMAC 签名）

backend/                    # Flask 后端
  app.py                    # Flask 应用入口（Blueprint 注册、DB 初始化）
  config.py                 # 全局配置（DB、B站 API、爬虫参数）
  models/                   # 数据访问层（每个表一个 Model，继承 BaseModel）
  routes/                   # Flask Blueprint（每类资源一个文件）
  services/                 # 业务逻辑层（分析服务、数据清洗、词频分析等）

frontend/                   # 前端页面（原生 HTML/CSS/JS，无框架）
  index.html                # 仪表盘
  sessions.html             # 采集会话管理
  analysis.html             # 分析报告
  css/style.css             # 全局样式
  js/
    api.js                  # 统一 API 客户端
    app.js                  # 仪表盘逻辑
    charts/                  # ECharts 图表模块（bar/line/pie）
    pages/                   # 各页面独立逻辑
```

---

## 3. Python 后端规范

### 3.1 API 响应格式

**所有 API 必须遵循以下格式**，禁止返回非标准化响应：

```python
# 成功
return jsonify({
    'code': 200,
    'message': 'success',
    'data': { ... }  # dict 或 list
})

# 错误（区分 4xx/5xx）
return jsonify({
    'code': 400,
    'message': 'xxx 字段不能为空',
    'data': None
}), 400

# 通用错误
return jsonify({
    'code': 500,
    'message': str(e),
    'data': None
}), 500
```

### 3.2 数据模型规范

每个 MySQL 表对应一个 Model 类，放在 `backend/models/` 下：

- **必须**继承 `BaseModel`
- **必须**定义 `table_name` 和 `primary_key`
- **必须**在 `init_table()` 中用 `CREATE TABLE IF NOT EXISTS` 创建表
- **必须**在 `app.py` 的 `create_app()` 中调用 `init_table()`
- **必须**使用北京时区 `pytz.timezone('Asia/Shanghai')` 处理所有时间

```python
class LiveRoomModel(BaseModel):
    table_name = 'live_rooms'

    def init_table(self):
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS live_rooms (
                ...
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        ''')
```

### 3.3 错误处理规范

- 路由层捕获所有异常，返回 `code: 500` 并附带错误信息
- 数据库操作必须使用 `try/finally` 确保游标和连接关闭
- 禁止裸 `except:`，必须指定 `except Exception`
- 异步爬虫回调中使用 `threading.Lock` 保护共享数据

```python
# ✅ 正确
except Exception as e:
    logger.error(f'弹幕处理失败: {e}')

# ❌ 错误
except:
    pass
```

### 3.4 命名规范

| 元素 | 规范 | 示例 |
|---|---|---|
| 类名 | PascalCase | `LiveRoomModel`, `SessionAnalysisService` |
| 函数/变量 | snake_case | `get_overview`, `online_count` |
| 常量 | UPPER_SNAKE_CASE | `HEARTBEAT_REPLY`, `DATA_RETENTION_DAYS` |
| 数据库表/列 | snake_case | `live_rooms`, `online_count` |

### 3.5 注释规范

- 模块顶部用中文三引号写功能说明
- 类和公开方法用中文描述其行为
- 区块分隔使用 `# ─────────────── 区块名 ───────────────` 格式
- **禁止**写显而易见的注释（如 `# 获取数据`）
- **必须**写非显而易见的约束和 trade-off

### 3.6 依赖规范

- 添加 Python 依赖时，更新 `requirements.txt` 并指定版本
- 不引入不必要的依赖
- 优先使用标准库（如 `concurrent.futures`、`threading`）而非额外包

---

## 4. 前端规范

### 4.1 API 客户端规范

所有 API 调用必须通过 `js/api.js` 中的 `api` 对象：

```javascript
// ✅ 正确：使用统一 API 客户端
const res = await api.getSessions({ limit: 200 });
if (res.code !== 200 || !res.data) return;
renderSessions(res.data.sessions || []);

// ❌ 错误：直接 fetch
const res = await fetch('/api/sessions/?limit=200');
```

新增 API 端点时，必须在 `api.js` 中添加对应的命名方法。

### 4.2 图表模块规范

每个 ECharts 图表必须封装为独立模块，遵循以下接口：

```javascript
const barChartModule = {
    chart: null,   // ECharts 实例
    option: null,  // 当前配置

    getDefaultOption() { /* 返回 ECharts option */ },
    async loadData() { /* 获取数据并渲染 */ },
    showEmpty(msg) { /* 无数据占位 */ },
    refresh() { this.loadData(); },
    resize() { this.chart?.resize(); }
};

// 响应式
window.addEventListener('resize', () => barChartModule.resize());
```

### 4.3 数字格式化规范

使用 `formatNumber()` 函数，禁止在模板中直接拼接数字：

```javascript
// ✅ 正确
formatNumber(15000000)  // → 1.5亿
formatNumber(15000)     // → 1.5w
formatNumber(1234)      // → 1,234

// ❌ 错误
`${num / 10000}w`
```

### 4.4 HTML 模板生成规范

列表渲染使用 `.map().join('')` 模式，始终对用户输入做 HTML 转义：

```javascript
tbody.innerHTML = sessions.map(s => `
    <tr>
        <td>${escapeHtml(s.session_name || '未命名')}</td>
    </tr>
`).join('');
```

---

## 5. 爬虫规范

### 5.1 B站 WebSocket 协议

- 心跳请求: `OpCode.HEARTBEAT` (3)，发送频率 25 秒/次
- 心跳回复: `OpCode.HEARTBEAT_REPLY` (2)，**包含在线人数**（前 4 字节 big-endian int）
- 通知消息: `OpCode.NOTIFY` (5)，body 经过 zlib 或 brotli 压缩，需解压后再解析

```python
# ✅ 正确：处理心跳回复
elif op == BilibiliProtocol.OpCode.HEARTBEAT_REPLY:  # = 2
    popularity = int.from_bytes(body[:4], 'big')

# ❌ 错误：用错了 OpCode
elif op == BilibiliProtocol.OpCode.HEARTBEAT:  # = 3，这是发送心跳，不是回复
```

### 5.2 并发控制

- 最大并发 WebSocket 连接数: `max_concurrency = 30`（B站建议不超过 50）
- 使用 `asyncio.Semaphore` 控制并发
- 排行榜爬虫使用 `ThreadPoolExecutor(max_workers=8)` 并发请求
- 数据库操作在异步回调中必须通过 `asyncio.to_thread()` 或同步方式写入

### 5.3 数据缓冲与批量写入

- 在线人数统计: 内存缓冲，定期批量写入 `live_stats_history` 表
- 互动数据（弹幕/礼物等）: 缓冲达到 500 条后批量写入
- 爬虫停止时: 必须调用 `_flush_all_stats()` 确保数据不丢失

### 5.4 爬虫必须后台运行

`BilibiliSpider.start()` 必须在**后台线程**中运行事件循环，**禁止**在 Flask 请求处理函数中同步等待爬虫启动完成：

```python
# ✅ 正确：后台线程
def start(self):
    self._running = True
    t = threading.Thread(target=run_loop, daemon=True, name='BilibiliSpider')
    t.start()  # 立即返回

# ❌ 错误：同步阻塞
self._loop.run_until_complete(self._run())  # 会卡死 Flask 请求
```

---

## 6. 数据库规范

### 6.1 表名与列名

- 全部使用 `snake_case`
- 主键统一命名: `id` (自增) 或 `{table_singular}_id`
- 时间戳字段: `created_at`, `updated_at`, `timestamp`
- 外键: `{related_table_singular}_id`

### 6.2 索引规范

- 主键自动有索引
- 常用查询字段必须加索引: `room_id`, `session_id`, `timestamp`, `interaction_type`
- 字符串字段使用 `VARCHAR`，**禁止**超过 500 字符时使用 `TEXT` 做索引

### 6.3 字符集

- 所有表使用 `utf8mb4` 字符集（支持 emoji）
- 连接时指定 `charset=utf8mb4`

---

## 7. 配置规范

所有配置集中在 `backend/config.py` 中，通过环境变量读取（带默认值）：

```python
DB_CONFIG = {
    'host': os.getenv('DB_HOST', 'localhost'),
    'port': int(os.getenv('DB_PORT', 3307)),
    'user': os.getenv('DB_USER', 'root'),
    'password': os.getenv('DB_PASSWORD', '123456'),
    'database': os.getenv('DB_NAME', 'bilibili_live'),
}

CRAWLER_CONFIG = {
    'heartbeat_interval': 30,     # 心跳间隔(秒)
    'data_save_interval': 30,       # 统计数据保存间隔(秒)
    'max_concurrency': 30,          # 最大并发连接数
    'default_rooms': [7734200],    # 默认监控房间列表
}
```

**禁止**在代码中硬编码配置值。

---

## 8. 安全规范

### 8.1 输入校验

- 所有 URL 参数使用 Flask 的 `type=int` 转换
- 所有 JSON body 使用 `request.get_json() or {}` 并对缺失字段做默认值处理
- 数据库查询使用参数化查询（`%s` 占位符），**禁止**字符串拼接 SQL

```python
# ✅ 正确
cursor.execute('SELECT * FROM live_rooms WHERE room_id = %s', (room_id,))

# ❌ 错误
cursor.execute(f'SELECT * FROM live_rooms WHERE room_id = {room_id}')
```

### 8.2 XSS 防护

前端渲染用户输入时，**必须**使用 `escapeHtml()` 函数：

```javascript
${escapeHtml(userName)}  // ✅ 转义 < > & 等字符
${userName}              // ❌ 直接注入
```

---

## 9. 性能规范

### 9.1 避免阻塞主线程

- 排行榜爬虫 (`get_top_rooms`) 必须在 3 秒内完成，否则会阻塞 Flask 请求
- 使用 `ThreadPoolExecutor` 并发请求，禁止顺序循环大量 HTTP 调用
- 爬虫启动/停止等操作必须在后台线程中执行

### 9.2 数据库连接池

- `backend/models/base.py` 提供了模块级连接池（默认 10 个连接）
- 每次数据库操作必须 `try/finally` 关闭游标和连接
- 禁止在请求处理函数中创建长连接

### 9.3 前端图表渲染

- 使用 `ECharts` 的 `notMerge: true` 选项确保刷新时清除旧数据
- 图表 resize 必须在 `window.addEventListener('resize', ...)` 中处理
- 弹幕墙超过 200 条时清理旧消息，防止内存泄漏

---

## 10. 部署规范

### 10.1 环境变量

| 变量 | 说明 | 默认值 |
|---|---|---|
| `DB_HOST` | MySQL 主机 | localhost |
| `DB_PORT` | MySQL 端口 | 3307 |
| `DB_USER` | 用户名 | root |
| `DB_PASSWORD` | 密码 | 123456 |
| `DB_NAME` | 数据库名 | bilibili_live |

### 10.2 启动命令

```bash
# 后端 API（前台运行）
python backend/app.py

# 后端 API（后台运行，启用调度器）
python backend/app.py --scheduler --serve-frontend

# 前端开发服务器（端口 5000）
python backend/app.py --serve-frontend

# 初始化数据库
python backend/init_db.py
```

---

## 11. 命名速查表

| 含义 | Python | JavaScript | MySQL |
|---|---|---|---|
| 在线人数 | `online_count` | `online` | `online_count INT` |
| 热度/人气 | `popularity` | `popularity` | — |
| 房间 ID | `room_id` | `roomId` / `room_id` | `room_id BIGINT` |
| 弹幕 | `danmu` | `danmu` | `interaction_type='danmu'` |
| 礼物 | `gift` | `gift` | `interaction_type='gift'` |
| 舰长 | `guard` | `guard` | `interaction_type='guard'` |
| 会话 | `session` | `session` | `crawl_sessions` |
| 峰值在线 | `peak_online` | `peakOnline` | `peak_online INT` |
| 互动率 | `interaction_rate` | — | (计算字段) |
| 词频 | `word_freq` | — | (分析结果) |

---

## 12. 常见陷阱与禁止事项

1. **禁止**在 Flask 请求处理函数中同步调用 `spider.start()`，会导致请求卡死
2. **禁止**在异步回调中直接写数据库，必须通过 `asyncio.to_thread()` 或同步方式
3. **禁止**跳过 `DataCleaner.clean_interaction_data()` 直接存储原始弹幕数据
4. **禁止**在 SQL 中拼接用户输入，必须参数化
5. **禁止**用 `OpCode.HEARTBEAT` (3) 处理心跳回复，必须用 `OpCode.HEARTBEAT_REPLY` (2)
6. **禁止**在 HTML 模板中直接渲染未转义的用户输入
7. **禁止**在循环中使用同步阻塞调用（如 `time.sleep`）处理大量数据，使用异步或线程池
8. 爬虫数据持久化必须先入缓冲再批量写库，**禁止**每条数据单独 INSERT
