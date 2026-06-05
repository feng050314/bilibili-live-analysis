"""
热度历史数据模型
"""
import logging
from backend.models.base import BaseModel

logger = logging.getLogger(__name__)


class LiveStatsModel(BaseModel):
    """热度历史数据操作类"""

    table_name = 'live_stats_history'

    def get_count(self, where='', params=()):
        """覆盖基类：默认统计记录总数"""
        return super().get_count(where, params)

    def init_table(self):
        """初始化热度历史表"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS live_stats_history (
                    id BIGINT AUTO_INCREMENT PRIMARY KEY,
                    room_id BIGINT NOT NULL COMMENT '房间ID',
                    session_id BIGINT DEFAULT 0 COMMENT '采集会话ID',
                    online_count INT DEFAULT 0 COMMENT '在线人数',
                    total_watchers BIGINT DEFAULT 0 COMMENT '累计观看人数',
                    like_count INT DEFAULT 0 COMMENT '点赞数',
                    follower_count INT DEFAULT 0 COMMENT '粉丝数',
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '记录时间',
                    INDEX idx_room_id (room_id),
                    INDEX idx_session_id (session_id),
                    INDEX idx_timestamp (timestamp)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='热度历史记录表'
            ''')

            try:
                cursor.execute("ALTER TABLE live_stats_history ADD COLUMN session_id BIGINT DEFAULT 0")
                logger.info('live_stats_history 表已补充 session_id 字段')
            except Exception:
                pass  # 字段已存在

            conn.commit()
        finally:
            cursor.close()
            conn.close()
    
    def insert(self, room_id, online_count=0, total_watchers=0, like_count=0, follower_count=0, session_id=0):
        """插入热度记录"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            sql = '''
                INSERT INTO live_stats_history
                    (room_id, session_id, online_count, total_watchers, like_count, follower_count)
                VALUES (%s, %s, %s, %s, %s, %s)
            '''
            cursor.execute(sql, (room_id, session_id, online_count, total_watchers, like_count, follower_count))
            conn.commit()
        finally:
            cursor.close()
            conn.close()
    
    def get_history(self, room_id, minutes=60, session_id=None):
        """获取指定房间的历史记录（默认60分钟）"""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)

        conditions = []
        params = []

        if room_id:
            conditions.append('room_id = %s')
            params.append(room_id)
        if session_id is not None:
            conditions.append('session_id = %s')
            params.append(session_id)
        if minutes > 0:
            conditions.append('timestamp > DATE_SUB(NOW(), INTERVAL %s MINUTE)')
            params.append(minutes)

        where_clause = ' AND '.join(conditions) if conditions else '1=1'

        sql = f'''
            SELECT * FROM live_stats_history
            WHERE {where_clause}
            ORDER BY timestamp ASC
        '''
        cursor.execute(sql, tuple(params))

        result = cursor.fetchall()
        cursor.close()
        conn.close()
        return result
    
    def get_trend_data(self, room_id, points=20):
        """获取趋势数据（用于折线图），返回最新的 points 条记录"""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)

        sql = '''
            SELECT
                DATE_FORMAT(timestamp, '%%Y-%%m-%%d %%H:%%i:00') as time_key,
                online_count as avg_online,
                online_count as max_online,
                total_watchers as avg_total
            FROM live_stats_history
            WHERE room_id = %s
            ORDER BY timestamp DESC
            LIMIT %s
        '''
        cursor.execute(sql, (room_id, points))

        result = cursor.fetchall()
        cursor.close()
        conn.close()

        result.reverse()
        return result
    
    def get_category_stats(self):
        """获取各分类的平均热度（仅返回有热度数据的分类）"""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)

        sql = '''
            SELECT
                TRIM(lr.category) as category,
                COUNT(DISTINCT ls.room_id) as room_count,
                MAX(ls.online_count) as max_online,
                AVG(ls.online_count) as avg_online
            FROM live_rooms lr
            INNER JOIN live_stats_history ls ON lr.room_id = ls.room_id
            WHERE lr.category IS NOT NULL AND TRIM(lr.category) != ''
            GROUP BY TRIM(lr.category)
            HAVING room_count > 0
            ORDER BY avg_online DESC
            LIMIT 15
        '''
        cursor.execute(sql)

        result = cursor.fetchall()
        cursor.close()
        conn.close()
        return result
    
    def cleanup_old_data(self, days=30):
        """清理旧数据"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        sql = 'DELETE FROM live_stats_history WHERE timestamp < DATE_SUB(NOW(), INTERVAL %s DAY)'
        cursor.execute(sql, (days,))
        
        affected = cursor.rowcount
        conn.commit()
        cursor.close()
        conn.close()
        return affected