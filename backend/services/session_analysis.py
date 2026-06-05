"""
会话数据分析服务
对指定采集会话进行多维度统计分析
"""
import logging
import random
from datetime import datetime
from collections import defaultdict
from backend.models.crawl_session import CrawlSessionModel
from backend.models.live_room import LiveRoomModel
from backend.models.live_stats import LiveStatsModel
from backend.models.interaction import InteractionModel
from backend.services.word_analyzer import WordAnalyzer
from backend.services.sentiment_analyzer import SentimentAnalyzer, SentimentAggregator

logger = logging.getLogger(__name__)


class SessionAnalysisService:
    """
    会话数据分析服务

    分析维度：
    1. 基础统计概览（时长、峰值、平均热度、互动总数）
    2. 热度变化趋势（折线图数据，每分钟一个点）
    3. 互动分析（各类型占比、礼物价值、弹幕高频词）
    4. 异常检测（热度突增/骤降告警）
    """

    TYPE_NAMES = {
        'danmu': '弹幕',
        'gift': '礼物',
        'guard': '舰长',
        'superchat': '醒目留言',
        'enter': '入场',
        'like': '点赞'
    }

    def __init__(self, session_id):
        self.session_id = session_id
        self.session_model = CrawlSessionModel()
        self.room_model = LiveRoomModel()
        self.stats_model = LiveStatsModel()
        self.interaction_model = InteractionModel()

        self.session = None
        self.room_ids = []
        # 缓存：避免同一会话的多个分析方法重复查询数据库
        self._danmu_cache: list[dict] | None = None
        self._stats_cache: list[dict] | None = None
        self._interaction_counts_cache: list[dict] | None = None

    def _load_session(self):
        """加载会话信息"""
        self.session = self.session_model.get_by_id(self.session_id)
        if self.session and self.session.get('room_ids'):
            import json
            try:
                self.room_ids = json.loads(self.session['room_ids']) if isinstance(self.session['room_ids'], str) else self.session['room_ids']
            except Exception:
                self.room_ids = []

    def _load_danmu_rows(self) -> list[dict]:
        """
        懒加载弹幕内容（带缓存，限制最多1000条防止超时）。
        全会话级分析只查询一次。
        """
        if self._danmu_cache is not None:
            return self._danmu_cache
        conn = self.interaction_model.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute('''
                SELECT content FROM live_interactions
                WHERE session_id = %s AND interaction_type = 'danmu'
                AND LENGTH(content) BETWEEN 2 AND 200
                ORDER BY timestamp DESC
                LIMIT 1000
            ''', (self.session_id,))
            self._danmu_cache = cursor.fetchall()
        finally:
            cursor.close()
            conn.close()
        return self._danmu_cache

    def _load_stats_rows(self) -> list[dict]:
        """
        懒加载热度历史（带缓存）。
        全会话级分析只查询一次。
        """
        if self._stats_cache is not None:
            return self._stats_cache
        self._stats_cache = self.stats_model.get_history(
            room_id=None, session_id=self.session_id, minutes=0
        )
        return self._stats_cache

    def _load_interaction_counts(self) -> list[dict]:
        """
        懒加载互动类型统计（带缓存）。
        全会话级分析只查询一次。
        """
        if self._interaction_counts_cache is not None:
            return self._interaction_counts_cache
        self._interaction_counts_cache = self.interaction_model.get_type_counts(
            session_id=self.session_id, minutes=0
        )
        return self._interaction_counts_cache

    # ─────────────── 1. 基础概览 ───────────────

    def get_overview(self):
        """
        获取会话基础统计概览
        """
        self._load_session()
        if not self.session:
            return None

        # 获取热度统计（共享缓存）
        stats_records = self._load_stats_rows()
        interaction_counts = self._load_interaction_counts()

        total_danmu = 0
        total_gifts = 0
        total_guard = 0
        total_superchat = 0
        total_enter = 0
        gift_value = 0

        for item in interaction_counts:
            t = item['interaction_type']
            c = float(item['count'] or 0)
            v = float(item['total_value'] or 0)
            if t == 'danmu':
                total_danmu = c
            elif t == 'gift':
                total_gifts = c
                gift_value = v
            elif t == 'guard':
                total_guard = c
            elif t == 'superchat':
                total_superchat = c
            elif t == 'enter':
                total_enter = c

        online_values = [float(r['online_count']) for r in stats_records] if stats_records else []
        peak_online = int(max(online_values)) if online_values else 0
        avg_online = int(sum(online_values) // len(online_values)) if online_values else 0

        total_interactions = total_danmu + total_gifts + total_guard + total_superchat + total_enter

        # 计算互动率
        if peak_online > 0:
            interaction_rate = round(total_danmu / peak_online * 100, 2)
        else:
            interaction_rate = 0

        # 时长格式化
        duration_s = self.session.get('duration_seconds', 0)
        if duration_s == 0 and self.session.get('started_at'):
            started = self.session['started_at']
            ended = self.session.get('ended_at')
            if started and ended:
                delta = ended - started
                duration_s = int(delta.total_seconds())

        # 计算互动指数
        danmu_density = round(total_danmu / max(duration_s / 60, 1), 1)
        if peak_online > 0:
            interaction_index = round((total_danmu + total_gifts * 10 + total_guard * 5) / peak_online * 100, 2)
            gift_index = round(gift_value / peak_online * 100, 2)
            popularity_index = round(peak_online / 10000, 2)
            overall_score = round(
                interaction_index * 0.4 + gift_index * 0.3 + min(popularity_index, 100) * 0.3, 2
            )
        else:
            interaction_index = 0
            gift_index = 0
            popularity_index = 0
            overall_score = 0

        # 弹幕情感分析（附加到概览，复用缓存数据）
        danmu_rows = self._load_danmu_rows()
        avg_sentiment = 0
        positive_ratio = 0
        if danmu_rows:
            texts = [r.get('content', '') for r in danmu_rows if r.get('content')]
            # 随机采样 100 条防止 SnowNLP 超时，同时保证分布均匀
            if len(texts) > 100:
                texts = random.sample(texts, 100)
            analyzer = SentimentAnalyzer()
            results = analyzer.batch_analyze(texts)
            agg = SentimentAggregator(results)
            dist = agg.get_distribution()
            avg_sentiment = dist['avg_score']
            positive_ratio = dist['positive']['percentage']

        return {
            'session_id': self.session_id,
            'session_name': self.session.get('session_name', ''),
            'platform': self.session.get('platform', 'bilibili'),
            'status': self.session.get('status', ''),
            'started_at': self._format_ts(self.session.get('started_at')),
            'ended_at': self._format_ts(self.session.get('ended_at')),
            'duration_seconds': duration_s,
            'duration_text': self._format_duration(duration_s),
            'room_count': len(self.room_ids),
            'room_ids': self.room_ids,
            'stats_records': len(stats_records),
            'peak_online': peak_online,
            'avg_online': avg_online,
            'total_interactions': total_interactions,
            'danmu_count': total_danmu,
            'gift_count': total_gifts,
            'guard_count': total_guard,
            'superchat_count': total_superchat,
            'enter_count': total_enter,
            'gift_value': gift_value,
            'interaction_rate': interaction_rate,
            'danmu_per_minute': round(total_danmu / max(duration_s / 60, 1), 1),
            'interaction_index': interaction_index,
            'gift_index': gift_index,
            'popularity_index': popularity_index,
            'overall_score': overall_score,
            'avg_sentiment': avg_sentiment,
            'positive_ratio': positive_ratio,
        }

    # ─────────────── 2. 热度趋势 ───────────────

    def get_trend(self):
        """
        获取热度变化趋势（按分钟聚合）
        """
        stats = self._load_stats_rows()  # 复用缓存
        logger.info(f'[会话 {self.session_id}] get_trend: 原始数据 {len(stats)} 条')

        if not stats:
            logger.warning(f'[会话 {self.session_id}] get_trend: 热度历史为空')
            return {'points': [], 'labels': [], 'avg_online': [], 'max_online': []}

        # 按分钟聚合
        by_minute = defaultdict(list)
        for r in stats:
            ts = r.get('timestamp')
            if ts:
                key = ts.strftime('%H:%M')
                val = r.get('online_count')
                if val is not None:
                    by_minute[key].append(max(0, int(val)))

        logger.info(f'[会话 {self.session_id}] get_trend: 聚合后 {len(by_minute)} 个分钟时间点，第一个时间点={list(by_minute.keys())[:3]}')
        sorted_keys = sorted(by_minute.keys())
        avg_points = []
        max_points = []
        session_max = 0

        for key in sorted_keys:
            vals = by_minute[key]
            if not vals:
                avg_points.append(0)
                max_points.append(0)
            else:
                minute_max = max(vals)
                avg_points.append(sum(vals) // len(vals))
                max_points.append(minute_max)
                if minute_max > session_max:
                    session_max = minute_max

        logger.info(f'[会话 {self.session_id}] get_trend: {len(sorted_keys)} 个时间点, session_max={session_max}')
        return {
            'labels': sorted_keys,
            'avg_online': avg_points,
            'max_online': max_points,
            'session_max': session_max,
            'point_count': len(sorted_keys)
        }

    # ─────────────── 3. 互动分析 ───────────────

    def get_interaction_analysis(self):
        """
        互动数据多维度分析
        """
        interaction_counts = self._load_interaction_counts()  # 复用缓存
        # 排除入场事件，只统计真实互动
        filtered_counts = [item for item in interaction_counts if item['interaction_type'] != 'enter']
        total = sum(item['count'] for item in filtered_counts) if filtered_counts else 0

        pie_data = []
        for item in filtered_counts:
            pie_data.append({
                'type': item['interaction_type'],
                'name': self.TYPE_NAMES.get(item['interaction_type'], item['interaction_type']),
                'value': item['count'] or 0,
                'total_value': item['total_value'] or 0,
                'percentage': round((item['count'] or 0) / total * 100, 2) if total > 0 else 0
            })

        pie_data.sort(key=lambda x: x['value'], reverse=True)

        # 礼物排行榜（取 Top 10）
        conn = self.interaction_model.get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute('''
            SELECT user_name, user_id, COUNT(*) as gift_count, SUM(value) as total_value
            FROM live_interactions
            WHERE session_id = %s AND interaction_type = 'gift'
            GROUP BY user_id, user_name
            ORDER BY total_value DESC
            LIMIT 10
        ''', (self.session_id,))
        gift_rank = cursor.fetchall()
        cursor.close()
        conn.close()

        # 弹幕高频词（Top 20，复用缓存弹幕数据）
        danmu_rows = self._load_danmu_rows()
        word_freq = self._count_keywords(danmu_rows, top_n=50)

        return {
            'total': total,
            'pie_chart': pie_data,
            'gift_rank': gift_rank,
            'word_frequency': word_freq
        }

    def _count_keywords(self, danmu_rows, top_n=20):
        """
        弹幕词频统计（基于 jieba 分词）

        Args:
            danmu_rows: 数据库查询结果列表，每项包含 'content' 字段
            top_n: 返回的高频词数量
        """
        danmu_texts = [row.get('content', '') for row in danmu_rows if row.get('content')]
        if not danmu_texts:
            return []

        analyzer = WordAnalyzer()
        result = analyzer.analyze_danmu(danmu_texts, min_length=2)
        return result[:top_n]

    def get_anomaly_detection(self):
        """
        增强型异常检测：热度突增/骤降 + 弹幕密度暴增 + 情感负面告警
        """
        stats = self._load_stats_rows()  # 复用缓存

        anomalies = []
        if not stats or len(stats) < 3:
            return {'anomalies': [], 'summary': '数据不足，无法进行异常检测'}

        # ── 热度异常 ──
        for i in range(1, len(stats)):
            prev = stats[i - 1]['online_count']
            curr = stats[i]['online_count']
            ts = stats[i]['timestamp']
            if prev == 0:
                continue
            change_pct = (curr - prev) / prev * 100
            if change_pct >= 30:
                anomalies.append({
                    'timestamp': ts.strftime('%H:%M:%S') if ts else '',
                    'category': 'heat',
                    'type': 'surge',
                    'from': prev,
                    'to': curr,
                    'change_pct': round(change_pct, 1),
                    'description': f'热度突增 {round(change_pct)}%，从 {prev} 升至 {curr}'
                })
            elif change_pct <= -30:
                anomalies.append({
                    'timestamp': ts.strftime('%H:%M:%S') if ts else '',
                    'category': 'heat',
                    'type': 'drop',
                    'from': prev,
                    'to': curr,
                    'change_pct': round(change_pct, 1),
                    'description': f'热度骤降 {round(change_pct)}%，从 {prev} 降至 {curr}'
                })

        # ── 弹幕密度暴增 ──
        danmu_density_anomalies = self._detect_danmu_density_anomalies()
        anomalies.extend(danmu_density_anomalies)

        # ── 情感负面预警 ──
        sentiment_anomalies = self._detect_sentiment_anomalies()
        anomalies.extend(sentiment_anomalies)

        # 按时间倒序
        anomalies.sort(key=lambda x: x['timestamp'], reverse=True)

        return {
            'anomalies': anomalies[-20:],  # 最多返回20条
            'total_anomalies': len(anomalies),
            'heat_anomalies': sum(1 for a in anomalies if a.get('category') == 'heat'),
            'density_anomalies': sum(1 for a in anomalies if a.get('category') == 'density'),
            'sentiment_anomalies': sum(1 for a in anomalies if a.get('category') == 'sentiment'),
        }

    def _detect_danmu_density_anomalies(self):
        """弹幕密度暴增检测"""
        anomalies = []
        conn = self.interaction_model.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute('''
                SELECT DATE_FORMAT(timestamp, '%H:%i') as minute_key,
                       COUNT(*) as cnt
                FROM live_interactions
                WHERE session_id = %s AND interaction_type = 'danmu'
                GROUP BY DATE_FORMAT(timestamp, '%H:%i')
                ORDER BY minute_key
            ''', (self.session_id,))
            rows = cursor.fetchall()
        finally:
            cursor.close()
            conn.close()

        if len(rows) < 3:
            return anomalies

        counts = [r['cnt'] for r in rows]
        avg = sum(counts) / len(counts)

        for r, cnt in zip(rows, counts):
            if avg > 0 and cnt > avg * 3:
                key = r['minute_key']
                anomalies.append({
                    'timestamp': key.split(' ')[-1][:8] if key else '',
                    'category': 'density',
                    'type': 'burst',
                    'value': cnt,
                    'avg': round(avg, 1),
                    'change_pct': round((cnt - avg) / avg * 100, 1),
                    'description': f'弹幕暴增 {round((cnt - avg) / avg * 100)}%，{cnt}条/分钟（均值 {round(avg, 1)}）'
                })

        return anomalies

    def _detect_sentiment_anomalies(self):
        """情感负面告警检测（每5分钟窗口）"""
        anomalies = []
        rows = self._load_danmu_rows()  # 复用缓存弹幕数据

        if len(rows) < 10:
            return anomalies

        texts = [r.get('content', '') for r in rows if r.get('content')]
        # 随机采样 100 条防止 SnowNLP 超时
        if len(texts) > 100:
            texts = random.sample(texts, 100)
        analyzer = SentimentAnalyzer()
        results = analyzer.batch_analyze(texts)

        agg = SentimentAggregator(results)
        dist = agg.get_distribution()

        neg_pct = dist['negative']['percentage']
        if neg_pct >= 30:
            anomalies.append({
                'timestamp': '',
                'category': 'sentiment',
                'type': 'negative_surge',
                'value': neg_pct,
                'description': f'负面弹幕占比过高: {neg_pct}%（共 {dist["negative"]["count"]} 条负面弹幕）'
            })

        return anomalies

    # ─────────────── 6. 情感分析 ───────────────

    def get_sentiment_analysis(self):
        """
        弹幕情感分析（全文档级别）
        """
        rows = self._load_danmu_rows()  # 复用缓存弹幕数据

        if not rows:
            return {
                'total': 0,
                'distribution': {
                    'positive': {'count': 0, 'percentage': 0},
                    'neutral': {'count': 0, 'percentage': 0},
                    'negative': {'count': 0, 'percentage': 0},
                    'avg_score': 0
                },
                'samples': {'positive': [], 'neutral': [], 'negative': []}
            }

        texts = [r.get('content', '') for r in rows if r.get('content')]

        # 随机采样 100 条防止 SnowNLP 超时
        if len(texts) > 100:
            texts = random.sample(texts, 100)
        analyzer = SentimentAnalyzer()
        results = analyzer.batch_analyze(texts)

        # 还原文本到结果中
        for i, r in enumerate(results):
            r['text'] = texts[i] if i < len(texts) else ''

        agg = SentimentAggregator(results)
        dist = agg.get_distribution()
        samples = agg.get_sample_examples(top_n=5)

        return {
            'total': len(results),
            'distribution': dist,
            'samples': samples
        }

    def get_sentiment_trend(self):
        """
        情感变化趋势（按分钟聚合）
        """
        conn = self.interaction_model.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute('''
                SELECT DATE_FORMAT(timestamp, '%H:%i:00') as minute_ts,
                       content
                FROM live_interactions
                WHERE session_id = %s AND interaction_type = 'danmu'
                AND LENGTH(content) BETWEEN 2 AND 200
                ORDER BY timestamp
                LIMIT 2000
            ''', (self.session_id,))
            rows = cursor.fetchall()
        finally:
            cursor.close()
            conn.close()

        if not rows:
            return {'labels': [], 'avg_scores': [], 'positive_counts': [], 'negative_counts': []}

        by_minute = defaultdict(list)
        for r in rows:
            key = r['minute_ts']
            if key:
                by_minute[key].append(r['content'])

        sorted_keys = sorted(by_minute.keys())
        analyzer = SentimentAnalyzer()

        labels = []
        avg_scores = []
        positive_counts = []
        negative_counts = []

        for key in sorted_keys:
            texts = by_minute[key]
            results = analyzer.batch_analyze(texts, limit=100)
            agg = SentimentAggregator(results)
            dist = agg.get_distribution()

            minute_label = key[:5]  # 截取 HH:MM
            labels.append(minute_label)
            avg_scores.append(dist['avg_score'])
            positive_counts.append(dist['positive']['count'])
            negative_counts.append(dist['negative']['count'])

        return {
            'labels': labels,
            'avg_scores': avg_scores,
            'positive_counts': positive_counts,
            'negative_counts': negative_counts,
            'point_count': len(labels)
        }

    # ─────────────── 7. 综合报告 ───────────────

    def get_full_report(self):
        """
        获取完整分析报告（所有维度汇总）
        """
        overview = self.get_overview()
        if not overview:
            return None

        return {
            'overview': overview,
            'trend': self.get_trend(),
            'interaction': self.get_interaction_analysis(),
            'anomaly': self.get_anomaly_detection(),
            'sentiment': self.get_sentiment_analysis(),
            'sentiment_trend': self.get_sentiment_trend(),
        }

    # ─────────────── 8. 用户画像 ───────────────

    def get_user_profile(self):
        """
        用户行为画像分析

        分析维度：
        1. 活跃用户 Top 20（弹幕最多的用户）
        2. 用户活跃时段分布
        3. 用户互动类型偏好
        4. 用户等级分布（如果数据中有等级信息）
        5. 用户发言长度统计（活跃 vs 沉默用户）
        6. 用户参与深度（弹幕密度 vs 房间人数）
        """
        conn = self.interaction_model.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            # 弹幕用户活跃度统计
            cursor.execute('''
                SELECT user_id, user_name,
                       COUNT(*) as danmu_count,
                       AVG(LENGTH(content)) as avg_len
                FROM live_interactions
                WHERE session_id = %s AND interaction_type = 'danmu'
                GROUP BY user_id, user_name
                ORDER BY danmu_count DESC
                LIMIT 20
            ''', (self.session_id,))
            danmu_users = cursor.fetchall()

            # 用户发言长度分布
            cursor.execute('''
                SELECT
                    COUNT(*) as total_users,
                    AVG(char_count) as avg_chars,
                    MAX(char_count) as max_chars,
                    MIN(char_count) as min_chars,
                    SUM(CASE WHEN char_count <= 5 THEN 1 ELSE 0 END) as short_users,
                    SUM(CASE WHEN char_count > 5 AND char_count <= 20 THEN 1 ELSE 0 END) as mid_users,
                    SUM(CASE WHEN char_count > 20 THEN 1 ELSE 0 END) as long_users
                FROM (
                    SELECT LENGTH(content) as char_count
                    FROM live_interactions
                    WHERE session_id = %s AND interaction_type = 'danmu'
                ) as t
            ''', (self.session_id,))
            len_dist = cursor.fetchone()

            # 用户互动类型偏好
            cursor.execute('''
                SELECT user_id, user_name,
                       SUM(CASE WHEN interaction_type = 'danmu' THEN 1 ELSE 0 END) as danmu_cnt,
                       SUM(CASE WHEN interaction_type = 'gift' THEN 1 ELSE 0 END) as gift_cnt,
                       SUM(CASE WHEN interaction_type = 'guard' THEN 1 ELSE 0 END) as guard_cnt,
                       SUM(CASE WHEN interaction_type = 'enter' THEN 1 ELSE 0 END) as enter_cnt,
                       COUNT(*) as total_actions
                FROM live_interactions
                WHERE session_id = %s AND user_id IS NOT NULL AND user_id != ''
                GROUP BY user_id, user_name
                HAVING total_actions >= 3
                ORDER BY total_actions DESC
                LIMIT 10
            ''', (self.session_id,))
            user_prefs = cursor.fetchall()

            # 弹幕时间分布（按小时统计用户参与）
            cursor.execute('''
                SELECT DATE_FORMAT(MIN(timestamp), '%H') as hour,
                       COUNT(DISTINCT user_id) as active_users,
                       COUNT(*) as danmu_count
                FROM live_interactions
                WHERE session_id = %s AND interaction_type = 'danmu'
                GROUP BY DATE_FORMAT(timestamp, '%%Y-%%m-%%d %%H')
                ORDER BY hour
            ''', (self.session_id,))
            hourly = cursor.fetchall()

            # 沉默用户 vs 活跃用户
            cursor.execute('''
                SELECT
                    COUNT(DISTINCT CASE WHEN danmu_count = 1 THEN user_id END) as lurkers,
                    COUNT(DISTINCT CASE WHEN danmu_count BETWEEN 2 AND 5 THEN user_id END) as casual,
                    COUNT(DISTINCT CASE WHEN danmu_count BETWEEN 6 AND 20 THEN user_id END) as active,
                    COUNT(DISTINCT CASE WHEN danmu_count > 20 THEN user_id END) as hardcore
                FROM (
                    SELECT user_id, COUNT(*) as danmu_count
                    FROM live_interactions
                    WHERE session_id = %s AND interaction_type = 'danmu'
                    GROUP BY user_id
                ) as t
            ''', (self.session_id,))
            user_engagement = cursor.fetchone()

            # 礼物用户（付费用户分析）
            cursor.execute('''
                SELECT user_name, user_id,
                       COUNT(*) as gift_count,
                       SUM(value) as total_value,
                       GROUP_CONCAT(DISTINCT content SEPARATOR ', ') as gift_types
                FROM live_interactions
                WHERE session_id = %s AND interaction_type = 'gift'
                GROUP BY user_id, user_name
                ORDER BY total_value DESC
                LIMIT 10
            ''', (self.session_id,))
            gift_users = cursor.fetchall()

            # 舰长用户分析
            cursor.execute('''
                SELECT COUNT(DISTINCT user_id) as guard_users,
                       COUNT(*) as guard_events
                FROM live_interactions
                WHERE session_id = %s AND interaction_type = 'guard'
            ''', (self.session_id,))
            guard_data = cursor.fetchone()

        finally:
            cursor.close()
            conn.close()

        # 汇总各类型用户数
        total_users = len(danmu_users)
        lurkers = user_engagement['lurkers'] or 0
        casual = user_engagement['casual'] or 0
        active = user_engagement['active'] or 0
        hardcore = user_engagement['hardcore'] or 0

        # 用户参与深度指标
        self._load_session()
        duration_s = self.session.get('duration_seconds', 0) if self.session else 0
        if duration_s == 0 and self.session and self.session.get('started_at') and self.session.get('ended_at'):
            delta = self.session['ended_at'] - self.session['started_at']
            duration_s = int(delta.total_seconds())

        stats_conn = self.stats_model.get_connection()
        stats_cur = stats_conn.cursor(dictionary=True)
        try:
            stats_cur.execute('''
                SELECT AVG(online_count) as avg_online, MAX(online_count) as peak_online
                FROM live_stats_history
                WHERE session_id = %s
            ''', (self.session_id,))
            room_stats = stats_cur.fetchone()
        finally:
            stats_cur.close()
            stats_conn.close()

        avg_online = room_stats['avg_online'] or 0 if room_stats else 0
        peak_online = room_stats['peak_online'] or 0 if room_stats else 0

        return {
            'total_active_users': total_users,
            'lurker_count': lurkers,       # 只发1条弹幕的潜水用户
            'casual_count': casual,        # 2-5条的普通用户
            'active_count': active,        # 6-20条的活跃用户
            'hardcore_count': hardcore,    # 20+条的核心用户
            'engagement_rate': round(active / max(total_users, 1) * 100, 1),
            'hardcore_rate': round(hardcore / max(total_users, 1) * 100, 1),
            'avg_danmu_length': round(len_dist['avg_chars'] or 0, 1),
            'max_chars': len_dist['max_chars'] or 0,
            'min_chars': len_dist['min_chars'] or 0,
            'user_danmu_distribution': {
                'short': len_dist['short_users'] or 0,   # <=5字
                'medium': len_dist['mid_users'] or 0,    # 6-20字
                'long': len_dist['long_users'] or 0,     # >20字
            },
            'top_danmu_users': danmu_users,
            'top_gift_users': gift_users,
            'guard_users': guard_data['guard_users'] or 0,
            'guard_events': guard_data['guard_events'] or 0,
            'hourly_distribution': hourly,
            'user_preferences': user_prefs,
            'participation_depth': {
                'avg_users_per_minute': round(total_users / max(duration_s / 60, 1), 1),
                'danmu_per_user': round(sum(u['danmu_count'] for u in danmu_users) / max(total_users, 1), 2),
                'room_avg_online': int(avg_online),
                'room_peak_online': int(peak_online),
                'participation_ratio': round(total_users / max(peak_online, 1) * 100, 2),
            }
        }

    # ─────────────── 9. 多维评估雷达图 ───────────────

    def get_radar_data(self):
        """
        多维度评估雷达图数据

        评估维度：
        1. 人气维度 (popularity)    - 峰值在线、平均在线人气水平
        2. 互动维度 (interaction)   - 弹幕密度、互动指数
        3. 商业维度 (commercial)   - 礼物价值、舰长数量
        4. 留存维度 (retention)     - 弹幕趋势稳定性、情感健康度
        5. 内容维度 (content)      - 弹幕长度质量、正面弹幕占比

        每个维度归一化到 [0, 100] 分
        """
        danmu_rows = self._load_danmu_rows()  # 复用缓存弹幕数据

        self._load_session()
        if not self.session:
            return None

        duration_s = self.session.get('duration_seconds', 0)
        if duration_s == 0 and self.session.get('started_at') and self.session.get('ended_at'):
            delta = self.session['ended_at'] - self.session['started_at']
            duration_s = int(delta.total_seconds())

        interaction_counts = self._load_interaction_counts()  # 复用缓存
        total_danmu = 0
        total_gifts = 0
        total_guard = 0
        gift_value = 0
        for item in interaction_counts:
            t = item['interaction_type']
            c = float(item['count'] or 0)
            v = float(item['total_value'] or 0)
            if t == 'danmu':
                total_danmu = c
            elif t == 'gift':
                total_gifts = c
                gift_value = v
            elif t == 'guard':
                total_guard = c

        stats = self._load_stats_rows()  # 复用缓存
        online_values = [float(r['online_count']) for r in stats] if stats else []
        peak_online = int(max(online_values)) if online_values else 0
        avg_online = int(sum(online_values) // len(online_values)) if online_values else 0

        duration_min = max(duration_s / 60, 1)
        danmu_density = total_danmu / duration_min

        if peak_online > 0:
            interaction_index = (total_danmu + total_gifts * 10 + total_guard * 5) / peak_online * 100
        else:
            interaction_index = 0

        avg_sentiment = 0
        positive_ratio = 0
        if danmu_rows:
            texts = [r.get('content', '') for r in danmu_rows if r.get('content')]
            # 随机采样 100 条防止 SnowNLP 超时，同时保证分布均匀
            if len(texts) > 100:
                texts = random.sample(texts, 100)
            analyzer = SentimentAnalyzer()
            results = analyzer.batch_analyze(texts)
            agg = SentimentAggregator(results)
            dist = agg.get_distribution()
            avg_sentiment = dist['avg_score']
            positive_ratio = dist['positive']['percentage']

        danmu_texts = [r.get('content', '') for r in danmu_rows if r.get('content')]
        avg_danmu_len = sum(len(t) for t in danmu_texts) / max(len(danmu_texts), 1)

        # ── 归一化评分（0-100）────────────────────────
        # 人气维度：峰值归一化，基准线 10w
        popularity_score = min(round(peak_online / 1000, 1), 100)
        # 互动维度：弹幕密度+互动指数综合
        density_score = min(round(danmu_density / 5 * 100, 1), 100)
        interaction_score = min(round(interaction_index / 50 * 100, 1), 100)
        interaction_dim = round((density_score * 0.4 + interaction_score * 0.6), 1)
        # 商业维度：礼物价值 + 舰长数综合
        gift_score = min(round(gift_value / 1000 * 100, 1), 100)
        guard_score = min(round(total_guard * 10, 1), 100)
        commercial_dim = round(gift_score * 0.7 + guard_score * 0.3, 1)
        # 留存维度：弹幕趋势稳定性 + 情感健康度
        retention_sentiment = min(round(avg_sentiment * 100, 1), 100)
        retention_positive = positive_ratio
        retention_dim = round(retention_sentiment * 0.5 + retention_positive * 0.5, 1)
        # 内容维度：弹幕长度质量 + 正面率
        content_len_score = min(round(avg_danmu_len / 15 * 100, 1), 100)
        content_dim = round(content_len_score * 0.4 + positive_ratio * 0.6, 1)

        return {
            'session_id': self.session_id,
            'session_name': self.session.get('session_name', ''),
            'dimensions': [
                {
                    'name': '人气',
                    'key': 'popularity',
                    'value': popularity_score,
                    'detail': f'峰值 {peak_online} / 均值 {avg_online}'
                },
                {
                    'name': '互动',
                    'key': 'interaction',
                    'value': interaction_dim,
                    'detail': f'弹幕密度 {danmu_density:.1f}条/分 · 互动指数 {interaction_index:.1f}'
                },
                {
                    'name': '商业',
                    'key': 'commercial',
                    'value': commercial_dim,
                    'detail': f'礼物价值 {gift_value:.0f} · 舰长 {total_guard}人'
                },
                {
                    'name': '留存',
                    'key': 'retention',
                    'value': retention_dim,
                    'detail': f'情感得分 {avg_sentiment:.2f} · 正面率 {positive_ratio:.1f}%'
                },
                {
                    'name': '内容',
                    'key': 'content',
                    'value': content_dim,
                    'detail': f'平均长度 {avg_danmu_len:.1f}字 · 正面率 {positive_ratio:.1f}%'
                },
            ],
            'raw': {
                'peak_online': peak_online,
                'avg_online': avg_online,
                'total_danmu': total_danmu,
                'danmu_density': round(danmu_density, 1),
                'interaction_index': round(interaction_index, 2),
                'gift_value': gift_value,
                'total_guard': total_guard,
                'avg_sentiment': avg_sentiment,
                'positive_ratio': positive_ratio,
                'avg_danmu_length': round(avg_danmu_len, 1),
                'overall_score': round(
                    (popularity_score * 0.2 + interaction_dim * 0.3 + commercial_dim * 0.2 +
                     retention_dim * 0.15 + content_dim * 0.15), 1
                )
            }
        }

    # ─────────────── 工具函数 ───────────────

    @staticmethod
    def _format_ts(ts):
        if not ts:
            return ''
        if isinstance(ts, str):
            return ts
        return ts.strftime('%Y-%m-%d %H:%M:%S')

    @staticmethod
    def _format_duration(seconds):
        if seconds < 60:
            return f'{seconds}秒'
        elif seconds < 3600:
            m = seconds // 60
            s = seconds % 60
            return f'{m}分{s}秒'
        else:
            h = seconds // 3600
            m = (seconds % 3600) // 60
            s = seconds % 60
            return f'{h}时{m}分{s}秒'
