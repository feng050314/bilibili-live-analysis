"""
词频分析路由
提供弹幕高频词统计 API
"""
from flask import Blueprint, jsonify, request
from backend.models.interaction import InteractionModel
from backend.services.word_analyzer import analyze_danmu_content

bp = Blueprint('word', __name__)


@bp.route('/top-words', methods=['GET'])
def get_top_words():
    """
    获取弹幕高频词统计

    Query Parameters:
        - session_id: 会话ID（可选，不填则查询全部）
        - room_id: 直播间ID（可选）
        - limit: 返回数量，默认 20，最大 100
        - danmu_only: 是否只分析弹幕，1/0，默认 1

    Returns:
        {
            "code": 200,
            "data": {
                "words": [{"word": "词", "count": 100}, ...],
                "stats": {
                    "total_danmu": 1000,
                    "total_words": 5000,
                    "unique_words": 800,
                    "avg_words_per_danmu": 5.0
                }
            }
        }
    """
    try:
        session_id = request.args.get('session_id', type=int)
        room_id = request.args.get('room_id', type=int)
        limit = request.args.get('limit', 20, type=int)
        danmu_only = request.args.get('danmu_only', 1, type=int)

        # 限制返回数量
        limit = min(max(1, limit), 100)

        # 从数据库获取弹幕内容
        interaction_model = InteractionModel()
        danmu_list = interaction_model.get_danmu_content(
            session_id=session_id,
            room_id=room_id,
            danmu_only=(danmu_only == 1)
        )

        if not danmu_list:
            return jsonify({
                'code': 200,
                'message': '暂无弹幕数据',
                'data': {
                    'words': [],
                    'stats': {
                        'total_danmu': 0,
                        'total_words': 0,
                        'unique_words': 0,
                        'avg_words_per_danmu': 0
                    }
                }
            })

        # 词频分析
        result = analyze_danmu_content(danmu_list, top_n=limit)

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': result
        })

    except Exception as e:
        return jsonify({
            'code': 500,
            'message': str(e),
            'data': None
        }), 500


@bp.route('/word-trend', methods=['GET'])
def get_word_trend():
    """
    获取关键词趋势（指定词汇在不同时间段的频率变化）

    Query Parameters:
        - session_id: 会话ID
        - words: 关键词列表，逗号分隔，如 "主播,厉害,加油"
        - points: 时间分段数，默认 10

    Returns:
        {
            "code": 200,
            "data": {
                "words": ["主播", "厉害"],
                "times": ["10:00", "10:05", ...],
                "series": [
                    {"name": "主播", "data": [5, 8, 3, ...]},
                    {"name": "厉害", "data": [3, 5, 7, ...]}
                ]
            }
        }
    """
    try:
        session_id = request.args.get('session_id', type=int)
        words_str = request.args.get('words', '')
        points = request.args.get('points', 10, type=int)

        if not session_id:
            return jsonify({
                'code': 400,
                'message': 'session_id 参数必填',
                'data': None
            }), 400

        if not words_str:
            return jsonify({
                'code': 400,
                'message': 'words 参数必填',
                'data': None
            }), 400

        # 解析关键词
        words = [w.strip() for w in words_str.split(',') if w.strip()][:5]
        if not words:
            return jsonify({
                'code': 400,
                'message': 'words 参数至少需要提供一个有效关键词',
                'data': None
            }), 400

        # 获取该会话的弹幕数据
        interaction_model = InteractionModel()
        danmu_data = interaction_model.get_danmu_with_time(session_id)

        if not danmu_data:
            return jsonify({
                'code': 200,
                'message': '暂无数据',
                'data': {
                    'words': words,
                    'times': [],
                    'series': []
                }
            })

        # 按时间分段（均分为 points 个时间段）
        points = min(max(1, points), 20)
        total = len(danmu_data)
        segment_size = max(1, total // points)

        # 收集所有时间点
        all_timestamps = [r['timestamp'] for r in danmu_data]
        if all_timestamps:
            start_ts = all_timestamps[0]
            end_ts = all_timestamps[-1]
            total_seconds = max(1, (end_ts - start_ts).total_seconds())
        else:
            start_ts = end_ts = None
            total_seconds = 1

        # 按时间段聚合弹幕
        series_data = []
        for kw in words:
            kw_lower = kw.lower()
            kw_counts = []
            for seg_idx in range(points):
                seg_start = seg_idx * segment_size
                seg_end = min((seg_idx + 1) * segment_size, total)
                count = sum(
                    1 for r in danmu_data[seg_start:seg_end]
                    if kw_lower in str(r.get('content', '')).lower()
                )
                kw_counts.append(count)
            series_data.append({'name': kw, 'data': kw_counts})

        # 生成时间标签
        if start_ts and end_ts:
            labels = []
            for seg_idx in range(points):
                seg_pos = seg_idx / max(points - 1, 1)
                seg_ts = start_ts + (end_ts - start_ts) * seg_pos
                labels.append(seg_ts.strftime('%H:%M'))
        else:
            labels = []

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'words': words,
                'times': labels,
                'series': series_data
            }
        })

    except Exception as e:
        return jsonify({
            'code': 500,
            'message': str(e),
            'data': None
        }), 500


@bp.route('/word-cloud', methods=['GET'])
def get_word_cloud():
    """
    获取词云数据（适合前端词云组件）

    Query Parameters:
        - session_id: 会话ID（可选）
        - room_id: 直播间ID（可选）
        - limit: 返回数量，默认 50

    Returns:
        {
            "code": 200,
            "data": [
                {"name": "词", "value": 100},
                ...
            ]
        }
    """
    try:
        session_id = request.args.get('session_id', type=int)
        room_id = request.args.get('room_id', type=int)
        limit = request.args.get('limit', 50, type=int)

        limit = min(max(1, limit), 100)

        # 获取词频数据
        interaction_model = InteractionModel()
        danmu_list = interaction_model.get_danmu_content(
            session_id=session_id,
            room_id=room_id,
            danmu_only=True
        )

        if not danmu_list:
            return jsonify({
                'code': 200,
                'message': '暂无弹幕数据',
                'data': []
            })

        # 分析词频
        result = analyze_danmu_content(danmu_list, top_n=limit)

        # 转换为词云格式
        word_cloud = [
            {'name': item['word'], 'value': item['count']}
            for item in result['words']
        ]

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': word_cloud
        })

    except Exception as e:
        return jsonify({
            'code': 500,
            'message': str(e),
            'data': None
        }), 500
