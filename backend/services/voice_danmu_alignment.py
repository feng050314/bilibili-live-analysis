"""
语音-弹幕话题对齐分析服务

以 30 秒为时间窗口，对齐主播转写文本和弹幕文本，
分析话题的重叠、扩散与分化，量化观众的主动性。
"""
import logging
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple

from backend.models.voice_transcript import VoiceTranscriptModel
from backend.models.interaction import InteractionModel
from backend.services.word_analyzer import WordAnalyzer
from backend.services.sentiment_analyzer import SentimentAnalyzer

logger = logging.getLogger(__name__)

# 主播话语专用的额外停用词（语气词、口头禅）
ANCHOR_STOPWORDS = {
    '嗯', '啊', '哦', '呀', '哈', '呃', '噢', '诶', '唉', '哎',
    '喂', '嗨', '哇', '哟', '嘞', '嘛', '咧', '咯', '喽',
    '这个', '那个', '然后', '就是', '然后呢', '然后就',
    '怎么说', '怎么说呢', '这么', '那么', '这样', '那样',
    '对对对', '对对', '是是是', '是是', '好吧', '行吧',
    '没毛病', '没问题', '没问题的', '好',
}

# 30 秒时间窗口
DEFAULT_WINDOW_SECONDS = 30


class VoiceDanmuAlignment:
    """
    语音-弹幕话题对齐分析器。
    """

    def __init__(self, session_id: int, window_seconds: int = DEFAULT_WINDOW_SECONDS):
        self.session_id = session_id
        self.window_seconds = window_seconds
        self._voice_transcripts: List[dict] = []
        self._danmu_list: List[dict] = []
        self._anchor_analyzer = WordAnalyzer()
        self._danmu_analyzer = WordAnalyzer()
        self._sentiment = SentimentAnalyzer()

    def load_data(self):
        """加载该会话的转写数据和弹幕数据"""
        try:
            self._voice_transcripts = VoiceTranscriptModel().get_by_session(self.session_id)
        except Exception as e:
            logger.error(f'[Alignment] 加载转写数据失败: {e}')
            self._voice_transcripts = []

        try:
            danmu_rows = InteractionModel().get_danmu_with_time(self.session_id)
            self._danmu_list = danmu_rows or []
        except Exception as e:
            logger.error(f'[Alignment] 加载弹幕数据失败: {e}')
            self._danmu_list = []

    def _build_windows(self) -> List[dict]:
        """
        按时间窗口切分数据。

        以主播第一个转写片段的 start_time 为起始锚点，
        每 30 秒为一个窗口。
        """
        if not self._voice_transcripts:
            return []

        first_start = self._voice_transcripts[0]['start_time']
        if isinstance(first_start, str):
            first_start = datetime.strptime(first_start, '%Y-%m-%d %H:%M:%S')

        last_end = self._voice_transcripts[-1]['end_time']
        if isinstance(last_end, str):
            last_end = datetime.strptime(last_end, '%Y-%m-%d %H:%M:%S')

        windows = []
        current = first_start

        while current <= last_end:
            window_start = current
            window_end = current + timedelta(seconds=self.window_seconds)

            anchor_segments = [
                seg for seg in self._voice_transcripts
                if self._time_in_range(seg['start_time'], seg['end_time'],
                                        window_start, window_end)
            ]
            anchor_text = ' '.join(
                seg['transcript_text'] for seg in anchor_segments
            )

            danmu_in_window = [
                d for d in self._danmu_list
                if self._ts_in_range(d['timestamp'], window_start, window_end)
            ]
            danmu_texts = [d['content'] for d in danmu_in_window if d.get('content')]

            windows.append({
                'window_start': window_start,
                'window_end': window_end,
                'anchor_segments': anchor_segments,
                'anchor_text': anchor_text,
                'danmu_texts': danmu_texts,
                'danmu_count': len(danmu_texts),
            })

            current = window_end

        return windows

    def _time_in_range(self, seg_start, seg_end,
                        win_start, win_end) -> bool:
        """判断转写片段是否与窗口有交集"""
        if isinstance(seg_start, str):
            seg_start = datetime.strptime(seg_start, '%Y-%m-%d %H:%M:%S')
        if isinstance(seg_end, str):
            seg_end = datetime.strptime(seg_end, '%Y-%m-%d %H:%M:%S')
        return seg_start < win_end and seg_end > win_start

    def _ts_in_range(self, ts, win_start, win_end) -> bool:
        """判断弹幕时间戳是否在窗口内"""
        if ts is None:
            return False
        if isinstance(ts, str):
            try:
                ts = datetime.strptime(ts[:19], '%Y-%m-%d %H:%M:%S')
            except ValueError:
                return False
        return win_start <= ts < win_end

    def _extract_anchor_words(self, text: str) -> set:
        """提取主播话题词（使用额外停用词过滤）"""
        if not text:
            return set()
        result = self._anchor_analyzer.analyze_danmu([text], min_length=2)
        words = {item['word'] for item in result}
        words -= ANCHOR_STOPWORDS
        return words

    def _extract_danmu_words(self, texts: List[str]) -> set:
        """提取弹幕话题词"""
        if not texts:
            return set()
        result = self._danmu_analyzer.analyze_danmu(texts, min_length=2)
        return {item['word'] for item in result}

    def _analyze_sentiment(self, text: str) -> dict:
        """情感分析"""
        if not text:
            return {'label': 'neutral', 'score': 0.5}
        return self._sentiment.analyze(text)

    def align_by_window(self) -> List[dict]:
        """
        按时间窗口进行话题对齐分析。

        Returns:
            各窗口的对齐分析结果列表
        """
        windows = self._build_windows()
        results = []

        for w in windows:
            anchor_words = self._extract_anchor_words(w['anchor_text'])
            danmu_words = self._extract_danmu_words(w['danmu_texts'])

            overlap = anchor_words & danmu_words
            anchor_only = anchor_words - danmu_words
            danmu_only = danmu_words - anchor_words

            overlap_rate = len(overlap) / max(len(anchor_words), 1)
            spread_rate = len(danmu_only) / max(len(anchor_words), 1)
            absorption_rate = len(overlap) / max(len(danmu_words), 1)

            anchor_sentiment = self._analyze_sentiment(w['anchor_text'])

            danmu_sentiments = [self._analyze_sentiment(d) for d in w['danmu_texts']]
            danmu_avg_score = (
                sum(s['score'] for s in danmu_sentiments) / len(danmu_sentiments)
                if danmu_sentiments else 0.5
            )
            danmu_positive_pct = (
                sum(1 for s in danmu_sentiments if s['label'] == 'positive')
                / len(danmu_sentiments) * 100
                if danmu_sentiments else 0.0
            )

            sentiment_diff = abs(anchor_sentiment['score'] - danmu_avg_score)
            if anchor_sentiment['score'] > danmu_avg_score + 0.2:
                sentiment_correlation = '领先'
            elif danmu_avg_score > anchor_sentiment['score'] + 0.2:
                sentiment_correlation = '滞后'
            elif sentiment_diff < 0.1:
                sentiment_correlation = '一致'
            else:
                sentiment_correlation = '分化'

            results.append({
                'window_start': w['window_start'],
                'window_end': w['window_end'],
                'anchor_text': w['anchor_text'],
                'anchor_sentiment': anchor_sentiment,
                'danmu_count': w['danmu_count'],
                'danmu_sentiment': {
                    'avg_score': round(danmu_avg_score, 3),
                    'positive_pct': round(danmu_positive_pct, 1),
                },
                'anchor_words': list(anchor_words),
                'danmu_words': list(danmu_words),
                'overlap_keywords': list(overlap),
                'anchor_only_keywords': list(anchor_only),
                'danmu_only_keywords': list(danmu_only),
                'overlap_rate': round(overlap_rate, 3),
                'spread_rate': round(spread_rate, 3),
                'absorption_rate': round(absorption_rate, 3),
                'sentiment_consistency': round(sentiment_diff, 3),
                'sentiment_correlation': sentiment_correlation,
                'is_burst': False,
                'burst_score': 0.0,
            })

        return results

    def analyze_topic_bursts(self, window_results: List[dict]) -> List[dict]:
        """
        检测话题爆发点。

        爆发定义：弹幕词数 > 均值 * 1.5 且有主播-弹幕共同话题
        """
        danmu_word_counts = [len(r['danmu_words']) for r in window_results]
        if not danmu_word_counts:
            return []

        avg_danmu_words = sum(danmu_word_counts) / len(danmu_word_counts)
        threshold = avg_danmu_words * 1.5  # 弹幕量超过均值 1.5 倍视为爆发

        bursts = []
        for r in window_results:
            if len(r['danmu_words']) > threshold and len(r['overlap_keywords']) > 0:
                burst_score = round(
                    len(r['overlap_keywords']) * len(r['danmu_words']) / max(avg_danmu_words, 1),
                    2
                )
                r['is_burst'] = True
                r['burst_score'] = burst_score

                time_str = self._format_time(r['window_start'])

                bursts.append({
                    'timestamp': time_str,
                    'anchor_keywords': r['overlap_keywords'][:5],
                    'danmu_count': r['danmu_count'],
                    'spread_rate': r['spread_rate'],
                    'burst_score': burst_score,
                    'propagation_chain': self._build_chain(
                        r['overlap_keywords'], r['danmu_only_keywords']
                    ),
                })

        bursts.sort(key=lambda x: x['burst_score'], reverse=True)
        return bursts

    def _build_chain(self, overlap: List[str], danmu_only: List[str]) -> str:
        """构建话题传播链描述"""
        if not overlap and not danmu_only:
            return '无明确话题传播'
        parts = []
        if overlap:
            parts.append('主播话题：' + '、'.join(overlap[:3]))
        if danmu_only:
            parts.append('弹幕扩散：' + '、'.join(danmu_only[:3]))
        return ' → '.join(parts)

    def _format_time(self, dt) -> str:
        """格式化时间为 HH:MM"""
        if isinstance(dt, str):
            try:
                dt = datetime.strptime(dt[:19], '%Y-%m-%d %H:%M:%S')
            except ValueError:
                return str(dt)
        return dt.strftime('%H:%M')

    def get_alignment_report(self) -> dict:
        """
        生成完整的语音-弹幕话题对齐分析报告。
        """
        self.load_data()

        if not self._voice_transcripts:
            return {
                'summary': {
                    'total_windows': 0,
                    'windows_with_anchor': 0,
                    'windows_with_danmu': 0,
                    'avg_overlap_rate': 0,
                    'avg_spread_rate': 0,
                    'avg_absorption_rate': 0,
                    'topic_burst_count': 0,
                    'top_anchor_topics': [],
                    'top_danmu_topics': [],
                    'topic_overlap_keywords': [],
                    'topic_anchor_only_keywords': [],
                    'topic_danmu_only_keywords': [],
                    'sentiment_consistency_avg': 0,
                    'leading_count': 0,
                    'lagging_count': 0,
                    'consistent_count': 0,
                    'divided_count': 0,
                },
                'windows': [],
                'topic_bursts': [],
            }

        window_results = self.align_by_window()

        for r in window_results:
            start = r['window_start']
            end = r['window_end']
            if isinstance(start, datetime):
                start_str = start.strftime('%H:%M')
            else:
                start_str = str(start)
            if isinstance(end, datetime):
                end_str = end.strftime('%H:%M')
            else:
                end_str = str(end)
            r['time_range'] = f'{start_str}-{end_str}'

            r['anchor_text'] = r.get('anchor_text', '')[:200]

        bursts = self.analyze_topic_bursts(window_results)

        windows_with_anchor = sum(1 for r in window_results if r.get('anchor_text', '').strip())
        windows_with_danmu = sum(1 for r in window_results if r['danmu_count'] > 0)

        all_anchor_words: List[Tuple[str, int]] = []
        for r in window_results:
            for w in r.get('anchor_words', []):
                all_anchor_words.append(w)
        all_danmu_words: List[str] = []
        for r in window_results:
            all_danmu_words.extend(r.get('danmu_words', []))

        from collections import Counter
        anchor_counter = Counter(all_anchor_words)
        danmu_counter = Counter(all_danmu_words)

        top_anchor = anchor_counter.most_common(10)
        top_danmu = danmu_counter.most_common(10)

        overlap_global = set(anchor_counter.keys()) & set(danmu_counter.keys())
        anchor_only_global = set(anchor_counter.keys()) - overlap_global
        danmu_only_global = set(danmu_counter.keys()) - overlap_global

        all_overlap_rates = [r['overlap_rate'] for r in window_results if r['overlap_rate'] > 0]
        all_spread_rates = [r['spread_rate'] for r in window_results if r['spread_rate'] > 0]
        all_absorption_rates = [r['absorption_rate'] for r in window_results if r['absorption_rate'] > 0]
        all_sentiment_diffs = [r['sentiment_consistency'] for r in window_results]

        leading_count = sum(1 for r in window_results if r['sentiment_correlation'] == '领先')
        lagging_count = sum(1 for r in window_results if r['sentiment_correlation'] == '滞后')
        consistent_count = sum(1 for r in window_results if r['sentiment_correlation'] == '一致')
        divided_count = sum(1 for r in window_results if r['sentiment_correlation'] == '分化')

        summary = {
            'total_windows': len(window_results),
            'windows_with_anchor': windows_with_anchor,
            'windows_with_danmu': windows_with_danmu,
            'avg_overlap_rate': round(sum(all_overlap_rates) / len(all_overlap_rates), 3) if all_overlap_rates else 0,
            'avg_spread_rate': round(sum(all_spread_rates) / len(all_spread_rates), 3) if all_spread_rates else 0,
            'avg_absorption_rate': round(sum(all_absorption_rates) / len(all_absorption_rates), 3) if all_absorption_rates else 0,
            'topic_burst_count': len(bursts),
            'top_anchor_topics': [{'word': w, 'score': c} for w, c in top_anchor],
            'top_danmu_topics': [{'word': w, 'score': c} for w, c in top_danmu],
            'topic_overlap_keywords': list(overlap_global)[:20],
            'topic_anchor_only_keywords': list(anchor_only_global)[:20],
            'topic_danmu_only_keywords': list(danmu_only_global)[:20],
            'sentiment_consistency_avg': (
                round(sum(all_sentiment_diffs) / len(all_sentiment_diffs), 3)
                if all_sentiment_diffs else 0
            ),
            'leading_count': leading_count,
            'lagging_count': lagging_count,
            'consistent_count': consistent_count,
            'divided_count': divided_count,
        }

        for r in window_results:
            for key in ('anchor_segments', 'window_start', 'window_end',
                        'anchor_words', 'danmu_words', 'anchor_sentiment',
                        'danmu_sentiment', 'is_burst', 'burst_score'):
                r.pop(key, None)

        return {
            'summary': summary,
            'windows': window_results,
            'topic_bursts': bursts,
        }
