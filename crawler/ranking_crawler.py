"""
B站全站排行榜爬虫
从 B站官方 API 获取全站热门直播房间

策略（多源聚合）：
1. 推荐列表 API（主要）：多 offset 并发请求（固定12个/次，取少量offset保证速度）
2. 搜索 API（补充）：多关键词并发获取在线人数排序的房间
"""
import logging
import time
import requests
import concurrent.futures
from typing import List, Dict, Optional

logger = logging.getLogger(__name__)

# HTTP 请求头（搜索 API 必须带 Referer）
SEARCH_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Referer': 'https://search.bilibili.com/',
    'Origin': 'https://search.bilibili.com'
}

LIVE_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
    'Referer': 'https://live.bilibili.com/',
    'Origin': 'https://live.bilibili.com'
}

# 多关键词搜索（覆盖各分区热门主播）
SEARCH_KEYWORDS = [
    # 游戏类
    '英雄联盟', '王者荣耀', '原神', 'DOTA2', 'CS2', '和平精英',
    '我的世界', '永劫无间', '无畏契约', '崩坏星穹铁道', '绝区零',
    # 其他热门
    '娱乐', '户外', '美食', '音乐', '虚拟主播', '绘画', '唱见',
    '舞蹈', '单机游戏', '手游', '网游', '科技', '数码',
]

CATEGORIES = {
    'all': '全站',
    '1': '网游',
    '2': '单机',
    '3': '手游',
    '4': '娱乐',
    '5': '电台',
    '6': '虚拟直播',
    '36': '美食',
    '11': '放映厅',
    '13': '校园',
    '14': '生活',
}


