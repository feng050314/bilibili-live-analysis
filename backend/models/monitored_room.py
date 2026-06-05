"""
监控房间数据模型
持久化用户的监控房间列表，重启后不丢失
"""
import logging
from backend.models.base import BaseModel

logger = logging.getLogger(__name__)


class MonitoredRoomModel(BaseModel):
    """监控房间数据操作类"""

    table_name = 'monitored_rooms'

    def init_table(self):
        """初始化监控房间表"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS monitored_rooms (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    room_id BIGINT NOT NULL UNIQUE COMMENT '房间ID',
                    title VARCHAR(500) DEFAULT '' COMMENT '房间标题',
                    anchor_name VARCHAR(100) DEFAULT '' COMMENT '主播名称',
                    added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '添加时间',
                    INDEX idx_room_id (room_id)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='用户监控的房间列表'
            ''')
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS room_history (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    room_id BIGINT NOT NULL COMMENT '房间ID',
                    title VARCHAR(500) DEFAULT '' COMMENT '房间标题',
                    anchor_name VARCHAR(100) DEFAULT '' COMMENT '主播名称',
                    last_used_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '最近添加时间',
                    use_count INT DEFAULT 1 COMMENT '使用次数',
                    INDEX idx_room_id (room_id),
                    UNIQUE INDEX idx_history_room (room_id)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='历史添加过的房间记录'
            ''')
            conn.commit()
        finally:
            cursor.close()
            conn.close()

    def add(self, room_id: int, title: str = '', anchor_name: str = '') -> bool:
        """添加监控房间（若已存在则更新标题）"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            sql = '''
                INSERT INTO monitored_rooms (room_id, title, anchor_name)
                VALUES (%s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    title = VALUES(title),
                    anchor_name = VALUES(anchor_name)
            '''
            cursor.execute(sql, (room_id, title, anchor_name))
            conn.commit()
            return True
        except Exception as e:
            logger.error(f'添加监控房间失败: {e}')
            return False
        finally:
            cursor.close()
            conn.close()

    # ─────────────── 历史房间管理 ───────────────

    def get_history(self, limit: int = 50):
        """获取历史添加过的房间列表"""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute('''
                SELECT room_id, title, anchor_name, last_used_at, use_count
                FROM room_history
                ORDER BY last_used_at DESC
                LIMIT %s
            ''', (limit,))
            return cursor.fetchall()
        finally:
            cursor.close()
            conn.close()

    def record_history(self, room_id: int, title: str = '', anchor_name: str = ''):
        """记录/更新历史房间（每次添加时调用）"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            sql = '''
                INSERT INTO room_history (room_id, title, anchor_name, use_count)
                VALUES (%s, %s, %s, 1)
                ON DUPLICATE KEY UPDATE
                    title = VALUES(title),
                    anchor_name = VALUES(anchor_name),
                    last_used_at = CURRENT_TIMESTAMP,
                    use_count = use_count + 1
            '''
            cursor.execute(sql, (room_id, title, anchor_name))
            conn.commit()
        finally:
            cursor.close()
            conn.close()

    def remove_history(self, room_id: int) -> bool:
        """从历史记录中删除"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute('DELETE FROM room_history WHERE room_id = %s', (room_id,))
            conn.commit()
            return cursor.rowcount > 0
        except Exception as e:
            logger.error(f'删除历史房间失败: {e}')
            return False
        finally:
            cursor.close()
            conn.close()

    def remove(self, room_id: int) -> bool:
        """移除监控房间"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                'DELETE FROM monitored_rooms WHERE room_id = %s',
                (room_id,)
            )
            conn.commit()
            return cursor.rowcount > 0
        except Exception as e:
            logger.error(f'移除监控房间失败: {e}')
            return False
        finally:
            cursor.close()
            conn.close()

    def get_all(self):
        """获取所有监控房间"""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(
                'SELECT room_id, title, anchor_name, added_at FROM monitored_rooms ORDER BY added_at DESC'
            )
            return cursor.fetchall()
        finally:
            cursor.close()
            conn.close()

    def clear(self) -> int:
        """清空所有监控房间"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute('DELETE FROM monitored_rooms')
            conn.commit()
            return cursor.rowcount
        finally:
            cursor.close()
            conn.close()

    def get_room_ids(self):
        """仅获取房间ID列表"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute('SELECT room_id FROM monitored_rooms')
            return [r[0] for r in cursor.fetchall()]
        finally:
            cursor.close()
            conn.close()
