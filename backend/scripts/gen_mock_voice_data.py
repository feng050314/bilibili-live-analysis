"""
模拟语音转写数据生成脚本

为指定 session_id 生成模拟转写数据，用于开发和测试话题对齐分析功能。

运行方式：
    python -m backend.scripts.gen_mock_voice_data <session_id>

示例：
    python -m backend.scripts.gen_mock_voice_data 1
"""
import sys
import random
from datetime import datetime, timedelta

sys.path.insert(0, '')

from backend.models.voice_transcript import VoiceTranscriptModel
from backend.models.interaction import InteractionModel
from backend.models.crawl_session import CrawlSessionModel


# 游戏直播场景的模拟主播话语库
ANCHOR_PHRASES = [
    '欢迎大家来到我的直播间，今天我们来聊一聊最近的游戏更新',
    '这个版本改动挺大的，削弱了几个热门英雄',
    '大家觉得这个赛季排位上分难不难',
    '感谢老板送的礼物，非常感谢',
    '这波操作可以啊，没想到能打得这么好',
    '今天的直播就到这里了，大家拜拜',
    '来我们看看这把能不能赢，对面阵容有点克制我们',
    '注意走位啊，不要被gank了',
    '大家有什么想看的英雄可以打在弹幕里',
    '这波团战打得漂亮，配合很到位',
    '稳住别浪，我们优势很大',
    '主播今天状态不错，连赢了好几把',
    '来聊一聊大家最近在玩什么游戏',
    '这个皮肤的特效还是很不错的',
    '感谢大家的陪伴，有你们真好',
    '这把翻盘了，太刺激了',
    '对面主播好像有点紧张啊',
    '我们发育一下，等会打团',
    '大家多刷点弹幕，让我也看到你们',
    '今天准备抽个奖，抽个游戏皮肤送给大家',
    '这个装备的性价比很高，推荐大家试试',
    '新版本地图改动挺多的，大家熟悉一下',
    '感觉这个赛季整体水平提高了',
    '别急别急，我们慢慢打',
    '感谢某位老板的大航海，非常支持',
    '大家有没有发现最近外挂好像少了',
    '这波龙团很重要，一定要拿下',
    '主播要去吃饭了，大家稍等一下',
    '今天直播时长可能会长一点，多陪陪大家',
    '来我们看看下一场对手是谁',
    '大家点点关注，每天直播都有惊喜',
    '这个连招技巧你们学会了吗',
    '感觉今天运气不错，连出金装',
    '大家有什么问题可以在弹幕问我',
    '马上就要打boss了，大家准备好',
    '这个boss血量不多了，加油打',
    '感谢某位小哥哥送的礼物，主播很开心',
    '今天的内容就到这里了，记得一键三连',
    '下一期我们试试新套路，保证精彩',
    '大家记得每天来直播间，主播天天都在',
]

# 模拟弹幕场景库
DANMU_BURST_SCENARIOS = [
    {
        'trigger': '主播说了英雄名字',
        'danmu': ['芜湖', '起飞', '太强了', '666', '这波可以'],
        'anchor': ['版本削弱', '热门英雄'],
    },
    {
        'trigger': '打团赢了',
        'danmu': ['赢了赢了', '太秀了', '这配合', '爱了爱了', '冲冲冲'],
        'anchor': ['团战', '配合'],
    },
    {
        'trigger': '感谢礼物',
        'danmu': ['老板大气', '我也想刷', '属实豪', '支持主播'],
        'anchor': ['感谢', '礼物'],
    },
    {
        'trigger': '话题分化',
        'anchor_only': ['版本', '改动'],
        'danmu_only': ['主播皮肤', '抽奖', '什么时候抽奖'],
    },
    {
        'trigger': '话题爆发',
        'danmu': ['抽奖抽奖', '我要中奖', '欧皇附体', '来了来了'],
        'anchor': ['抽奖', '游戏皮肤'],
    },
]


