"""
爬虫控制路由 + 实时弹幕 SSE 推送
"""
import json
import time
import threading
import logging
from flask import Blueprint, jsonify, request, Response, stream_with_context
from collections import deque
from backend.models.monitored_room import MonitoredRoomModel
from backend.models.live_room import LiveRoomModel

logger = logging.getLogger(__name__)

bp = Blueprint('crawl', __name__)

# 全局爬虫实例
spider_instance = None

# 全局当前会话 ID
_current_session_id = None

# 全局当前采集模式
_current_crawl_mode = None

# 全局当前语音采集的 room_id
_current_voice_room_id = None

# 实时弹幕消息队列（线程安全，最大保留 200 条）
_danmu_queue = deque(maxlen=200)
_queue_lock = threading.Lock()


def get_spider():
    """获取爬虫实例（延迟创建）"""
    global spider_instance
    if spider_instance is None:
        from crawler.ws_spider import BilibiliSpider
        spider_instance = BilibiliSpider()
    return spider_instance


def enqueue_danmu(msg):
    """将弹幕消息入队（供爬虫回调调用）"""
    with _queue_lock:
        _danmu_queue.append(msg)


def _auto_voice_start(session_id: int, room_id: int):
    """自动为会话启动语音采集（静默失败）"""
    global _current_voice_room_id
    try:
        from crawler.voice_capture import start_capture
        if start_capture(session_id, room_id):
            _current_voice_room_id = room_id
            logger.info(f'[VoiceCapture] 自动启动语音采集 session={session_id} room={room_id}')
    except Exception as e:
        logger.warning(f'[VoiceCapture] 自动启动语音采集失败: {e}')


def _auto_voice_stop(session_id: int, room_id: int):
    """自动停止会话的语音采集"""
    global _current_voice_room_id
    try:
        from crawler.voice_capture import stop_capture
        stop_capture(session_id, room_id)
        _current_voice_room_id = None
        logger.info(f'[VoiceCapture] 自动停止语音采集 session={session_id} room={room_id}')
    except Exception as e:
        logger.warning(f'[VoiceCapture] 自动停止语音采集失败: {e}')


@bp.route('/stream')
def danmu_stream():
    """
    实时弹幕 SSE 推送流
    前端 EventSource 订阅此端点，实时接收弹幕/礼物/舰长等事件
    """
    def generate():
        # SSE 客户端连接时，注入 spider 的 SSE 回调
        spider = get_spider()
        spider.set_sse_callback(enqueue_danmu)

        last_idx = 0
        while True:
            time.sleep(0.5)
            with _queue_lock:
                msgs = list(_danmu_queue)
            new_msgs = msgs[last_idx:]
            last_idx = len(msgs)
            for msg in new_msgs:
                yield f'data: {json.dumps(msg, ensure_ascii=False)}\n\n'

    return Response(
        stream_with_context(generate()),
        mimetype='text/event-stream',
        headers={
            'Cache-Control': 'no-cache',
            'X-Accel-Buffering': 'no',
            'Connection': 'keep-alive',
        }
    )


# ─────────────── 爬虫控制接口 ───────────────

@bp.route('/rankings', methods=['GET'])
def get_rankings():
    """获取B站全站排行榜数据"""
    try:
        top_n = request.args.get('top_n', 100, type=int)
        from crawler.ranking_crawler import RankingCrawler
        crawler = RankingCrawler()
        result = crawler.get_top_rooms(top_n=min(top_n, 500))
        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'total': len(result),
                'rooms': result
            }
        })
    except Exception as e:
        return jsonify({'code': 500, 'message': str(e), 'data': None}), 500


@bp.route('/rankings/full', methods=['GET'])
def get_full_rankings():
    """获取全平台完整排行榜（所有分类）"""
    try:
        from crawler.ranking_crawler import RankingCrawler
        crawler = RankingCrawler()
        result = crawler.get_full_platform_rooms(top_n=50)
        return jsonify({
            'code': 200,
            'message': 'success',
            'data': result
        })
    except Exception as e:
        return jsonify({'code': 500, 'message': str(e), 'data': None}), 500


