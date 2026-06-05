"""
修复历史会话的统计字段
将 crawl_sessions 表中的 total_danmu/total_gifts/peak_online 等字段
根据 live_interactions 和 live_stats_history 表的数据回填
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.models.crawl_session import CrawlSessionModel
from backend.models.interaction import InteractionModel
from backend.models.live_stats import LiveStatsModel


def backfill_session_stats(session_id):
    """根据数据库中已有的明细数据回填会话统计"""
    int_model = InteractionModel()
    stats_model = LiveStatsModel()
    session_model = CrawlSessionModel()

    conn_i = int_model.get_connection()
    cur_i = conn_i.cursor(dictionary=True)

    # 统计各类型互动数量
    cur_i.execute('''
        SELECT interaction_type,
               COUNT(*) as count,
               COALESCE(SUM(value), 0) as total_value
        FROM live_interactions
        WHERE session_id = %s
        GROUP BY interaction_type
    ''', (session_id,))
    counts = {row['interaction_type']: row for row in cur_i.fetchall()}
    cur_i.close()
    conn_i.close()

    total_danmu = counts.get('danmu', {}).get('count', 0) or 0
    total_gifts = counts.get('gift', {}).get('count', 0) or 0
    total_guard = counts.get('guard', {}).get('count', 0) or 0
    total_superchat = counts.get('superchat', {}).get('count', 0) or 0

    # 统计峰值在线
    conn_s = stats_model.get_connection()
    cur_s = conn_s.cursor(dictionary=True)
    cur_s.execute('''
        SELECT COALESCE(MAX(online_count), 0) as peak_online,
               COALESCE(AVG(online_count), 0) as avg_online
        FROM live_stats_history
        WHERE session_id = %s
    ''', (session_id,))
    row = cur_s.fetchone()
    cur_s.close()
    conn_s.close()

    peak_online = row['peak_online'] or 0
    avg_online = int(row['avg_online'] or 0)

    # 更新会话表
    session_model.update_stats(session_id, {
        'total_danmu': total_danmu,
        'total_gifts': total_gifts,
        'total_guard': total_guard,
        'total_superchat': total_superchat,
        'peak_online': peak_online,
        'avg_online': avg_online,
    })
    print(f'会话 {session_id}: danmu={total_danmu}, gifts={total_gifts}, peak={peak_online}')


def main():
    session_model = CrawlSessionModel()
    sessions = session_model.get_all(limit=200)
    print(f'共 {len(sessions)} 个会话，开始回填...')
    for s in sessions:
        sid = s['id']
        # 只修复那些统计为0但明细表有数据的会话
        if s.get('total_danmu', 0) == 0 and s.get('total_gifts', 0) == 0 and s.get('peak_online', 0) == 0:
            # 简单检查：直接尝试回填所有会话
            backfill_session_stats(sid)
        else:
            print(f'会话 {sid}: 已有数据 danmu={s.get("total_danmu")}, gifts={s.get("total_gifts")}, peak={s.get("peak_online")}，跳过')


if __name__ == '__main__':
    main()
