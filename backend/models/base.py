"""
数据库模型基类
为所有 Model 提供统一的连接管理和常用查询接口
"""
import logging
from datetime import datetime
import mysql.connector
import mysql.connector.pooling
from backend.config import DB_CONFIG
import pytz

logger = logging.getLogger(__name__)

# 全局连接池（模块级单例）
_pool = None


def _get_pool():
    """获取全局连接池（延迟初始化）"""
    global _pool
    if _pool is None:
        pool_config = {
            'pool_name': 'bilibili_pool',
            'pool_size': 32,
            'pool_reset_session': True,
            'time_zone': '+08:00',   # 强制 MySQL 会话时区为东八区
            **DB_CONFIG
        }
        try:
            _pool = mysql.connector.pooling.MySQLConnectionPool(**pool_config)
            logger.info('数据库连接池已初始化，pool_size=32，时区=Asia/Shanghai')
        except mysql.connector.Error as e:
            logger.error(f'数据库连接池初始化失败: {e}')
            raise
    return _pool


def now_beijing():
    """返回当前北京时间（带时区信息的 datetime）"""
    return datetime.now(pytz.timezone('Asia/Shanghai'))


class BaseModel:
    """
    数据库模型基类

    所有 Model 应继承此类，以获得统一的：
    - 连接池管理（从池中获取连接，用完自动归还）
    - get_all() / get_count() / execute() 通用查询方法
    """

    table_name = 'unknown_table'   # 子类覆盖
    primary_key = 'id'              # 子类覆盖

    def __init__(self):
        self.config = DB_CONFIG

    def get_connection(self):
        """从连接池获取一个连接"""
        try:
            pool = _get_pool()
            return pool.get_connection()
        except mysql.connector.Error as e:
            logger.error(f'获取数据库连接失败 [{self.table_name}]: {e}')
            raise

    def get_all(self, where='', order='', limit=1000, params=()):
        """
        通用全量查询方法

        Args:
            where:   WHERE 子句（不含 WHERE 关键字），如 "room_id = %s AND live_status = 1"
            order:   ORDER BY 子句（不含 ORDER BY），如 "online_count DESC"
            limit:   返回条数上限（最多 10000）
            params:  WHERE 子句的参数元组

        Returns:
            list[dict]: 查询结果
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            limit = max(1, min(int(limit), 10000))
            sql = f'SELECT * FROM {self.table_name}'
            if where:
                sql += f' WHERE {where}'
            if order:
                sql += f' ORDER BY {order}'
            sql += ' LIMIT %s'
            cursor.execute(sql, params + (limit,))
            return cursor.fetchall()
        finally:
            cursor.close()
            conn.close()

    def get_count(self, where='', params=()):
        """
        通用计数方法

        Args:
            where: WHERE 子句（不含 WHERE 关键字）
            params: WHERE 子句的参数元组

        Returns:
            int: 记录数量
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            sql = f'SELECT COUNT(*) FROM {self.table_name}'
            if where:
                sql += f' WHERE {where}'
            cursor.execute(sql, params)
            result = cursor.fetchone()
            return result[0] if result else 0
        finally:
            cursor.close()
            conn.close()

    def execute(self, sql, params=(), fetch=True):
        """
        通用执行方法（用于复杂查询）

        Args:
            sql:    SQL 语句
            params: 参数元组
            fetch:  是否 fetchall（False 时仅执行并 commit）

        Returns:
            list[dict] 或 int（影响行数）
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(sql, params)
            if fetch:
                return cursor.fetchall()
            else:
                conn.commit()
                return cursor.rowcount
        finally:
            cursor.close()
            conn.close()

    def init_table(self):
        """初始化表结构（子类覆盖）"""
        logger.warning(f'{self.__class__.__name__} 未定义 init_table()')
