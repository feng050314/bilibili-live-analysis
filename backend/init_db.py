"""
数据库初始化脚本
"""
import os
import sys
import mysql.connector

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.config import DB_CONFIG
from backend.models.live_room import LiveRoomModel
from backend.models.live_stats import LiveStatsModel
from backend.models.interaction import InteractionModel
from backend.models.crawl_session import CrawlSessionModel
from backend.models.monitored_room import MonitoredRoomModel
from backend.models.voice_transcript import VoiceTranscriptModel

def init_database():
    """初始化数据库和所有表"""
    print("=" * 50)
    print("B站直播数据可视化系统 - 数据库初始化")
    print("=" * 50)
    
    # 首先创建数据库
    try:
        conn = mysql.connector.connect(
            host=DB_CONFIG['host'],
            port=DB_CONFIG['port'],
            user=DB_CONFIG['user'],
            password=DB_CONFIG['password'],
            charset=DB_CONFIG['charset']
        )
        cursor = conn.cursor()
        cursor.execute(f"CREATE DATABASE IF NOT EXISTS {DB_CONFIG['database']} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
        print(f"✓ 数据库 {DB_CONFIG['database']} 创建成功")
        cursor.close()
        conn.close()
    except mysql.connector.Error as e:
        print(f"✗ 数据库创建失败: {e}")
        return False
    
    # 初始化各个表
    try:
        live_room_model = LiveRoomModel()
        live_room_model.init_table()
        print("✓ 直播间表 live_rooms 初始化成功")
        
        live_stats_model = LiveStatsModel()
        live_stats_model.init_table()
        print("✓ 热度历史表 live_stats_history 初始化成功")
        
        interaction_model = InteractionModel()
        interaction_model.init_table()
        print("✓ 互动数据表 live_interactions 初始化成功")

        crawl_session_model = CrawlSessionModel()
        crawl_session_model.init_table()
        print("✓ 采集会话表 crawl_sessions 初始化成功")

        monitored_room_model = MonitoredRoomModel()
        monitored_room_model.init_table()
        print("✓ 监控房间表 monitored_rooms 初始化成功")

        voice_model = VoiceTranscriptModel()
        voice_model.init_table()
        print("✓ 语音转写表 voice_transcripts 初始化成功")

        print("=" * 50)
        print("数据库初始化完成！")
        print("=" * 50)
        return True
        
    except mysql.connector.Error as e:
        print(f"✗ 表初始化失败: {e}")
        return False

if __name__ == '__main__':
    init_database()