"""
直播间数据模型
"""
import logging
from backend.models.base import BaseModel

logger = logging.getLogger(__name__)


class LiveRoomModel(BaseModel):
    """直播间数据操作类"""

    table_name = 'live_rooms'

    def init_table(self):
        """初始化直播间表"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS live_rooms (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    room_id BIGINT NOT NULL UNIQUE COMMENT '真实房间ID',
                    short_id INT DEFAULT 0 COMMENT '短房间号',
                    title VARCHAR(500) DEFAULT '' COMMENT '房间标题',
                    anchor_name VARCHAR(100) DEFAULT '' COMMENT '主播名称',
                    anchor_uid BIGINT DEFAULT 0 COMMENT '主播UID',
                    category VARCHAR(100) DEFAULT '' COMMENT '直播分类',
                    cover_url VARCHAR(500) DEFAULT '' COMMENT '封面URL',
                    live_status INT DEFAULT 0 COMMENT '直播状态 0:未开播 1:直播中 2:轮播',
                    online_count INT DEFAULT 0 COMMENT '当前在线人数',
                    total_watchers BIGINT DEFAULT 0 COMMENT '累计观看人数',
                    followers INT DEFAULT 0 COMMENT '粉丝数',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    INDEX idx_room_id (room_id),
                    INDEX idx_anchor_uid (anchor_uid),
                    INDEX idx_category (category),
                    INDEX idx_live_status (live_status)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='直播间信息表'
            ''')
            conn.commit()
        finally:
            cursor.close()
            conn.close()
    
    def insert_or_update(self, room_data):
        """插入或更新直播间数据"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            sql = '''
                INSERT INTO live_rooms
                    (room_id, short_id, title, anchor_name, anchor_uid, category,
                     cover_url, live_status, online_count, total_watchers, followers)
                VALUES
                    (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    title = VALUES(title),
                    anchor_name = VALUES(anchor_name),
                    category = VALUES(category),
                    live_status = VALUES(live_status),
                    online_count = VALUES(online_count),
                    total_watchers = VALUES(total_watchers),
                    updated_at = CURRENT_TIMESTAMP
            '''
            cursor.execute(sql, (
                room_data.get('room_id', 0),
                room_data.get('short_id', 0),
                room_data.get('title', ''),
                room_data.get('anchor_name', ''),
                room_data.get('anchor_uid', 0),
                room_data.get('category', ''),
                room_data.get('cover_url', ''),
                room_data.get('live_status', 0),
                room_data.get('online_count', 0),
                room_data.get('total_watchers', 0),
                room_data.get('followers', 0)
            ))
            conn.commit()
        finally:
            cursor.close()
            conn.close()

    def batch_insert_or_update(self, rooms_data):
        """批量插入或更新直播间数据"""
        if not rooms_data:
            return 0
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            sql = '''
                INSERT INTO live_rooms
                    (room_id, short_id, title, anchor_name, anchor_uid, category,
                     cover_url, live_status, online_count, total_watchers, followers)
                VALUES
                    (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    title = IF(VALUES(title) != '', VALUES(title), title),
                    anchor_name = IF(VALUES(anchor_name) != '', VALUES(anchor_name), anchor_name),
                    anchor_uid = IF(VALUES(anchor_uid) != 0, VALUES(anchor_uid), anchor_uid),
                    category = IF(VALUES(category) != '', VALUES(category), category),
                    live_status = IF(VALUES(live_status) IS NOT NULL, VALUES(live_status), live_status),
                    online_count = IF(VALUES(online_count) > 0, VALUES(online_count), online_count),
                    updated_at = CURRENT_TIMESTAMP
            '''
            rows = [
                (
                    r.get('room_id', 0),
                    r.get('short_id', 0),
                    r.get('title', ''),
                    r.get('anchor_name', ''),
                    r.get('anchor_uid', 0),
                    r.get('category', ''),
                    r.get('cover_url', ''),
                    r.get('live_status', 0),
                    r.get('online_count', 0),
                    r.get('total_watchers', 0),
                    r.get('followers', 0),
                )
                for r in rooms_data
            ]
            cursor.executemany(sql, rows)
            conn.commit()
            return cursor.rowcount
        finally:
            cursor.close()
            conn.close()

    def get_all(self, live_only=False, limit=100, where=''):
        """获取所有直播间

        Args:
            live_only: 是否只返回直播中的房间（优先级高于 where）
            limit:    返回条数上限
            where:    WHERE 子句（不含 WHERE 关键字），如 "live_status = 1"
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)

        where_parts = []
        if live_only:
            where_parts.append('live_status = 1')
        if where:
            where_parts.append(f'({where})')

        if where_parts:
            where_clause = ' WHERE ' + ' AND '.join(where_parts)
        else:
            where_clause = ''

        limit = max(1, min(int(limit), 10000))
        sql = f'SELECT * FROM live_rooms{where_clause} ORDER BY online_count DESC LIMIT %s'
        cursor.execute(sql, (limit,))

        result = cursor.fetchall()
        cursor.close()
        conn.close()
        return result
    
    def get_by_id(self, room_id):
        """根据房间ID获取直播间信息"""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        
        sql = 'SELECT * FROM live_rooms WHERE room_id = %s'
        cursor.execute(sql, (room_id,))
        
        result = cursor.fetchone()
        cursor.close()
        conn.close()
        return result
    
    def get_top_rooms(self, limit=10):
        """获取在线人数最多的直播间"""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        
        sql = '''
            SELECT * FROM live_rooms 
            WHERE live_status = 1 
            ORDER BY online_count DESC 
            LIMIT %s
        '''
        cursor.execute(sql, (limit,))
        
        result = cursor.fetchall()
        cursor.close()
        conn.close()
        return result

    def get_rooms_with_stats(self, limit=100):
        """
        获取有热度统计数据的直播间
        仅返回在 live_stats_history 表中有记录的直播间
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)

        sql = '''
            SELECT lr.*, COALESCE(ls.max_online, 0) as history_max_online
            FROM live_rooms lr
            INNER JOIN (
                SELECT room_id, MAX(online_count) as max_online
                FROM live_stats_history
                GROUP BY room_id
            ) ls ON lr.room_id = ls.room_id
            ORDER BY ls.max_online DESC
            LIMIT %s
        '''
        cursor.execute(sql, (limit,))
        result = cursor.fetchall()
        cursor.close()
        conn.close()
        return result