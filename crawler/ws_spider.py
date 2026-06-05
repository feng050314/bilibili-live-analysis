"""
B站直播数据爬虫主程序（异步并发版）
整合异步 WebSocket 采集和数据存储，支持大量房间同时采集
"""
import asyncio
import logging
import time
import threading
from datetime import datetime
from crawler.async_websocket_client import BilibiliAsyncClient
from backend.models.live_room import LiveRoomModel
from backend.models.live_stats import LiveStatsModel
from backend.models.interaction import InteractionModel
from backend.models.monitored_room import MonitoredRoomModel
from backend.services.data_cleaner import DataCleaner
from backend.config import CRAWLER_CONFIG

logger = logging.getLogger(__name__)


class BilibiliSpider:
    """
    B站直播数据爬虫（异步版）
    使用 asyncio 事件循环并发管理多个 WebSocket 连接，
    通过 Semaphore 控制并发数，避免被 B站限流
    """

    def __init__(self):
        self._room_ids = set()
        self._running = False
        self._clients = {}   # room_id -> BilibiliAsyncClient
        self._save_interval = CRAWLER_CONFIG['data_save_interval']
        self._max_concurrency = CRAWLER_CONFIG.get('max_concurrency', 30)

        self.room_model = LiveRoomModel()
        self.stats_model = LiveStatsModel()
        self.interaction_model = InteractionModel()
        self.monitored_model = MonitoredRoomModel()
        self.cleaner = DataCleaner()

        # 从数据库加载监控房间列表（持久化）
        db_rooms = self.monitored_model.get_room_ids()
        if db_rooms:
            self._room_ids = set(db_rooms)
            logger.info(f'从数据库加载监控房间: {len(db_rooms)} 个')
        else:
            # 数据库为空则用配置默认值
            self._room_ids = set(CRAWLER_CONFIG['default_rooms'])
            logger.info(f'监控房间列表为空，使用默认配置: {self._room_ids}')

        self._stats_buffer = {}
        self._interaction_buffer = []
        self._room_info_cache = {}  # room_id -> {title, anchor_name, category, live_status, online_count}

        self._sse_callback = None
        self._session_id = 0
        self._loop = None
        self._data_lock = threading.Lock()  # 线程安全锁，保护缓冲数据

        # 会话统计计数器（在 _flush_all_stats 时同步到 crawl_sessions）
        self._session_counters = {
            'total_danmu': 0,
            'total_gifts': 0,
            'total_guard': 0,
            'total_superchat': 0,
            'peak_online': 0,
        }

    @property
    def room_ids(self):
        return self._room_ids

    @room_ids.setter
    def room_ids(self, value):
        self._room_ids = value

    def set_sse_callback(self, callback):
        self._sse_callback = callback

    def set_session_id(self, session_id):
        self._session_id = int(session_id) if session_id else 0
        with self._data_lock:
            self._session_counters = {
                'total_danmu': 0,
                'total_gifts': 0,
                'total_guard': 0,
                'total_superchat': 0,
                'peak_online': 0,
            }
        logger.info(f'爬虫会话 ID 已设置为: {self._session_id}，计数器已重置')

    def _push_sse(self, msg):
        if self._sse_callback:
            try:
                self._sse_callback(msg)
            except Exception:
                pass

    def set_rooms(self, room_ids):
        if isinstance(room_ids, (list, tuple)):
            self._room_ids = set(int(r) for r in room_ids)
        else:
            self._room_ids = {int(room_ids)}
        logger.info(f'监控房间列表已更新: {self._room_ids}')

    def add_room(self, room_id):
        rid = int(room_id)
        self._room_ids.add(rid)
        logger.info(f'添加监控房间: {rid}')

    def remove_room(self, room_id):
        self._room_ids.discard(int(room_id))

    def get_room_ids(self):
        return list(self._room_ids)

    def get_status(self):
        return {
            'running': self._running,
            'rooms': list(self.room_ids),
            'buffered_stats': len(self._stats_buffer),
            'connected_rooms': list(self._clients.keys())
        }

    # ─────────────── 异步爬取单个房间 ───────────────

    async def _crawl_room(self, room_id, semaphore):
        """使用信号量限制并发数，每个房间一个协程"""
        async with semaphore:
            if not self._running:
                return

            logger.info(f'开始采集房间 {room_id}')
            client = BilibiliAsyncClient(room_id, debug=False)
            self._clients[room_id] = client

            # 注册回调
            client.set_callback('danmu',     self._on_danmu)
            client.set_callback('gift',      self._on_gift)
            client.set_callback('stats',     self._on_stats)
            client.set_callback('guard',     self._on_guard)
            client.set_callback('superchat', self._on_superchat)
            client.set_callback('interact',  self._on_interact)
            client.set_callback('room_info', self._on_room_info)

            try:
                await client.connect()
            except asyncio.CancelledError:
                logger.info(f'房间 {room_id} 协程被取消')
            except Exception as e:
                logger.error(f'房间 {room_id} 采集出错: {e}')
            finally:
                self._clients.pop(room_id, None)

    # ─────────────── 数据回调（在事件循环中执行，需用线程池写库）───────────────

    def _on_danmu(self, msg):
        room_id = msg.get('room_id', 0)
        try:
            cleaned = self.cleaner.clean_interaction_data([msg])[0] if msg else msg
            with self._data_lock:
                self._session_counters['total_danmu'] += 1
                self._stats_buffer[room_id] = self._stats_buffer.get(room_id, {})
                self._interaction_buffer.append((
                    room_id, self._session_id, 'danmu',
                    cleaned.get('user_id', 0),
                    cleaned.get('user_name', ''),
                    cleaned.get('content', ''),
                    0
                ))
            self._push_sse(cleaned)
        except Exception as e:
            logger.error(f'弹幕处理失败: {e}')

    def _on_gift(self, msg):
        room_id = msg.get('room_id', 0)
        try:
            cleaned = self.cleaner.clean_interaction_data([msg])[0] if msg else msg
            with self._data_lock:
                self._session_counters['total_gifts'] += 1
                self._interaction_buffer.append((
                    room_id, self._session_id, 'gift',
                    cleaned.get('user_id', 0),
                    cleaned.get('user_name', ''),
                    f"{cleaned.get('gift_name', '')} x{cleaned.get('gift_count', 1)}",
                    cleaned.get('value', 0)
                ))
            self._push_sse(cleaned)
        except Exception as e:
            logger.error(f'礼物处理失败: {e}')

    def _on_guard(self, msg):
        room_id = msg.get('room_id', 0)
        try:
            with self._data_lock:
                self._session_counters['total_guard'] += 1
                self._interaction_buffer.append((
                    room_id, self._session_id, 'guard',
                    msg.get('user_id', 0),
                    msg.get('user_name', ''),
                    msg.get('content', '开通舰长'),
                    msg.get('value', 0)
                ))
            self._push_sse(msg)
        except Exception as e:
            logger.error(f'舰长处理失败: {e}')

    def _on_superchat(self, msg):
        room_id = msg.get('room_id', 0)
        try:
            with self._data_lock:
                self._session_counters['total_superchat'] += 1
                self._interaction_buffer.append((
                    room_id, self._session_id, 'superchat',
                    msg.get('user_id', 0),
                    msg.get('user_name', ''),
                    msg.get('content', ''),
                    msg.get('value', 0)
                ))
            self._push_sse(msg)
        except Exception as e:
            logger.error(f'醒目留言处理失败: {e}')

    def _on_interact(self, msg):
        room_id = msg.get('room_id', 0)
        try:
            with self._data_lock:
                self._interaction_buffer.append((
                    room_id, self._session_id, 'enter',
                    msg.get('user_id', 0),
                    msg.get('user_name', ''),
                    msg.get('content', '进入直播间'),
                    0
                ))
            self._push_sse(msg)
        except Exception as e:
            logger.error(f'入场处理失败: {e}')

    def _on_room_info(self, msg):
        """缓存房间详情（标题、主播名、分类）"""
        room_id = msg.get('room_id', 0)
        if not room_id:
            return
        with self._data_lock:
            cached = self._room_info_cache.get(room_id, {})
            # 只在首次获取或新数据非空时覆盖已有缓存
            if not cached.get('title') and msg.get('title'):
                cached['title'] = msg['title']
            if not cached.get('anchor_name') and msg.get('anchor_name'):
                cached['anchor_name'] = msg['anchor_name']
            if not cached.get('category') and msg.get('category'):
                cached['category'] = msg['category']
            if msg.get('live_status') is not None:
                cached['live_status'] = msg['live_status']
            if msg.get('online_count') is not None:
                cached['online_count'] = msg['online_count']
            self._room_info_cache[room_id] = cached
        logger.debug(f'[房间 {room_id}] 缓存房间信息: {cached.get("title", "")} - {cached.get("anchor_name", "")}')

    def _on_stats(self, msg):
        room_id = msg.get('room_id', 0)
        if not room_id:
            return
        popularity = msg.get('popularity', 0) or 0
        online_count = max(0, int(popularity))
        with self._data_lock:
            if online_count > self._session_counters.get('peak_online', 0):
                self._session_counters['peak_online'] = online_count
            self._stats_buffer[room_id] = self._stats_buffer.get(room_id, {})
            self._stats_buffer[room_id]['online_count'] = online_count
            self._stats_buffer[room_id]['timestamp'] = datetime.now()
        logger.debug(f'[房间 {room_id}] 热度缓冲: popularity={popularity}')

    # ─────────────── 数据保存 ───────────────

    def _save_stats_sync(self, room_id, session_id):
        """同步保存统计数据（已在 _flush_all_stats 的锁保护下调用，不再重复加锁）"""
        if room_id not in self._stats_buffer:
            return
        stats = self._stats_buffer[room_id]
        online_count = stats.get('online_count', 0)
        try:
            self.stats_model.insert(room_id=room_id, online_count=online_count, session_id=session_id)

            # 合并热度数据和房间信息
            room_info = self._room_info_cache.get(room_id, {})
            update_data = {
                'room_id': room_id,
                'online_count': online_count,
                'live_status': 1 if online_count > 0 else 0,
            }
            if room_info.get('title'):
                update_data['title'] = room_info['title']
            if room_info.get('anchor_name'):
                update_data['anchor_name'] = room_info['anchor_name']
            if room_info.get('category'):
                update_data['category'] = room_info['category']

            self.room_model.insert_or_update(update_data)
            logger.info(f'[房间 {room_id}] 保存热度成功: {online_count} (session={session_id})')
        except Exception as e:
            logger.error(f'[房间 {room_id}] 保存热度失败: {e}')

    def _flush_all_stats(self):
        """批量保存所有缓冲数据（在独立线程中运行）"""
        with self._data_lock:
            room_ids = list(self._stats_buffer.keys())
            session_id = self._session_id  # 快照：本次 flush 使用触发 flush 时的 session_id
            interactions_batch = list(self._interaction_buffer)
            self._interaction_buffer.clear()
            # 复制计数器快照
            counters_snapshot = dict(self._session_counters)

        logger.info(f'[_flush_all_stats] 准备写入 {len(room_ids)} 个房间热度 + {len(interactions_batch)} 条互动 (session={session_id})')

        for rid in room_ids:
            try:
                self._save_stats_sync(rid, session_id)
            except Exception as e:
                logger.error(f'[房间 {rid}] 保存热度失败: {e}')

        if interactions_batch:
            try:
                # 互动数据 batch_insert 元组为 (room_id, session_id, type, uid, uname, content, value)
                insert_batch = [(r[0], session_id, *r[2:]) for r in interactions_batch]
                affected = self.interaction_model.batch_insert(insert_batch)
                logger.debug(f'批量写入 {affected} 条互动数据')
            except Exception as e:
                logger.error(f'批量写入互动数据失败: {e}')

        # 同步会话统计到 crawl_sessions 表
        if session_id and session_id > 0:
            try:
                from backend.models.crawl_session import CrawlSessionModel
                session_model = CrawlSessionModel()
                # 计算 avg_online（所有房间在线人数的平均值）
                all_online = []
                for rid in room_ids:
                    stats = self._stats_buffer.get(rid, {})
                    oc = stats.get('online_count', 0)
                    if oc and oc > 0:
                        all_online.append(oc)
                avg_online = sum(all_online) // len(all_online) if all_online else 0
                session_model.update_stats(session_id, {
                    'total_danmu': counters_snapshot.get('total_danmu', 0),
                    'total_gifts': counters_snapshot.get('total_gifts', 0),
                    'total_guard': counters_snapshot.get('total_guard', 0),
                    'total_superchat': counters_snapshot.get('total_superchat', 0),
                    'peak_online': counters_snapshot.get('peak_online', 0),
                    'avg_online': avg_online,
                })
                logger.debug(f'更新会话 {session_id} 统计: danmu={counters_snapshot.get("total_danmu")}, gifts={counters_snapshot.get("total_gifts")}, peak={counters_snapshot.get("peak_online")}')
            except Exception as e:
                logger.error(f'更新会话统计失败: {e}')


    async def _save_loop(self):
        """定时保存协程"""
        while self._running:
            await asyncio.sleep(self._save_interval)
            if not self._running:
                break
            await asyncio.to_thread(self._flush_all_stats)

    # ─────────────── 启动/停止 ───────────────

    def start(self):
        """启动爬虫（在后台线程中异步运行，不阻塞调用者）"""
        if self._running:
            logger.warning('爬虫已经在运行中')
            return
        logger.info('=' * 50)
        logger.info('B站直播数据爬虫启动（异步并发版）')
        logger.info(f'监控房间数: {len(self.room_ids)}, 并发上限: {self._max_concurrency}')
        logger.info('=' * 50)
        self._running = True

        def run_loop():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                loop.run_until_complete(self._run())
            except KeyboardInterrupt:
                logger.info('收到 Ctrl+C 信号')
            finally:
                self._running = False
                try:
                    self._flush_all_stats()
                except Exception:
                    pass
                logger.info('爬虫已停止')

        t = threading.Thread(target=run_loop, daemon=True, name='BilibiliSpider')
        t.start()

    # ─────────────── 启动/停止 ───────────────

    def start(self):
        """启动爬虫（在后台线程中异步运行，不阻塞调用者）"""
        if self._running:
            logger.warning('爬虫已经在运行中')
            return
        logger.info('=' * 50)
        logger.info('B站直播数据爬虫启动（异步并发版）')
        logger.info(f'监控房间数: {len(self.room_ids)}, 并发上限: {self._max_concurrency}')
        logger.info('=' * 50)
        self._running = True

        def run_loop():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                loop.run_until_complete(self._run())
            except KeyboardInterrupt:
                logger.info('收到 Ctrl+C 信号')
            finally:
                self._running = False
                try:
                    self._flush_all_stats()
                except Exception:
                    pass
                logger.info('爬虫已停止')

        t = threading.Thread(target=run_loop, daemon=True, name='BilibiliSpider')
        t.start()

    async def _run(self):
        """异步主循环"""
        save_task = asyncio.create_task(self._save_loop())

        semaphore = asyncio.Semaphore(self._max_concurrency)
        room_tasks = [
            asyncio.create_task(self._crawl_room(rid, semaphore))
            for rid in self.room_ids
        ]

        try:
            pending = set(room_tasks)
            while self._running and pending:
                done, pending = await asyncio.wait(
                    pending,
                    return_when=asyncio.FIRST_COMPLETED,
                    timeout=5.0
                )
                for d in done:
                    try:
                        d.result()
                    except asyncio.CancelledError:
                        pass
                    except Exception as e:
                        logger.error(f'房间协程异常: {e}')
        finally:
            save_task.cancel()
            for t in room_tasks:
                t.cancel()
            await asyncio.gather(*room_tasks, save_task, return_exceptions=True)

    def stop(self):
        """停止爬虫"""
        if not self._running:
            return
        logger.info('停止爬虫...')
        self._running = False

        if self._loop and self._loop.is_running():
            for task in asyncio.all_tasks(self._loop):
                task.cancel()
            try:
                pending = asyncio.all_tasks(self._loop)
                if pending:
                    self._loop.run_until_complete(asyncio.wait(pending, timeout=3))
            except Exception:
                pass

        self._flush_all_stats()
        logger.info('爬虫已停止')