@bp.route('/startSession', methods=['POST'])
def start_crawl_session():
    """
    新建采集会话并启动爬虫
    支持两种模式：
    - monitor: 仅采集已添加的监控房间
    - ranking: 自动拉取全站 Top 房间进行采集
    """
    global spider_instance, _current_session_id
    try:
        data = request.get_json() or {}
        mode = data.get('mode', 'monitor')  # monitor | ranking
        name = data.get('name', '')
        top_n = data.get('top_n', 50)

        spider = get_spider()

        if mode == 'monitor':
            # 模式1：采集已监控的房间
            room_ids = spider.get_room_ids()
            if not room_ids:
                # 从默认配置补充
                from backend.config import CRAWLER_CONFIG
                room_ids = list(CRAWLER_CONFIG.get('default_rooms', []))
        else:
            # 模式2：拉取全站排行前 N 名
            from crawler.ranking_crawler import RankingCrawler
            crawler = RankingCrawler()
            top_rooms = crawler.get_top_rooms(top_n=min(top_n, 500))
            room_ids = [r['room_id'] for r in top_rooms if r.get('room_id')]

            # 同步写入 live_rooms 表
            from backend.models.live_room import LiveRoomModel
            room_model = LiveRoomModel()
            for r in top_rooms:
                room_model.insert_or_update(r)

        if not room_ids:
            return jsonify({
                'code': 400,
                'message': '没有可采集的房间',
                'data': None
            }), 400

        # 创建会话
        from backend.models.crawl_session import CrawlSessionModel
        session_model = CrawlSessionModel()
        session_name = name or (f'全站排行采集_{len(room_ids)}房间' if mode == 'ranking' else '监控房间采集')
        session_id = session_model.create(
            session_name=session_name,
            platform='bilibili',
            room_ids=room_ids
        )
        _current_session_id = session_id
        _current_crawl_mode = mode

        # 配置爬虫并启动
        spider.set_rooms(room_ids)
        spider.set_session_id(session_id)
        spider.start()

        # 自动启动语音采集（仅针对第一个房间）
        if room_ids:
            _auto_voice_start(session_id, room_ids[0])

        return jsonify({
            'code': 200,
            'message': 'Session started',
            'data': {
                'session_id': session_id,
                'mode': mode,
                'room_count': len(room_ids),
                'session_name': session_name
            }
        })
    except Exception as e:
        logger.error(f'启动采集会话失败: {e}')
        return jsonify({'code': 500, 'message': str(e), 'data': None}), 500


@bp.route('/trigger', methods=['POST'])
def trigger_crawl():
    """触发爬虫采集（兼容旧接口，推荐使用 /startSession）"""
    global spider_instance, _current_session_id
    try:
        data = request.get_json() or {}
        room_ids = data.get('room_ids', [])

        from backend.models.crawl_session import CrawlSessionModel
        session_model = CrawlSessionModel()
        session_name = data.get('name', '')
        session_id = session_model.create(
            session_name=session_name,
            platform='bilibili',
            room_ids=room_ids
        )
        _current_session_id = session_id
        _current_crawl_mode = 'monitor'

        spider = get_spider()
        if room_ids:
            spider.set_rooms(room_ids)
        spider.set_session_id(session_id)
        spider.start()

        # 自动启动语音采集（仅针对第一个房间）
        if room_ids:
            _auto_voice_start(session_id, room_ids[0])

        return jsonify({
            'code': 200,
            'message': 'Crawl started',
            'data': {
                'status': 'running',
                'session_id': session_id,
                'rooms': spider.get_room_ids()
            }
        })
    except Exception as e:
        return jsonify({
            'code': 500,
            'message': str(e),
            'data': None
        }), 500


@bp.route('/stop', methods=['POST'])
def stop_crawl():
    """停止爬虫并结束采集会话"""
    global spider_instance, _current_session_id, _current_crawl_mode, _current_voice_room_id
    try:
        spider = get_spider()
        spider.stop()

        # 自动停止语音采集
        if _current_session_id and _current_voice_room_id:
            _auto_voice_stop(_current_session_id, _current_voice_room_id)

        # 结束会话
        if _current_session_id:
            from backend.models.crawl_session import CrawlSessionModel
            session_model = CrawlSessionModel()
            session_model.end(_current_session_id, status='completed')
            _current_session_id = None
            _current_crawl_mode = None

        return jsonify({
            'code': 200,
            'message': 'Crawl stopped',
            'data': {'status': 'stopped'}
        })
    except Exception as e:
        return jsonify({
            'code': 500,
            'message': str(e),
            'data': None
        }), 500


