"""
批量补全 live_rooms 表中缺失的房间信息
通过 B站 API 获取每个房间的标题、主播名、分类等
"""
import asyncio
import aiohttp
import sys
sys.path.insert(0, '.')
from backend.models.live_room import LiveRoomModel

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
    'Referer': 'https://live.bilibili.com/',
    'Origin': 'https://live.bilibili.com'
}

BATCH_SIZE = 10


async def fetch_room_info(session, room_id):
    """获取单个房间信息（room_info + card）"""
    try:
        # 获取房间基础信息（标题、分类、uid）
        async with session.get(
            f'https://api.live.bilibili.com/room/v1/Room/get_info?room_id={room_id}',
            headers=HEADERS, timeout=aiohttp.ClientTimeout(total=10)
        ) as resp:
            data = await resp.json()
            if data.get('code') != 0:
                return None
            room_data = data['data']

        uid = room_data.get('uid', 0)
        anchor_name = ''
        if uid:
            # 通过 card 接口获取主播名
            try:
                async with session.get(
                    f'https://api.bilibili.com/x/web-interface/card?mid={uid}',
                    headers=HEADERS, timeout=aiohttp.ClientTimeout(total=10)
                ) as resp2:
                    card_data = await resp2.json()
                    if card_data.get('code') == 0:
                        anchor_name = card_data['data'].get('card', {}).get('name', '') or ''
            except Exception:
                pass

        return {
            'room_id': room_id,
            'title': room_data.get('title', ''),
            'anchor_name': anchor_name,
            'anchor_uid': uid,
            'category': room_data.get('area_name', ''),
            'live_status': room_data.get('live_status', 0),
            'online_count': room_data.get('online', 0),
        }
    except Exception:
        return None


async def batch_update(room_ids, session, room_model):
    """并发获取一批房间信息并写入数据库"""
    tasks = [fetch_room_info(session, rid) for rid in room_ids]
    results = await asyncio.gather(*tasks)

    to_update = []
    for info in results:
        if info:
            to_update.append(info)

    if to_update:
        room_model.batch_insert_or_update(to_update)
        for r in to_update:
            print(f"  写入: {r['room_id']} | {r['title'][:20]!r} | {r['anchor_name']!r}")

    return len(to_update)


async def main():
    room_model = LiveRoomModel()

    conn = room_model.get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT room_id FROM live_rooms WHERE title = '' OR anchor_name = '' LIMIT 500")
    rows = cursor.fetchall()
    cursor.close()
    conn.close()

    room_ids = [r['room_id'] for r in rows]
    total = len(room_ids)

    if total == 0:
        print('所有房间信息都已完整，无需补全')
        return

    print(f'需要补全的房间数: {total}')

    connector = aiohttp.TCPConnector(limit=20)
    async with aiohttp.ClientSession(connector=connector) as session:
        updated = 0
        for i in range(0, total, BATCH_SIZE):
            batch = room_ids[i:i + BATCH_SIZE]
            n = await batch_update(batch, session, room_model)
            updated += n
            print(f'进度: {min(i + BATCH_SIZE, total)}/{total}')

    print(f'\n完成！共补全 {updated} 个房间的信息')


if __name__ == '__main__':
    asyncio.run(main())
