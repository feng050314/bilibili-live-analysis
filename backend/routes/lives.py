"""
直播间路由
"""
from flask import Blueprint, jsonify, request
from backend.models.live_room import LiveRoomModel
import time

bp = Blueprint('lives', __name__)
live_room_model = LiveRoomModel()

# ─────────────── 排行榜缓存 ───────────────
_RANKING_CACHE = {
    'rooms': [],
    'fetch_time': 0,          # 上次爬取时间（时间戳）
    'in_progress': False,      # 是否正在爬取
}
_RANKING_CACHE_TTL = 600      # 缓存有效期：10分钟（秒）


def _beijing_now():
    """返回北京时间（YYYY-MM-DD HH:MM:SS）"""
    return time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())


def _get_cached_ranking(limit=10):
    """
    获取排行榜数据（带缓存）
    - 缓存未过期：直接返回缓存数据
    - 缓存已过期或为空：触发爬虫获取最新数据
    - 爬取中：等待完成后返回
    """
    global _RANKING_CACHE
    now = time.time()

    # 缓存未过期
    if _RANKING_CACHE['rooms'] and (now - _RANKING_CACHE['fetch_time']) < _RANKING_CACHE_TTL:
        return _RANKING_CACHE['rooms'][:limit], _RANKING_CACHE['fetch_time'], False

    # 正在爬取中，等待完成（最多等10秒）
    if _RANKING_CACHE['in_progress']:
        waited = 0
        while _RANKING_CACHE['in_progress'] and waited < 10:
            time.sleep(0.5)
            waited += 0.5
        if _RANKING_CACHE['rooms']:
            return _RANKING_CACHE['rooms'][:limit], _RANKING_CACHE['fetch_time'], False

    # 触发爬虫
    try:
        _RANKING_CACHE['in_progress'] = True
        from crawler.ranking_crawler import RankingCrawler
        crawler = RankingCrawler()
        rooms = crawler.get_top_rooms(top_n=100)
        # 按在线人数排序
        rooms.sort(key=lambda x: x.get('online', 0) or 0, reverse=True)
        _RANKING_CACHE['rooms'] = rooms
        _RANKING_CACHE['fetch_time'] = time.time()
        return rooms[:limit], _RANKING_CACHE['fetch_time'], True
    except Exception:
        # 爬取失败，尝试返回旧缓存
        if _RANKING_CACHE['rooms']:
            return _RANKING_CACHE['rooms'][:limit], _RANKING_CACHE['fetch_time'], False
        return [], 0, False
    finally:
        _RANKING_CACHE['in_progress'] = False

@bp.route('/', methods=['GET'])
def get_lives():
    """获取直播列表"""
    try:
        limit = request.args.get('limit', 100, type=int)
        limit = min(max(1, abs(limit)), 1000)
        live_only = request.args.get('live_only', 'false').lower() == 'true'
        
        rooms = live_room_model.get_all(live_only=live_only, limit=limit)
        
        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'total': len(rooms),
                'rooms': rooms
            }
        })
    except Exception as e:
        return jsonify({
            'code': 500,
            'message': str(e),
            'data': None
        }), 500

@bp.route('/<int:room_id>', methods=['GET'])
def get_live(room_id):
    """获取指定直播间信息"""
    try:
        room = live_room_model.get_by_id(room_id)
        
        if not room:
            return jsonify({
                'code': 404,
                'message': 'Room not found',
                'data': None
            }), 404
        
        return jsonify({
            'code': 200,
            'message': 'success',
            'data': room
        })
    except Exception as e:
        return jsonify({
            'code': 500,
            'message': str(e),
            'data': None
        }), 500

@bp.route('/top', methods=['GET'])
def get_top_lives():
    """获取热门直播间 TOP（实时排行，10分钟自动缓存）"""
    try:
        limit = request.args.get('limit', 10, type=int)
        limit = min(max(1, abs(limit)), 100)
        rooms, fetch_time, just_fetched = _get_cached_ranking(limit=limit)

        fetch_time_str = _beijing_now() if just_fetched else time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(fetch_time))
        remaining = max(0, int(_RANKING_CACHE_TTL - (time.time() - fetch_time)))

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'total': len(rooms),
                'rooms': rooms,
                'fetch_time': fetch_time_str,
                'cache_ttl': remaining,
                'just_fetched': just_fetched,
            }
        })
    except Exception as e:
        return jsonify({
            'code': 500,
            'message': str(e),
            'data': None
        }), 500

@bp.route('/with-stats', methods=['GET'])
def get_lives_with_stats():
    """
    获取有热度统计数据的直播间（用于下拉列表）
    仅返回在 live_stats_history 中有记录的直播间
    """
    try:
        limit = request.args.get('limit', 100, type=int)
        limit = min(max(1, abs(limit)), 1000)

        rooms = live_room_model.get_rooms_with_stats(limit=limit)

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'total': len(rooms),
                'rooms': rooms
            }
        })
    except Exception as e:
        return jsonify({
            'code': 500,
            'message': str(e),
            'data': None
        }), 500


@bp.route('/<int:room_id>/history', methods=['GET'])
def get_live_history(room_id):
    """获取直播间热度历史"""
    try:
        minutes = request.args.get('minutes', 60, type=int)
        
        from backend.models.live_stats import LiveStatsModel
        stats_model = LiveStatsModel()
        
        history = stats_model.get_history(room_id, minutes=minutes)
        
        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'room_id': room_id,
                'total_records': len(history),
                'history': history
            }
        })
    except Exception as e:
        return jsonify({
            'code': 500,
            'message': str(e),
            'data': None
        }), 500