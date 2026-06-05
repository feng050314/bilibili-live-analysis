"""
定时任务调度器
使用 APScheduler 管理定时任务
"""
import logging
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.triggers.cron import CronTrigger
from backend.config import TIMEZONE, DATA_RETENTION_DAYS

logger = logging.getLogger(__name__)

_scheduler = None


def _get_spider():
    """从 crawl.routes 模块获取 spider 实例"""
    from backend.routes import crawl as crawl_module
    try:
        return crawl_module.spider_instance
    except Exception:
        return None


def stats_save_job():
    """定期保存统计数据"""
    spider = _get_spider()
    if spider is None:
        logger.debug('[stats_save_job] spider 实例尚未初始化，跳过')
        return
    if not spider._running:
        logger.debug('[stats_save_job] spider 未在运行，跳过')
        return
    try:
        spider._flush_all_stats()
        logger.info('[stats_save_job] 统计数据定时保存完成')
    except Exception as e:
        logger.error(f'[stats_save_job] 保存失败: {e}')


def room_refresh_job():
    """刷新直播间列表（预留扩展点）"""
    logger.debug('刷新直播间列表')


def cleanup_old_data_job():
    """清理旧数据"""
    from backend.models.live_stats import LiveStatsModel
    try:
        stats_model = LiveStatsModel()
        affected = stats_model.cleanup_old_data(DATA_RETENTION_DAYS)
        logger.info(f'清理了 {affected} 条过期数据')
    except Exception as e:
        logger.error(f'清理旧数据失败: {e}')


def start_scheduler():
    """启动调度器"""
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        logger.warning('调度器已在运行，跳过')
        return

    _scheduler = BackgroundScheduler(timezone=TIMEZONE)

    _scheduler.add_job(
        func=stats_save_job,
        trigger=IntervalTrigger(seconds=30),
        id='stats_save',
        name='统计数据定时保存',
        replace_existing=True
    )

    _scheduler.add_job(
        func=room_refresh_job,
        trigger=IntervalTrigger(minutes=5),
        id='room_refresh',
        name='刷新直播间列表',
        replace_existing=True
    )

    _scheduler.add_job(
        func=cleanup_old_data_job,
        trigger=CronTrigger(hour=3, minute=0),
        id='cleanup_old_data',
        name='清理过期数据',
        replace_existing=True
    )

    _scheduler.start()
    logger.info(f'定时任务调度器已启动（stats_save 每 30s, room_refresh 每 5min, cleanup 每日 3:00）')


def stop_scheduler():
    """停止调度器"""
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info('定时任务调度器已停止')
        _scheduler = None


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    start_scheduler()

    import time
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        stop_scheduler()
