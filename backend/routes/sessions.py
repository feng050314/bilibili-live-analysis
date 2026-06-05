"""
采集会话管理路由
"""
import logging
from flask import Blueprint, jsonify, request
from backend.models.crawl_session import CrawlSessionModel

logger = logging.getLogger(__name__)
bp = Blueprint('sessions', __name__)
session_model = CrawlSessionModel()


@bp.route('/', methods=['GET'])
def list_sessions():
    """获取会话列表"""
    try:
        limit = request.args.get('limit', 50, type=int)
        status = request.args.get('status', type=str)
        sessions = session_model.get_all(limit=min(limit, 200), status=status if status else None)
        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'total': len(sessions),
                'sessions': sessions
            }
        })
    except Exception as e:
        logger.error(f'获取会话列表失败: {e}')
        return jsonify({'code': 500, 'message': str(e), 'data': None}), 500


@bp.route('/', methods=['POST'])
def create_session():
    """创建新会话"""
    try:
        data = request.get_json() or {}
        name = data.get('name', '')
        platform = data.get('platform', 'bilibili')
        room_ids = data.get('room_ids', [])

        session_id = session_model.create(
            session_name=name,
            platform=platform,
            room_ids=room_ids
        )

        return jsonify({
            'code': 200,
            'message': 'Session created',
            'data': {'session_id': session_id}
        })
    except Exception as e:
        logger.error(f'创建会话失败: {e}')
        return jsonify({'code': 500, 'message': str(e), 'data': None}), 500


@bp.route('/<int:session_id>', methods=['GET'])
def get_session(session_id):
    """获取会话详情"""
    try:
        session = session_model.get_by_id(session_id)
        if not session:
            return jsonify({'code': 404, 'message': 'Session not found', 'data': None}), 404
        return jsonify({'code': 200, 'message': 'success', 'data': session})
    except Exception as e:
        logger.error(f'获取会话失败: {e}')
        return jsonify({'code': 500, 'message': str(e), 'data': None}), 500


@bp.route('/<int:session_id>/end', methods=['POST'])
def end_session(session_id):
    """结束会话"""
    try:
        session = session_model.get_by_id(session_id)
        if not session:
            return jsonify({'code': 404, 'message': 'Session not found', 'data': None}), 404
        if session['status'] != 'running':
            return jsonify({'code': 400, 'message': 'Session already ended', 'data': None}), 400

        data = request.get_json() or {}
        status = data.get('status', 'completed')
        session_model.end(session_id, status=status)

        return jsonify({'code': 200, 'message': 'Session ended', 'data': {'session_id': session_id}})
    except Exception as e:
        logger.error(f'结束会话失败: {e}')
        return jsonify({'code': 500, 'message': str(e), 'data': None}), 500


@bp.route('/<int:session_id>', methods=['DELETE'])
def delete_session(session_id):
    """删除会话及关联数据"""
    try:
        session = session_model.get_by_id(session_id)
        if not session:
            return jsonify({'code': 404, 'message': 'Session not found', 'data': None}), 404

        session_model.delete(session_id)
        return jsonify({'code': 200, 'message': 'Session deleted', 'data': {'session_id': session_id}})
    except Exception as e:
        logger.error(f'删除会话失败: {e}')
        return jsonify({'code': 500, 'message': str(e), 'data': None}), 500
