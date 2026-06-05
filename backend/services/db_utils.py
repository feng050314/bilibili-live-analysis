"""
数据库连接管理工具
"""
import logging
import time
import mysql.connector
from functools import wraps

logger = logging.getLogger(__name__)


def with_retry(max_retries=3, retry_delay=1, exceptions=(mysql.connector.Error,)):
    """
    数据库操作重试装饰器

    Args:
        max_retries: 最大重试次数
        retry_delay: 重试间隔（秒）
        exceptions: 需要重试的异常类型
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            last_exception = None
            for attempt in range(max_retries):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e
                    if attempt < max_retries - 1:
                        logger.warning(f'数据库操作失败，第 {attempt + 1} 次重试: {e}')
                        time.sleep(retry_delay)
                    else:
                        logger.error(f'数据库操作失败，已达最大重试次数: {e}')
            raise last_exception
        return wrapper
    return decorator


class DBConnectionPool:
    """
    简单的数据库连接池（轻量级实现）

    对于小规模应用足够，重度使用场景建议换成 SQLAlchemy + DBUtils
    """
    _instance = None

    def __new__(cls, config=None):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._config = config
            cls._instance._connections = []
        return cls._instance

    def get_connection(self):
        """获取一个数据库连接"""
        try:
            conn = mysql.connector.connect(**self._config)
            return conn
        except mysql.connector.Error as e:
            logger.error(f'获取数据库连接失败: {e}')
            raise

    def close_all(self):
        """关闭所有连接"""
        for conn in self._connections:
            try:
                conn.close()
            except Exception:
                pass