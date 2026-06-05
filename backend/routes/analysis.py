"""
会话数据分析 API
"""
import logging
from flask import Blueprint, jsonify
from backend.services.session_analysis import SessionAnalysisService

logger = logging.getLogger(__name__)
bp = Blueprint('analysis', __name__)


@bp.route('/session/<int:session_id>', methods=['GET'])
def get_full_analysis(session_id):
    """获取完整分析报告"""
    try:
        service = SessionAnalysisService(session_id)
        report = service.get_full_report()
        if not report:
            return jsonify({'code': 404, 'message': 'Session not found', 'data': None}), 404
        return jsonify({'code': 200, 'message': 'success', 'data': report})
    except Exception as e:
        logger.error(f'获取分析报告失败: {e}')
        return jsonify({'code': 500, 'message': str(e), 'data': None}), 500


@bp.route('/session/<int:session_id>/overview', methods=['GET'])
def get_session_overview(session_id):
    """获取会话概览"""
    try:
        service = SessionAnalysisService(session_id)
        overview = service.get_overview()
        if not overview:
            return jsonify({'code': 404, 'message': 'Session not found', 'data': None}), 404
        return jsonify({'code': 200, 'message': 'success', 'data': overview})
    except Exception as e:
        logger.error(f'获取会话概览失败: {e}')
        return jsonify({'code': 500, 'message': str(e), 'data': None}), 500


@bp.route('/session/<int:session_id>/trend', methods=['GET'])
def get_session_trend(session_id):
    """获取热度趋势"""
    try:
        service = SessionAnalysisService(session_id)
        trend = service.get_trend()
        return jsonify({'code': 200, 'message': 'success', 'data': trend})
    except Exception as e:
        logger.error(f'获取热度趋势失败: {e}')
        return jsonify({'code': 500, 'message': str(e), 'data': None}), 500


@bp.route('/session/<int:session_id>/interaction', methods=['GET'])
def get_session_interaction(session_id):
    """获取互动分析"""
    try:
        service = SessionAnalysisService(session_id)
        interaction = service.get_interaction_analysis()
        return jsonify({'code': 200, 'message': 'success', 'data': interaction})
    except Exception as e:
        logger.error(f'获取互动分析失败: {e}')
        return jsonify({'code': 500, 'message': str(e), 'data': None}), 500


@bp.route('/session/<int:session_id>/anomaly', methods=['GET'])
def get_session_anomaly(session_id):
    """获取异常检测"""
    try:
        service = SessionAnalysisService(session_id)
        anomaly = service.get_anomaly_detection()
        return jsonify({'code': 200, 'message': 'success', 'data': anomaly})
    except Exception as e:
        logger.error(f'获取异常检测失败: {e}')
        return jsonify({'code': 500, 'message': str(e), 'data': None}), 500


@bp.route('/session/<int:session_id>/sentiment', methods=['GET'])
def get_session_sentiment(session_id):
    """获取情感分析"""
    try:
        service = SessionAnalysisService(session_id)
        sentiment = service.get_sentiment_analysis()
        return jsonify({'code': 200, 'message': 'success', 'data': sentiment})
    except Exception as e:
        logger.error(f'获取情感分析失败: {e}')
        return jsonify({'code': 500, 'message': str(e), 'data': None}), 500


@bp.route('/session/<int:session_id>/sentiment/trend', methods=['GET'])
def get_session_sentiment_trend(session_id):
    """获取情感变化趋势"""
    try:
        service = SessionAnalysisService(session_id)
        trend = service.get_sentiment_trend()
        return jsonify({'code': 200, 'message': 'success', 'data': trend})
    except Exception as e:
        logger.error(f'获取情感趋势失败: {e}')
        return jsonify({'code': 500, 'message': str(e), 'data': None}), 500


@bp.route('/session/<int:session_id>/user-profile', methods=['GET'])
def get_session_user_profile(session_id):
    """获取用户画像分析"""
    try:
        service = SessionAnalysisService(session_id)
        profile = service.get_user_profile()
        return jsonify({'code': 200, 'message': 'success', 'data': profile})
    except Exception as e:
        logger.error(f'获取用户画像失败: {e}')
        return jsonify({'code': 500, 'message': str(e), 'data': None}), 500


@bp.route('/session/<int:session_id>/radar', methods=['GET'])
def get_session_radar(session_id):
    """获取多维评估雷达图数据"""
    try:
        service = SessionAnalysisService(session_id)
        radar = service.get_radar_data()
        return jsonify({'code': 200, 'message': 'success', 'data': radar})
    except Exception as e:
        logger.error(f'获取雷达图数据失败: {e}')
        return jsonify({'code': 500, 'message': str(e), 'data': None}), 500
