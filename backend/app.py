"""
Flask 应用入口
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import Flask, jsonify, send_from_directory
from flask_cors import CORS

from backend.config import APP_CONFIG
from backend.routes import lives, stats, crawl, sessions, analysis, voice


def create_app(enable_scheduler=False, serve_frontend_static=False):
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    frontend_root = os.path.join(project_root, 'frontend')

    app = Flask(__name__)
    app.config['SECRET_KEY'] = APP_CONFIG['secret_key']

    if serve_frontend_static:
        @app.route('/')
        def serve_index():
            return send_from_directory(frontend_root, 'index.html')

        @app.route('/sessions.html')
        def serve_sessions():
            return send_from_directory(frontend_root, 'sessions.html')

        @app.route('/analysis.html')
        def serve_analysis():
            return send_from_directory(frontend_root, 'analysis.html')

        @app.route('/<path:filename>')
        def serve_static(filename):
            return send_from_directory(frontend_root, filename)
    else:
        @app.route('/')
        def index():
            return jsonify({
                'service': 'B站直播数据可视化系统',
                'version': '1.0.0',
                'endpoints': {
                    'lives': '/api/lives',
                    'stats': '/api/stats',
                    'crawl': '/api/crawl',
                    'sessions': '/api/sessions',
                    'analysis': '/api/analysis',
                    'health': '/api/health'
                }
            })

    CORS(app, resources={r"/api/*": {"origins": "*"}})

    app.register_blueprint(lives.bp, url_prefix='/api/lives')
    app.register_blueprint(stats.bp, url_prefix='/api/stats')
    app.register_blueprint(crawl.bp, url_prefix='/api/crawl')
    app.register_blueprint(sessions.bp, url_prefix='/api/sessions')
    app.register_blueprint(analysis.bp, url_prefix='/api/analysis')
    app.register_blueprint(voice.bp, url_prefix='/api/analysis')

    @app.route('/api/health')
    def health():
        return jsonify({'status': 'ok', 'service': 'bilibili-live-backend'})

    # 启动时初始化数据库表
    with app.app_context():
        try:
            from backend.models.live_room import LiveRoomModel
            from backend.models.live_stats import LiveStatsModel
            from backend.models.interaction import InteractionModel
            from backend.models.crawl_session import CrawlSessionModel
            from backend.models.monitored_room import MonitoredRoomModel
            from backend.models.voice_transcript import VoiceTranscriptModel

            LiveRoomModel().init_table()
            LiveStatsModel().init_table()
            InteractionModel().init_table()
            CrawlSessionModel().init_table()
            MonitoredRoomModel().init_table()
            VoiceTranscriptModel().init_table()
        except Exception as e:
            if APP_CONFIG.get('debug', True):
                app.logger.warning(f'数据库初始化失败: {e}，部分功能可能不可用')
            else:
                raise RuntimeError(f'数据库初始化失败（生产模式不允许启动）: {e}')

    # 启动调度器
    if enable_scheduler:
        try:
            from backend.scheduler import start_scheduler
            start_scheduler()
        except Exception as e:
            app.logger.warning(f'调度器启动失败: {e}')

    return app


def serve_frontend():
    app = create_app(enable_scheduler=True, serve_frontend_static=True)
    app.run(
        host=APP_CONFIG['host'],
        port=APP_CONFIG['port'],
        debug=APP_CONFIG['debug']
    )


if __name__ == '__main__':
    serve_frontend()
