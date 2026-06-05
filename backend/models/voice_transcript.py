"""
语音转写数据模型
"""
import logging
from backend.models.base import BaseModel

logger = logging.getLogger(__name__)


class VoiceTranscriptModel(BaseModel):
    """语音转写数据操作类"""

    table_name = 'voice_transcripts'

    def init_table(self):
        """初始化语音转写表"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS voice_transcripts (
                    id BIGINT AUTO_INCREMENT PRIMARY KEY,
                    session_id BIGINT NOT NULL COMMENT '采集会话ID',
                    room_id BIGINT NOT NULL COMMENT '直播间ID',
                    start_time DATETIME NOT NULL COMMENT '语音片段开始时间',
                    end_time DATETIME NOT NULL COMMENT '语音片段结束时间',
                    duration_ms INT DEFAULT 0 COMMENT '片段时长（毫秒）',
                    transcript_text TEXT NOT NULL COMMENT '转写文本',
                    language VARCHAR(10) DEFAULT 'zh' COMMENT '语言',
                    confidence FLOAT DEFAULT 0 COMMENT '置信度 0~1',
                    word_count INT DEFAULT 0 COMMENT '字数',
                    wpm FLOAT DEFAULT 0 COMMENT '字/分钟（语速）',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    INDEX idx_session_id (session_id),
                    INDEX idx_room_id (room_id),
                    INDEX idx_start_time (start_time)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='语音转写数据表'
            ''')
            conn.commit()
        finally:
            cursor.close()
            conn.close()

    def insert(self, data: dict):
        """插入语音转写记录"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            sql = '''
                INSERT INTO voice_transcripts
                    (session_id, room_id, start_time, end_time, duration_ms,
                     transcript_text, language, confidence, word_count, wpm)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            '''
            cursor.execute(sql, (
                data.get('session_id'),
                data.get('room_id'),
                data.get('start_time'),
                data.get('end_time'),
                data.get('duration_ms', 0),
                data.get('transcript_text'),
                data.get('language', 'zh'),
                data.get('confidence', 0.0),
                data.get('word_count', 0),
                data.get('wpm', 0.0),
            ))
            conn.commit()
            return cursor.lastrowid
        finally:
            cursor.close()
            conn.close()

    def get_by_session(self, session_id: int):
        """获取指定会话的所有转写记录"""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            sql = '''
                SELECT id, session_id, room_id, start_time, end_time,
                       duration_ms, transcript_text, language, confidence,
                       word_count, wpm, created_at
                FROM voice_transcripts
                WHERE session_id = %s
                ORDER BY start_time ASC
            '''
            cursor.execute(sql, (session_id,))
            return cursor.fetchall()
        finally:
            cursor.close()
            conn.close()

    def get_by_time_range(self, session_id: int, start: str, end: str):
        """获取指定时间范围内的转写记录"""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            sql = '''
                SELECT id, session_id, room_id, start_time, end_time,
                       duration_ms, transcript_text, language, confidence,
                       word_count, wpm, created_at
                FROM voice_transcripts
                WHERE session_id = %s AND start_time >= %s AND start_time <= %s
                ORDER BY start_time ASC
            '''
            cursor.execute(sql, (session_id, start, end))
            return cursor.fetchall()
        finally:
            cursor.close()
            conn.close()

    def get_latest(self, session_id: int, limit: int = 10):
        """获取最近 N 条转写记录"""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            sql = '''
                SELECT id, session_id, room_id, start_time, end_time,
                       duration_ms, transcript_text, language, confidence,
                       word_count, wpm, created_at
                FROM voice_transcripts
                WHERE session_id = %s
                ORDER BY created_at DESC
                LIMIT %s
            '''
            cursor.execute(sql, (session_id, limit))
            return cursor.fetchall()
        finally:
            cursor.close()
            conn.close()

    def get_count(self, session_id: int) -> int:
        """获取指定会话的转写记录数"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            sql = 'SELECT COUNT(*) as cnt FROM voice_transcripts WHERE session_id = %s'
            cursor.execute(sql, (session_id,))
            row = cursor.fetchone()
            return row[0] if row else 0
        finally:
            cursor.close()
            conn.close()

    def get_overview(self, session_id: int) -> dict:
        """获取语音转写概览统计"""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            sql = '''
                SELECT
                    COUNT(*) as total_segments,
                    COALESCE(SUM(duration_ms), 0) as total_duration_ms,
                    COALESCE(AVG(wpm), 0) as avg_wpm,
                    COALESCE(AVG(confidence), 0) as avg_confidence,
                    COALESCE(SUM(word_count), 0) as total_words
                FROM voice_transcripts
                WHERE session_id = %s
            '''
            cursor.execute(sql, (session_id,))
            row = cursor.fetchone()
            if not row or row['total_segments'] == 0:
                return {
                    'total_segments': 0,
                    'total_duration_sec': 0,
                    'avg_wpm': 0,
                    'avg_confidence': 0,
                    'total_words': 0,
                }
            return {
                'total_segments': row['total_segments'],
                'total_duration_sec': round(row['total_duration_ms'] / 1000, 1),
                'avg_wpm': round(row['avg_wpm'], 1),
                'avg_confidence': round(row['avg_confidence'], 3),
                'total_words': row['total_words'],
            }
        finally:
            cursor.close()
            conn.close()