class RankingCrawler:
    """
    B站全站排行榜爬虫

    主策略：多关键词搜索 API（Referer: search.bilibili.com）
    备用策略：getMoreRecList 推荐列表 API
    """

    SEARCH_API = 'https://api.bilibili.com/x/web-interface/search/type'
    RECOMMEND_URL = 'https://api.live.bilibili.com/xlive/web-interface/v1/webMain/getMoreRecList'
    AREA_LIST_URL = 'https://api.live.bilibili.com/room/v1/Area/getList'

    def __init__(self, timeout=15):
        self.timeout = timeout

    def get_ranking(self, rank_type='all', page=1, page_size=50) -> List[Dict]:
        """获取排行榜房间列表（按 rank_type 分类）"""
        params = {
            'platform': 'pc',
            'type': rank_type,
            'page': page,
            'pageSize': min(page_size, 50)
        }

        try:
            resp = requests.get(
                self.SEARCH_API,
                params=params,
                headers=SEARCH_HEADERS,
                timeout=self.timeout
            )
            data = resp.json()
            if data.get('code') == 0:
                rooms = data.get('data', {}).get('list', [])
                return [self._normalize_search(r) for r in rooms]
            else:
                logger.warning(f'排行榜 API 异常: {data.get("message", "")}')
                return []
        except Exception as e:
            logger.error(f'拉取排行榜失败: {e}')
            return []

    def _get_search_rooms(self, keyword: str, page: int = 1, page_size: int = 20) -> List[Dict]:
        """搜索 API 获取直播间列表"""
        params = {
            'search_type': 'live_room',
            'keyword': keyword,
            'page': page,
            'page_size': page_size,
            'order': 'online',
        }
        try:
            resp = requests.get(
                self.SEARCH_API,
                params=params,
                headers=SEARCH_HEADERS,
                timeout=5  # 搜索 API 响应快，超时设短一些
            )
            if resp.status_code != 200 or not resp.text.strip().startswith('{'):
                return []
            data = resp.json()
            if data.get('code') == 0:
                rooms = data.get('data', {}).get('result', [])
                return [self._normalize_search(r) for r in rooms if isinstance(r, dict) and r.get('roomid')]
            else:
                return []
        except Exception as e:
            logger.warning(f'搜索 [{keyword}] 失败: {e}')
            return []

    def _get_recommend_rooms(self, page_size=50, offset=0) -> List[Dict]:
        """Fallback: 获取直播推荐列表"""
        params = {
            'platform': 'web',
            'page': 1,
            'page_size': page_size,
            'offset': str(offset),
        }
        try:
            resp = requests.get(
                self.RECOMMEND_URL,
                params=params,
                headers=LIVE_HEADERS,
                timeout=self.timeout
            )
            data = resp.json()
            if data.get('code') == 0:
                rooms = data.get('data', {}).get('recommend_room_list', [])
                return [self._normalize_recommend(r, idx + offset + 1)
                        for idx, r in enumerate(rooms)]
            else:
                logger.warning(f'推荐 API 异常: {data.get("message", "")}')
                return []
        except Exception as e:
            logger.error(f'拉取推荐列表失败: {e}')
            return []

    def get_top_rooms(self, top_n=50) -> List[Dict]:
        """
        获取全站热门前 N 名房间（并发优化版，< 2 秒完成）
        """
        seen = {}
        results = []

        # 策略1：并发多 offset 获取推荐列表（每个 offset 固定返回 ~12 个房间）
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
            # 每个 offset 获取一批，并发发出请求
            offset_futures = {}
            for offset in range(0, top_n * 2, 12):
                f = executor.submit(self._get_recommend_rooms, 12, offset)
                offset_futures[f] = offset

            for f in concurrent.futures.as_completed(offset_futures):
                if len(results) >= top_n:
                    break
                try:
                    rooms = f.result()
                except Exception:
                    continue
                if not rooms:
                    continue
                for room in rooms:
                    rid = room.get('room_id')
                    if rid and rid not in seen:
                        seen[rid] = True
                        room['rank'] = len(results) + 1
                        results.append(room)

        logger.info(f'推荐列表策略获取 {len(results)} 个房间')

        # 策略2：多关键词搜索补充（限次，防止长时间阻塞）
        if len(results) < top_n:
            logger.info(f'补充搜索策略...')
            searched = 0
            for keyword in SEARCH_KEYWORDS:
                if len(results) >= top_n or searched >= 8:
                    break
                rooms = self._get_search_rooms(keyword, page=1, page_size=20)
                searched += 1
                if not rooms:
                    continue
                for room in rooms:
                    rid = room.get('room_id')
                    if rid and rid not in seen:
                        seen[rid] = True
                        room['rank'] = len(results) + 1
                        results.append(room)
                time.sleep(0.2)

        logger.info(f'排行榜共获取 {len(results)} 个房间')
        return results[:top_n]

    def get_category_rooms(self, category: str, top_n=20) -> List[Dict]:
        """获取指定分类的房间（使用搜索 API）"""
        keyword = CATEGORIES.get(category, category)
        rooms = self._get_search_rooms(keyword, page=1, page_size=min(top_n, 20))
        return rooms[:top_n]

    def get_full_platform_rooms(self, top_n=100) -> Dict:
        """获取全平台热门 + 各分类热门"""
        result = {}
        result['all'] = {
            'name': '全站热门',
            'rooms': self.get_top_rooms(top_n)
        }

        for cat_id, cat_name in CATEGORIES.items():
            if cat_id == 'all':
                continue
            result[cat_id] = {
                'name': cat_name,
                'rooms': self.get_category_rooms(cat_id, 20)
            }
            time.sleep(0.2)

        return result

    @staticmethod
    def _strip_html(text: str) -> str:
        """去除 B 站返回的 HTML 高亮标签（如 <em class="keyword">英雄联盟</em>）"""
        import re
        if not text:
            return ''
        text = re.sub(r'<em class="keyword">([^<]*)</em>', r'\1', text)
        return text.strip()

    @staticmethod
    def _normalize_search(room: Dict) -> Dict:
        """规范化搜索 API 返回的房间数据结构"""
        live_status = room.get('live_status', 0)
        online = room.get('online', 0) or 0
        return {
            'room_id': room.get('roomid') or room.get('short_id') or 0,
            'short_id': room.get('short_id', 0),
            'title': RankingCrawler._strip_html(room.get('title', '') or ''),
            'anchor_name': RankingCrawler._strip_html(room.get('uname', '') or ''),
            'anchor_uid': room.get('uid', 0) or 0,
            'category': RankingCrawler._strip_html(room.get('cate_name', '') or room.get('area', '') or ''),
            'online': int(online),
            'cover_url': room.get('pic', '') or room.get('user_cover', '') or '',
            'live_status': 1 if live_status == 1 else 0,
            'rank': room.get('rank', 0),
            'score': 0,
        }

    @staticmethod
    def _normalize_recommend(room: Dict, rank: int = 0) -> Dict:
        """规范化推荐 API 返回的房间数据结构"""
        return {
            'room_id': room.get('roomid', 0),
            'short_id': 0,
            'title': room.get('title', ''),
            'anchor_name': room.get('uname', ''),
            'anchor_uid': room.get('uid', 0),
            'category': room.get('area_v2_name', '') or room.get('area_v2_parent_name', ''),
            'online': room.get('online', 0),
            'cover_url': room.get('cover', ''),
            'live_status': 1,
            'rank': rank,
            'score': 0,
        }

    @staticmethod
    def _normalize_area(room: Dict) -> Dict:
        """规范化分区热门 API 返回的房间数据结构"""
        return {
            'room_id': room.get('room_id', 0),
            'short_id': room.get('short_id', 0),
            'title': room.get('title', ''),
            'anchor_name': room.get('uname', ''),
            'anchor_uid': room.get('uid', 0),
            'category': room.get('area_name', ''),
            'online': room.get('online', 0),
            'cover_url': room.get('cover', ''),
            'live_status': 1,
            'rank': 0,
            'score': 0,
        }