def generate_mock_data(session_id: int):
    """为指定 session_id 生成模拟转写数据"""
    session = CrawlSessionModel().get_by_id(session_id)
    if not session:
        print(f'错误：未找到 session_id={session_id} 的会话')
        return

    started_at = session.get('started_at')
    ended_at = session.get('ended_at')

    if isinstance(started_at, str):
        started_at = datetime.strptime(started_at[:19], '%Y-%m-%d %H:%M:%S')
    if isinstance(ended_at, str) and ended_at:
        ended_at = datetime.strptime(ended_at[:19], '%Y-%m-%d %H:%M:%S')
    elif ended_at is None:
        ended_at = started_at + timedelta(minutes=30)

    danmu_timestamps = []
    try:
        danmu_rows = InteractionModel().get_danmu_with_time(session_id)
        danmu_timestamps = [d['timestamp'] for d in danmu_rows if d.get('timestamp')]
    except Exception:
        pass

    if not danmu_timestamps:
        danmu_timestamps = []
        current = started_at
        while current <= ended_at:
            if random.random() < 0.4:
                danmu_timestamps.append(current)
            current += timedelta(seconds=5)

    if not danmu_timestamps:
        duration = (ended_at - started_at).total_seconds()
        num_samples = max(1, int(duration / 30))
        for i in range(num_samples):
            offset = random.uniform(0, duration)
            danmu_timestamps.append(started_at + timedelta(seconds=offset))
        danmu_timestamps.sort()

    voice_records = []
    num_segments = random.randint(20, 30)

    if danmu_timestamps:
        session_duration = (ended_at - started_at).total_seconds()
        segment_times = sorted([
            started_at + timedelta(seconds=random.uniform(0, session_duration))
            for _ in range(num_segments)
        ])
    else:
        segment_times = [
            started_at + timedelta(seconds=i * 30)
            for i in range(num_segments)
        ]

    burst_indices = random.sample(range(len(segment_times)),
                                  k=max(1, len(segment_times) // 5))

    for i, seg_start in enumerate(segment_times):
        seg_end = seg_start + timedelta(seconds=30)
        duration_ms = 30000

        if i in burst_indices and random.random() < 0.7:
            phrases = random.sample(ANCHOR_PHRASES, k=random.randint(2, 3))
        else:
            num_phrases = random.randint(1, 2)
            phrases = random.sample(ANCHOR_PHRASES, k=num_phrases)

        transcript = ' '.join(phrases)
        word_count = len(transcript.replace(' ', ''))
        wpm = (word_count / 0.5) + random.uniform(-20, 20)

        record = {
            'session_id': session_id,
            'room_id': session.get('room_ids', [0])[0]
                        if isinstance(session.get('room_ids'), list)
                        else 0,
            'start_time': seg_start,
            'end_time': seg_end,
            'duration_ms': duration_ms,
            'transcript_text': transcript,
            'language': 'zh',
            'confidence': round(random.uniform(0.75, 0.99), 3),
            'word_count': word_count,
            'wpm': max(60, round(wpm, 1)),
        }
        voice_records.append(record)

    model = VoiceTranscriptModel()
    model.init_table()

    inserted = 0
    for record in voice_records:
        try:
            model.insert(record)
            inserted += 1
        except Exception as e:
            print(f'插入失败: {e}')

    print(f'成功生成 {inserted}/{len(voice_records)} 条模拟转写记录')
    print(f'会话时间范围: {started_at} ~ {ended_at}')

    from backend.services.voice_danmu_alignment import VoiceDanmuAlignment
    aligner = VoiceDanmuAlignment(session_id)
    report = aligner.get_alignment_report()

    print(f'\n对齐分析验证:')
    s = report['summary']
    print(f'  总窗口数: {s["total_windows"]}')
    print(f'  有主播话语的窗口: {s["windows_with_anchor"]}')
    print(f'  有弹幕的窗口: {s["windows_with_danmu"]}')
    print(f'  平均重叠率: {s["avg_overlap_rate"]:.3f}')
    print(f'  平均扩散率: {s["avg_spread_rate"]:.3f}')
    print(f'  话题爆发次数: {s["topic_burst_count"]}')
    print(f'  窗口列表 (前5个):')
    for w in report['windows'][:5]:
        print(f'    {w["time_range"]} | 重叠率={w["overlap_rate"]:.3f} | 扩散率={w["spread_rate"]:.3f} | {w["sentiment_correlation"]}')

    if report['topic_bursts']:
        print(f'  话题爆发点 (前3个):')
        for b in report['topic_bursts'][:3]:
            print(f'    {b["timestamp"]} | 爆发分数={b["burst_score"]} | {b["propagation_chain"][:50]}')
    else:
        print(f'  话题爆发点: 无')

    print('\n验证完成！')


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print('用法: python -m backend.scripts.gen_mock_voice_data <session_id>')
        print('示例: python -m backend.scripts.gen_mock_voice_data 1')
        sys.exit(1)

    try:
        session_id = int(sys.argv[1])
    except ValueError:
        print(f'错误：session_id 必须为整数，当前值: {sys.argv[1]}')
        sys.exit(1)

    generate_mock_data(session_id)