@bp.route('/status', methods=['GET'])
def get_crawl_status():
    """获取爬虫状态"""
    global _current_session_id, _current_crawl_mode, _current_voice_room_id
    try:
        spider = get_spider()
        status = spider.get_status()
        status['session_id'] = _current_session_id
        status['mode'] = _current_crawl_mode
        status['voice_room_id'] = _current_voice_room_id
        with _queue_lock:
            status['danmu_queue_size'] = len(_danmu_queue)
        return jsonify({
            'code': 200,
            'message': 'success',
            'data': status
        })
    except Exception as e:
        return jsonify({
            'code': 500,
            'message': str(e),
            'data': None
        }), 500


@bp.route('/rooms', methods=['GET'])
def get_crawl_rooms():
    """获取爬虫监控的房间列表（持久化存储）"""
    try:
        spider = get_spider()
        # 从数据库读取完整信息（标题、主播名）
        monitored_model = MonitoredRoomModel()
        room_model = LiveRoomModel()
        db_rooms = monitored_model.get_all()
        live_rooms = {r['room_id']: r for r in room_model.get_all(limit=10000)}

        # 合并展示：优先用 live_rooms 的实时数据
        result = []
        for r in db_rooms:
            rid = r['room_id']
            live = live_rooms.get(rid, {})
            result.append({
                'room_id': rid,
                'title': live.get('title') or r.get('title') or f'房间 {rid}',
                'anchor_name': live.get('anchor_name') or r.get('anchor_name') or '',
                'live_status': live.get('live_status', 0),
                'online_count': live.get('online_count', 0),
                'added_at': str(r.get('added_at', ''))[:19] if r.get('added_at') else '',
            })

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'rooms': result,
                'count': len(result),
                'spider_rooms': spider.get_room_ids()
            }
        })
    except Exception as e:
        logger.error(f'获取监控房间失败: {e}')
        return jsonify({
            'code': 500,
            'message': str(e),
            'data': None
        }), 500


@bp.route('/rooms/history', methods=['GET'])
def get_room_history():
    """获取历史添加过的房间列表"""
    try:
        limit = request.args.get('limit', 50, type=int)
        monitored_model = MonitoredRoomModel()
        room_model = LiveRoomModel()

        history_rooms = monitored_model.get_history(limit=min(limit, 200))
        live_rooms = {r['room_id']: r for r in room_model.get_all(limit=10000)}

        result = []
        for r in history_rooms:
            rid = r['room_id']
            live = live_rooms.get(rid, {})
            result.append({
                'room_id': rid,
                'title': live.get('title') or r.get('title') or f'房间 {rid}',
                'anchor_name': live.get('anchor_name') or r.get('anchor_name') or '',
                'live_status': live.get('live_status', 0),
                'online_count': live.get('online_count', 0),
                'last_used_at': str(r.get('last_used_at', ''))[:19] if r.get('last_used_at') else '',
                'use_count': r.get('use_count', 0),
            })

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'rooms': result,
                'count': len(result)
            }
        })
    except Exception as e:
        logger.error(f'获取历史房间失败: {e}')
        return jsonify({
            'code': 500,
            'message': str(e),
            'data': None
        }), 500


@bp.route('/rooms/<int:room_id>', methods=['DELETE'])
def remove_crawl_room(room_id):
    """移除监控房间（同时从内存和数据库删除）"""
    try:
        spider = get_spider()
        spider.remove_room(room_id)

        # 同步删除数据库记录
        monitored_model = MonitoredRoomModel()
        monitored_model.remove(room_id)
        logger.info(f'已移除监控房间: {room_id}')

        return jsonify({
            'code': 200,
            'message': 'Room removed',
            'data': {'rooms': spider.get_room_ids()}
        })
    except Exception as e:
        logger.error(f'移除监控房间失败: {e}')
        return jsonify({
            'code': 500,
            'message': str(e),
            'data': None
        }), 500


