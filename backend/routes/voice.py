"""
语音分析 API 路由
"""
from flask import Blueprint, jsonify

from backend.models.voice_transcript import VoiceTranscriptModel
from backend.services.voice_danmu_alignment import VoiceDanmuAlignment
from crawler.voice_capture import get_capture_status

bp = Blueprint('voice', __name__)


@bp.route('/session/<int:session_id>/voice/status', methods=['GET'])
def get_voice_status(session_id):
    """获取该会话的语音采集状态"""
    try:
        status = get_capture_status(session_id)
        return jsonify({'code': 200, 'message': 'success', 'data': status})
    except Exception as e:
        return jsonify({'code': 500, 'message': str(e), 'data': None}), 500


@bp.route('/session/<int:session_id>/voice/overview', methods=['GET'])
def get_voice_overview(session_id):
    """获取语音转写概览"""
    try:
        model = VoiceTranscriptModel()
        overview = model.get_overview(session_id)

        if overview['total_segments'] == 0:
            return jsonify({
                'code': 200,
                'message': '暂无语音转写数据',
                'data': overview,
            })

        return jsonify({'code': 200, 'message': 'success', 'data': overview})
    except Exception as e:
        return jsonify({'code': 500, 'message': str(e), 'data': None}), 500


@bp.route('/session/<int:session_id>/voice/alignment', methods=['GET'])
def get_voice_alignment(session_id):
    """语音-弹幕话题对齐分析（核心 API）"""
    try:
        aligner = VoiceDanmuAlignment(session_id)
        report = aligner.get_alignment_report()

        if report['summary']['total_windows'] == 0:
            return jsonify({
                'code': 200,
                'message': '暂无足够数据进行话题对齐分析（需要语音转写数据）',
                'data': report,
            })

        return jsonify({'code': 200, 'message': 'success', 'data': report})
    except Exception as e:
        return jsonify({'code': 500, 'message': str(e), 'data': None}), 500


@bp.route('/session/<int:session_id>/voice/recent', methods=['GET'])
def get_voice_recent(session_id):
    """获取最近 N 条转写文本（实时预览）"""
    try:
        from flask import request
        limit = request.args.get('limit', 10, type=int)
        limit = min(max(limit, 1), 50)

        model = VoiceTranscriptModel()
        records = model.get_latest(session_id, limit)

        data = [
            {
                'id': r['id'],
                'time_range': f"{r['start_time']}-{r['end_time']}",
                'transcript_text': r['transcript_text'],
                'word_count': r['word_count'],
                'wpm': r['wpm'],
                'confidence': r['confidence'],
            }
            for r in records
        ]

        return jsonify({'code': 200, 'message': 'success', 'data': data})
    except Exception as e:
        return jsonify({'code': 500, 'message': str(e), 'data': None}), 500
