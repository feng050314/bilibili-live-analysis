"""
数据统计路由
"""
from flask import Blueprint, jsonify, request
from backend.models.live_room import LiveRoomModel
from backend.models.live_stats import LiveStatsModel
from backend.models.interaction import InteractionModel

bp = Blueprint('stats', __name__)

@bp.route('/category', methods=['GET'])
def get_category_stats():
    """获取分类热度柱状图数据"""
    try:
        stats_model = LiveStatsModel()
        category_data = stats_model.get_category_stats()
        
        # 转换为 ECharts 需要的格式
        categories = [item['category'] for item in category_data if item['category']]
        avg_online = [round(float(item['avg_online'] or 0)) for item in category_data if item['category']]
        max_online = [round(float(item['max_online'] or 0)) for item in category_data if item['category']]
        room_counts = [item['room_count'] for item in category_data if item['category']]
        
        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'categories': categories,
                'series': {
                    'avg_online': avg_online,
                    'max_online': max_online,
                    'room_count': room_counts
                },
                'total': len(categories)
            }
        })
    except Exception as e:
        return jsonify({
            'code': 500,
            'message': str(e),
            'data': None
        }), 500

@bp.route('/trend/<int:room_id>', methods=['GET'])
def get_trend_data(room_id):
    """获取热度变化折线图数据"""
    try:
        points = request.args.get('points', 20, type=int)
        
        stats_model = LiveStatsModel()
        trend_data = stats_model.get_trend_data(room_id, points=points)
        
        # 转换为 ECharts 需要的格式
        times = [item['time_key'] for item in trend_data]
        online_counts = [round(float(item['avg_online'] or 0)) for item in trend_data]
        max_onlines = [round(float(item['max_online'] or 0)) for item in trend_data]
        
        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'room_id': room_id,
                'times': times,
                'online_counts': online_counts,
                'max_onlines': max_onlines,
                'total_points': len(times)
            }
        })
    except Exception as e:
        return jsonify({
            'code': 500,
            'message': str(e),
            'data': None
        }), 500

@bp.route('/interaction', methods=['GET'])
def get_interaction_stats():
    """获取互动数据饼状图数据"""
    try:
        room_id = request.args.get('room_id', type=int)
        minutes = request.args.get('minutes', 60, type=int)
        
        interaction_model = InteractionModel()
        summary = interaction_model.get_summary(room_id=room_id)
        
        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'room_id': room_id,
                'interactions': summary,
                'total': sum(item['value'] for item in summary)
            }
        })
    except Exception as e:
        return jsonify({
            'code': 500,
            'message': str(e),
            'data': None
        }), 500

@bp.route('/top', methods=['GET'])
def get_top_stats():
    """获取 TOP10 热门主播数据（使用排行榜缓存，10分钟自动更新）"""
    try:
        limit = request.args.get('limit', 10, type=int)
        limit = min(max(1, abs(limit)), 100)

        # 复用 lives.py 中的缓存
        from backend.routes.lives import _get_cached_ranking, _beijing_now, _RANKING_CACHE_TTL, _RANKING_CACHE
        rooms, fetch_time, just_fetched = _get_cached_ranking(limit=limit)

        fetch_time_str = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(fetch_time))
        remaining = max(0, int(_RANKING_CACHE_TTL - (time.time() - fetch_time))) if fetch_time else 0

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'total': len(rooms),
                'rooms': rooms[:limit],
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

@bp.route('/summary', methods=['GET'])
def get_summary():
    """获取系统总览数据"""
    try:
        live_room_model = LiveRoomModel()
        stats_model = LiveStatsModel()
        interaction_model = InteractionModel()

        # 获取正在直播的房间数
        live_rooms = live_room_model.get_all(where='live_status = 1', limit=1000)

        # 获取总观看人数
        conn = live_room_model.get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT SUM(total_watchers) FROM live_rooms')
        total_watchers = cursor.fetchone()[0] or 0
        cursor.close()
        conn.close()

        # 获取最近互动数据
        interactions = interaction_model.get_type_counts(minutes=60)
        total_interactions = sum(item['count'] for item in interactions)

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'live_rooms_count': len(live_rooms),
                'total_watchers': total_watchers,
                'total_interactions': total_interactions,
                'recent_interactions': interactions
            }
        })
    except Exception as e:
        return jsonify({
            'code': 500,
            'message': str(e),
            'data': None
        }), 500