@bp.route('/rooms', methods=['POST'])
def add_crawl_room():
    """添加监控房间（同时写入内存和数据库）"""
    try:
        data = request.get_json()
        room_id = data.get('room_id')
        title = data.get('title', '')
        anchor_name = data.get('anchor_name', '')

        if not room_id:
            return jsonify({
                'code': 400,
                'message': 'room_id is required',
                'data': None
            }), 400

        rid = int(room_id)

        # 尝试获取房间实时信息（标题、主播名）
        if not title or not anchor_name:
            try:
                room_model = LiveRoomModel()
                room_info = room_model.get_by_id(rid)
                if room_info:
                    title = title or room_info.get('title', '')
                    anchor_name = anchor_name or room_info.get('anchor_name', '')
            except Exception:
                pass

        spider = get_spider()
        spider.add_room(rid)

        # 持久化到数据库
        monitored_model = MonitoredRoomModel()
        monitored_model.add(rid, title, anchor_name)
        # 记录到历史
        monitored_model.record_history(rid, title, anchor_name)
        logger.info(f'已添加监控房间: {rid} - {title or "未命名"}')

        return jsonify({
            'code': 200,
            'message': 'Room added',
            'data': {
                'rooms': spider.get_room_ids(),
                'added': {'room_id': rid, 'title': title, 'anchor_name': anchor_name}
            }
        })
    except Exception as e:
        logger.error(f'添加监控房间失败: {e}')
        return jsonify({
            'code': 500,
            'message': str(e),
            'data': None
        }), 500


@bp.route('/rooms', methods=['DELETE'])
def clear_crawl_rooms():
    """一键清空所有监控房间"""
    try:
        spider = get_spider()
        spider.set_rooms([])

        # 清空数据库
        monitored_model = MonitoredRoomModel()
        count = monitored_model.clear()
        logger.info(f'已清空监控房间，共 {count} 条')

        return jsonify({
            'code': 200,
            'message': f'已清空 {count} 个监控房间',
            'data': {'rooms': [], 'count': 0}
        })
    except Exception as e:
        logger.error(f'清空监控房间失败: {e}')
        return jsonify({
            'code': 500,
            'message': str(e),
            'data': None
        }), 500


# ─────────────── 语音采集控制接口 ───────────────

@bp.route('/voice/start', methods=['POST'])
def start_voice_capture():
    """
    启动语音采集（绑定到指定会话的第一个房间）
    body: { session_id: int, room_id: int }
    """
    try:
        data = request.get_json() or {}
        session_id = data.get('session_id')
        room_id = data.get('room_id')

        if not session_id or not room_id:
            return jsonify({
                'code': 400,
                'message': 'session_id 和 room_id 均不能为空',
                'data': None
            }), 400

        from crawler.voice_capture import start_capture
        success = start_capture(int(session_id), int(room_id))

        if success:
            return jsonify({
                'code': 200,
                'message': '语音采集已启动',
                'data': {'session_id': session_id, 'room_id': room_id, 'is_capturing': True}
            })
        else:
            return jsonify({
                'code': 200,
                'message': '语音采集启动失败（可能房间未开播或 faster-whisper 未安装）',
                'data': {'is_capturing': False}
            })
    except Exception as e:
        logger.error(f'启动语音采集失败: {e}')
        return jsonify({'code': 500, 'message': str(e), 'data': None}), 500


@bp.route('/voice/stop', methods=['POST'])
def stop_voice_capture():
    """
    停止语音采集
    body: { session_id: int, room_id: int }
    """
    try:
        data = request.get_json() or {}
        session_id = data.get('session_id')
        room_id = data.get('room_id')

        if not session_id or not room_id:
            return jsonify({
                'code': 400,
                'message': 'session_id 和 room_id 均不能为空',
                'data': None
            }), 400

        from crawler.voice_capture import stop_capture
        stop_capture(int(session_id), int(room_id))

        return jsonify({
            'code': 200,
            'message': '语音采集已停止',
            'data': {'session_id': session_id, 'room_id': room_id, 'is_capturing': False}
        })
    except Exception as e:
        logger.error(f'停止语音采集失败: {e}')
        return jsonify({'code': 500, 'message': str(e), 'data': None}), 500
