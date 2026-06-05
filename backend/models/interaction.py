"""
互动数据模型
"""
import logging
from backend.models.base import BaseModel

logger = logging.getLogger(__name__)


class InteractionModel(BaseModel):
    """互动数据操作类"""

    table_name = 'live_interactions'

    def init_table(self):
        """初始化互动数据表"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS live_interactions (
                    id BIGINT AUTO_INCREMENT PRIMARY KEY,
                    room_id BIGINT NOT NULL COMMENT '房间ID',
                    session_id BIGINT DEFAULT 0 COMMENT '采集会话ID',
                    interaction_type VARCHAR(50) NOT NULL COMMENT '互动类型：danmu/gift/like/guard/superchat/enter',
                    user_id BIGINT DEFAULT 0 COMMENT '用户ID',
                    user_name VARCHAR(100) DEFAULT '' COMMENT '用户名',
                    content TEXT COMMENT '互动内容',
                    value INT DEFAULT 0 COMMENT '互动值（如礼物价值）',
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    INDEX idx_room_id (room_id),
                    INDEX idx_session_id (session_id),
                    INDEX idx_type (interaction_type),
                    INDEX idx_timestamp (timestamp)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='互动数据表'
            ''')

            try:
                cursor.execute("ALTER TABLE live_interactions ADD COLUMN session_id BIGINT DEFAULT 0")
                logger.info('live_interactions 表已补充 session_id 字段')
            except Exception:
                pass  # 字段已存在

            conn.commit()
        finally:
            cursor.close()
            conn.close()
    
    def insert(self, room_id, interaction_type, user_id=0, user_name='', content='', value=0, session_id=0):
        """插入互动记录"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            sql = '''
                INSERT INTO live_interactions
                    (room_id, session_id, interaction_type, user_id, user_name, content, value)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            '''
            cursor.execute(sql, (room_id, session_id, interaction_type, user_id, user_name, content, value))
            conn.commit()
        finally:
            cursor.close()
            conn.close()
    
    def batch_insert(self, interactions):
        """批量插入互动记录"""
        if not interactions:
            return 0

        conn = self.get_connection()
        cursor = conn.cursor()

        sql = '''
            INSERT INTO live_interactions
                (room_id, session_id, interaction_type, user_id, user_name, content, value)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        '''

        cursor.executemany(sql, interactions)
        affected = cursor.rowcount
        conn.commit()
        cursor.close()
        conn.close()
        return affected
    
    def get_type_counts(self, room_id=None, minutes=60, session_id=None):
        """获取各类型互动数量"""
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
            SELECT
                interaction_type,
                COUNT(*) as count,
                SUM(value) as total_value
            FROM live_interactions
            WHERE {where_clause}
            GROUP BY interaction_type
        '''
        cursor.execute(sql, tuple(params))

        result = cursor.fetchall()
        cursor.close()
        conn.close()
        return result
    
    def get_summary(self, room_id=None):
        """获取互动汇总数据（用于饼状图）"""
        counts = self.get_type_counts(room_id, minutes=60)
        # 排除入场事件，只统计真实互动
        filtered = [item for item in counts if item['interaction_type'] != 'enter']

        total = sum(item['count'] for item in filtered)
        if total == 0:
            return []

        result = []
        for item in filtered:
            result.append({
                'type': item['interaction_type'],
                'name': self._get_type_name(item['interaction_type']),
                'value': item['count'],
                'percentage': round(item['count'] / total * 100, 2)
            })

        return result
    
    def _get_type_name(self, interaction_type):
        """获取互动类型的中文名称"""
        type_names = {
            'danmu': '弹幕',
            'gift': '礼物',
            'like': '点赞',
            'guard': '大航海',
            'superchat': '醒目留言'
        }
        return type_names.get(interaction_type, interaction_type)
    
    def get_top_gifters(self, room_id, limit=10):
        """获取礼物排行榜"""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        
        sql = '''
            SELECT 
                user_id,
                user_name,
                COUNT(*) as gift_count,
                SUM(value) as total_value
            FROM live_interactions 
            WHERE room_id = %s AND interaction_type = 'gift'
            GROUP BY user_id, user_name
            ORDER BY total_value DESC
            LIMIT %s
        '''
        cursor.execute(sql, (room_id, limit))
        
        result = cursor.fetchall()
        cursor.close()
        conn.close()
        return result

    def get_danmu_content(self, session_id=None, room_id=None, danmu_only=True):
        """
        获取弹幕内容列表（供词频分析使用）

        Args:
            session_id: 会话ID（可选）
            room_id: 房间ID（可选）
            danmu_only: 是否仅返回弹幕（True），False 时返回所有有 content 的互动

        Returns:
            list[str]: 弹幕内容字符串列表
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            conditions = []
            params = []

            if danmu_only:
                conditions.append("interaction_type = 'danmu'")
            else:
                conditions.append("content IS NOT NULL AND content != ''")

            if session_id is not None:
                conditions.append('session_id = %s')
                params.append(session_id)
            if room_id is not None:
                conditions.append('room_id = %s')
                params.append(room_id)

            where_clause = ' AND '.join(conditions) if conditions else '1=1'

            sql = f'''
                SELECT content FROM live_interactions
                WHERE {where_clause}
                ORDER BY timestamp ASC
            '''
            cursor.execute(sql, tuple(params))
            return [row[0] for row in cursor.fetchall()]
        finally:
            cursor.close()
            conn.close()

    def get_danmu_with_time(self, session_id):
        """
        获取弹幕内容及时间戳（供关键词趋势分析使用）

        Args:
            session_id: 会话ID

        Returns:
            list[dict]: [{'content': str, 'timestamp': datetime}, ...]
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            sql = '''
                SELECT content, timestamp FROM live_interactions
                WHERE session_id = %s AND interaction_type = 'danmu'
                AND content IS NOT NULL AND content != ''
                ORDER BY timestamp ASC
            '''
            cursor.execute(sql, (session_id,))
            return cursor.fetchall()
        finally:
            cursor.close()
            conn.close()