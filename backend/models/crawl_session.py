"""
采集会话数据模型
用于追踪每次采集会话的元信息
"""
import logging
from datetime import datetime
from backend.models.base import BaseModel

logger = logging.getLogger(__name__)


class CrawlSessionModel(BaseModel):
    """采集会话数据操作类"""

    table_name = 'crawl_sessions'

    def init_table(self):
        """初始化采集会话表"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS crawl_sessions (
                    id BIGINT AUTO_INCREMENT PRIMARY KEY,
                    session_name VARCHAR(200) DEFAULT '' COMMENT '会话名称',
                    platform VARCHAR(50) DEFAULT 'bilibili' COMMENT '平台：bilibili/douyin/kuaishou',
                    status VARCHAR(20) DEFAULT 'running' COMMENT '状态：running/completed/stopped',
                    room_ids TEXT COMMENT '监控的房间ID列表，JSON数组',
                    started_at TIMESTAMP NULL COMMENT '开始时间',
                    ended_at TIMESTAMP NULL COMMENT '结束时间',
                    duration_seconds INT DEFAULT 0 COMMENT '持续时长（秒）',
                    total_stats_records INT DEFAULT 0 COMMENT '热度记录数',
                    total_danmu INT DEFAULT 0 COMMENT '弹幕总数',
                    total_gifts INT DEFAULT 0 COMMENT '礼物总数',
                    total_guard INT DEFAULT 0 COMMENT '舰长开通总数',
                    total_superchat INT DEFAULT 0 COMMENT '醒目留言总数',
                    peak_online INT DEFAULT 0 COMMENT '峰值在线人数',
                    avg_online INT DEFAULT 0 COMMENT '平均在线人数',
                    notes TEXT COMMENT '备注',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    INDEX idx_status (status),
                    INDEX idx_platform (platform),
                    INDEX idx_started_at (started_at)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='采集会话表'
            ''')
            conn.commit()
        finally:
            cursor.close()
            conn.close()

    def create(self, session_name='', platform='bilibili', room_ids=None):
        """
        创建一个新会话

        Args:
            session_name: 会话名称（可选）
            platform: 平台
            room_ids: 房间ID列表

        Returns:
            session_id (int)
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            import json
            room_ids_json = json.dumps(room_ids or [], ensure_ascii=False)

            if not session_name:
                session_name = f'采集会话_{datetime.now().strftime("%Y%m%d_%H%M%S")}'

            sql = '''
                INSERT INTO crawl_sessions
                    (session_name, platform, status, room_ids, started_at)
                VALUES (%s, %s, %s, %s, NOW())
            '''
            cursor.execute(sql, (session_name, platform, 'running', room_ids_json))
            session_id = cursor.lastrowid

            conn.commit()
            logger.info(f'创建采集会话: id={session_id}, name={session_name}')
            return session_id
        finally:
            cursor.close()
            conn.close()

    def end(self, session_id, status='completed'):
        """
        结束一个会话

        Args:
            session_id: 会话ID
            status: 最终状态
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            sql = '''
                UPDATE crawl_sessions SET
                    status = %s,
                    ended_at = NOW(),
                    duration_seconds = TIMESTAMPDIFF(SECOND, started_at, NOW())
                WHERE id = %s
            '''
            cursor.execute(sql, (status, session_id))
            conn.commit()
            logger.info(f'结束采集会话: id={session_id}, status={status}')
        finally:
            cursor.close()
            conn.close()

    def get_by_id(self, session_id):
        """获取会话详情"""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            sql = 'SELECT * FROM crawl_sessions WHERE id = %s'
            cursor.execute(sql, (session_id,))
            return cursor.fetchone()
        finally:
            cursor.close()
            conn.close()

    def get_all(self, limit=50, status=None):
        """获取所有会话列表"""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            if status:
                sql = 'SELECT * FROM crawl_sessions WHERE status = %s ORDER BY id DESC LIMIT %s'
                cursor.execute(sql, (status, limit))
            else:
                sql = 'SELECT * FROM crawl_sessions ORDER BY id DESC LIMIT %s'
                cursor.execute(sql, (limit,))

            result = cursor.fetchall()

            import json
            for r in result:
                if r.get('room_ids') and isinstance(r['room_ids'], str):
                    try:
                        r['room_ids'] = json.loads(r['room_ids'])
                    except Exception:
                        r['room_ids'] = []

            return result
        finally:
            cursor.close()
            conn.close()

    def update_stats(self, session_id, stats):
        """
        更新会话统计信息

        Args:
            session_id: 会话ID
            stats: dict，包含 total_danmu, total_gifts, total_guard, total_superchat, peak_online, avg_online
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            fields = []
            values = []
            for key in ['total_stats_records', 'total_danmu', 'total_gifts', 'total_guard',
                        'total_superchat', 'peak_online', 'avg_online']:
                if key in stats:
                    fields.append(f'{key} = %s')
                    values.append(stats[key])

            if not fields:
                return

            values.append(session_id)
            sql = f'UPDATE crawl_sessions SET {", ".join(fields)} WHERE id = %s'
            cursor.execute(sql, tuple(values))
            conn.commit()
        finally:
            cursor.close()
            conn.close()

    def delete(self, session_id):
        """删除一个会话（同时删除关联数据）"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            from backend.models.live_stats import LiveStatsModel
            from backend.models.interaction import InteractionModel

            stats_model = LiveStatsModel()
            int_model = InteractionModel()

            cursor.execute('DELETE FROM live_stats_history WHERE session_id = %s', (session_id,))
            cursor.execute('DELETE FROM live_interactions WHERE session_id = %s', (session_id,))
            cursor.execute('DELETE FROM crawl_sessions WHERE id = %s', (session_id,))
            conn.commit()
            logger.info(f'删除采集会话: id={session_id}')
        finally:
            cursor.close()
            conn.close()
