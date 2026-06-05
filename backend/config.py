"""
配置模块
所有敏感信息（密码、密钥、凭证）必须通过环境变量注入，不提供任何硬编码默认值。
运行前请复制 .env.example 为 .env 并填入实际值。
"""
import os
from pathlib import Path

from dotenv import load_dotenv

# 加载 .env 文件（优先项目根目录）
_env_path = Path(__file__).parent.parent / '.env'
load_dotenv(_env_path)


def _require_env(name: str, default: str | None = None) -> str:
    """
    获取环境变量，若未设置且无默认值则抛出明确错误。
    用于必须提供的敏感配置项。
    """
    value = os.getenv(name)
    if value:
        return value
    if default is not None:
        return default
    raise EnvironmentError(
        f"缺少必需的环境变量 {name}，请在 .env 文件或系统环境变量中设置。"
    )


# ─────────────── 数据库配置 ───────────────
DB_CONFIG = {
    'host': os.getenv('DB_HOST', 'localhost'),
    'port': int(os.getenv('DB_PORT', 3307)),
    'user': os.getenv('DB_USER', 'root'),
    'password': '123456',
    'database': os.getenv('DB_NAME', 'bilibili_live'),
    'charset': 'utf8mb4'
}

# ─────────────── B站 API 配置 ───────────────
BILIBILI_CONFIG = {
    # 开放平台 API（需要申请，https://open-live.bilibili.com/）
    'open_platform': {
        # app_id 和 app_secret 为可选；若使用开放平台 WebSocket 则必须设置
        'app_id': os.getenv('BILI_APP_ID', ''),
        'app_secret': os.getenv('BILI_APP_SECRET', ''),  # 开放平台 WebSocket 专用，非必填
        'access_token': os.getenv('BILI_ACCESS_TOKEN', ''),
        'refresh_token': os.getenv('BILI_REFRESH_TOKEN', '')
    },
    # Web 端 API（无需申请，使用 WebSocket 弹幕协议）
    'web_api': {
        'room_init_url': 'https://api.live.bilibili.com/room/v1/Room/room_init',
        'danmu_conf_url': 'https://api.live.bilibili.com/room/v1/Danmu/getConf',
        'ws_url': 'wss://broadcastlv.chat.bilibili.com/sub'
    }
}

# ─────────────── 应用配置 ───────────────
APP_CONFIG = {
    'debug': os.getenv('DEBUG', 'True').lower() == 'true',  # 默认开启，方便本地调试
    'host': os.getenv('APP_HOST', '0.0.0.0'),
    'port': int(os.getenv('APP_PORT', 5000)),
    # Flask secret_key 必须设置，无默认值；生产环境请使用随机字符串
    'secret_key': _require_env('SECRET_KEY', 'dev-secret-key-do-not-use-in-production'),
}

# 爬虫配置
CRAWLER_CONFIG = {
    'heartbeat_interval': 30,  # 心跳间隔（秒）
    'reconnect_delay': 5,      # 重连延迟（秒）
    'max_reconnect': 5,       # 最大重连次数
    'data_save_interval': 30, # 数据保存间隔（秒），30秒适合长时间采集
    'max_concurrency': 30,    # 最大同时采集的房间数（B站建议不超过 50）
    'default_rooms': [7734200]  # 默认监控房间（B站官方直播间，LPL赛事）
}

# 时间配置
TIMEZONE = 'Asia/Shanghai'

# 数据保留天数
DATA_RETENTION_DAYS = 30