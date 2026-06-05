"""
B站 WebSocket 弹幕客户端（异步版）
基于 B站弹幕协议实现，支持断线重连和心跳机制
使用 asyncio 异步并发，可在单线程内同时管理大量连接
"""
import asyncio
import json
import struct
import zlib
import logging
import random
import aiohttp
import brotli

logger = logging.getLogger(__name__)

BILI_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Referer': 'https://live.bilibili.com/',
    'Origin': 'https://live.bilibili.com'
}

UA_LIST = [
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0',
]


class BilibiliProtocol:
    """B站弹幕协议解析（与 sync 版保持一致）"""

    class OpCode:
        HEARTBEAT_REPLY = 2
        HEARTBEAT = 3
        NOTIFY = 5
        JOIN_ROOM_REQUEST = 7
        JOIN_ROOM_RESPONSE = 8

    @staticmethod
    def pack_heartbeat():
        header = struct.pack('>IHHII', 16, 16, 1, 3, 1)
        return header

    @staticmethod
    def pack_join_room_body(room_id, token=''):
        body = json.dumps({
            'roomid': int(room_id),
            'uid': 0,
            'protover': 2,
            'platform': 'web',
            'clientver': '2.6.33',
            'type': 2,
            **({'key': token} if token else {})
        }, separators=(',', ':')).encode('utf-8')
        header = struct.pack('>IHHII', 16 + len(body), 16, 1, 7, 1)
        return header + body


class BilibiliAsyncClient:
    """
    B站直播弹幕异步 WebSocket 客户端
    可以在单线程事件循环中同时管理大量连接
    """

    def __init__(self, room_id, callbacks=None, debug=False):
        self.room_id = int(room_id)
        self.debug = debug
        self._real_room_id = None
        self._running = False
        self._ws = None
        self._heartbeat_task = None

        self._callbacks = callbacks or {}

    def set_callback(self, event, handler):
        self._callbacks[event] = handler

    def _emit(self, event, *args, **kwargs):
        handler = self._callbacks.get(event)
        if handler:
            try:
                handler(*args, **kwargs)
            except Exception as e:
                logger.error(f'回调 [{event}] 执行出错: {e}')

    async def _fetch_ws_config(self):
        """获取 WebSocket 连接配置"""
        url = f'https://api.live.bilibili.com/room/v1/Danmu/getConf?room_id={self.room_id}&platform=pc&player=web'
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, headers=BILI_HEADERS, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                    data = await resp.json()
                    if data.get('code') == 0:
                        conf = data['data']
                        hsl = conf.get('host_server_list', [])
                        if hsl:
                            srv = hsl[0]
                            host = srv.get('host', 'zj-cn-live-comet.chat.bilibili.com')
                            wss_port = srv.get('wss_port') or 443
                        else:
                            host = conf.get('host', 'zj-cn-live-comet.chat.bilibili.com')
                            wss_port = conf.get('wss_port') or 443
                        return host, wss_port, conf.get('token', '')
        except Exception as e:
            logger.error(f'获取WS配置失败: {e}')
        return 'zj-cn-live-comet.chat.bilibili.com', 443, ''

    async def _fetch_real_room_id(self):
        """获取真实房间ID和当前在线人数"""
        url = f'https://api.live.bilibili.com/room/v1/Room/room_init?id={self.room_id}'
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, headers=BILI_HEADERS, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                    data = await resp.json()
                    if data.get('code') == 0:
                        rid = data['data'].get('room_id')
                        logger.info(f'房间 {self.room_id} -> 真实ID: {rid}')
                        return rid
        except Exception as e:
            logger.error(f'获取真实房间ID失败: {e}')
        return self.room_id

    async def _fetch_room_info(self):
        """获取房间实时信息（在线人数、标题、主播名、分类）"""
        url = f'https://api.live.bilibili.com/room/v1/Room/get_info?room_id={self.room_id}'
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, headers=BILI_HEADERS, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                    data = await resp.json()
                    if data.get('code') != 0:
                        return 0
                    room_data = data['data']
                    online = room_data.get('online', 0)
                    uid = room_data.get('uid', 0)

                    if online > 0:
                        self._emit('stats', {
                            'type': 'init',
                            'popularity': online,
                            'room_id': self._real_room_id
                        })
                        logger.debug(f'房间 {self._real_room_id} 初始热度: {online}')

                    # 获取主播名（需要额外调用 card 接口）
                    anchor_name = ''
                    if uid:
                        try:
                            card_url = f'https://api.bilibili.com/x/web-interface/card?mid={uid}'
                            async with session.get(card_url, headers=BILI_HEADERS,
                                                   timeout=aiohttp.ClientTimeout(total=10)) as resp2:
                                card_data = await resp2.json()
                                if card_data.get('code') == 0:
                                    anchor_name = card_data['data'].get('card', {}).get('name', '') or ''
                        except Exception:
                            pass

                    self._emit('room_info', {
                        'room_id': self._real_room_id,
                        'title': room_data.get('title', ''),
                        'anchor_name': anchor_name,
                        'category': room_data.get('area_name', ''),
                        'live_status': room_data.get('live_status', 0),
                        'online_count': online,
                    })
                    return online
        except Exception as e:
            logger.debug(f'获取房间信息失败: {e}')
        return 0

    async def _heartbeat_loop(self):
        """异步心跳循环"""
        while self._running and self._ws and not self._ws.closed:
            await asyncio.sleep(25)
            if not self._running or self._ws.closed:
                break
            try:
                body = BilibiliProtocol.pack_heartbeat()
                await self._ws.send_bytes(body)
                if self.debug:
                    logger.debug(f'房间 {self._real_room_id} 发送心跳包')
            except Exception:
                break

    async def _handle_message(self, raw_data):
        """处理收到的消息"""
        if len(raw_data) < 16:
            return
        op = int.from_bytes(raw_data[8:12], 'big')
        hlen = int.from_bytes(raw_data[4:6], 'big')
        body = raw_data[hlen:]

        if op == BilibiliProtocol.OpCode.JOIN_ROOM_RESPONSE:
            try:
                data = json.loads(body)
                code = data.get('code', -1)
                if code == 0:
                    logger.info(f'房间 {self._real_room_id} 进入成功!')
                else:
                    logger.warning(f'房间 {self._real_room_id} 进入失败: code={code}')
            except Exception:
                pass

        elif op == BilibiliProtocol.OpCode.HEARTBEAT_REPLY:
            if len(body) >= 4:
                popularity = int.from_bytes(body[:4], 'big')
                self._emit('stats', {
                    'type': 'heartbeat',
                    'popularity': popularity,
                    'room_id': self._real_room_id
                })

        elif op == BilibiliProtocol.OpCode.NOTIFY:
            self._handle_notify(body)

    def _handle_notify(self, body):
        """解压并处理通知消息"""
        raw = None
        if len(body) > 2 and body[:2] in (b'\x78\x9c', b'\x78\x01', b'\x78\xda'):
            try:
                raw = zlib.decompress(body)
            except Exception:
                try:
                    raw = zlib.decompressobj().decompress(body)
                except Exception:
                    raw = None
        elif len(body) > 2:
            try:
                raw = brotli.decompress(body)
            except Exception:
                raw = None
        else:
            raw = body

        if not raw:
            return
        self._parse_stream(raw)

    def _parse_stream(self, raw):
        """解析二进制数据流"""
        offset = 0
        while offset + 16 <= len(raw):
            plen = int.from_bytes(raw[offset:offset + 4], 'big')
            hlen = int.from_bytes(raw[offset + 4:offset + 6], 'big')
            bstart = offset + hlen
            bend = offset + plen
            if plen <= 0 or bend > len(raw):
                break
            sub_body = raw[bstart:bend]
            if len(sub_body) >= 16:
                sub_plen = int.from_bytes(sub_body[0:4], 'big')
                sub_hlen = int.from_bytes(sub_body[4:6], 'big')
                if 0 < sub_plen <= len(sub_body) and sub_hlen >= 16:
                    sub_body = sub_body[sub_hlen:sub_plen]
            self._dispatch_single_msg(sub_body)
            offset += plen

    def _dispatch_single_msg(self, msg_body):
        """分发单条消息"""
        if not msg_body:
            return
        try:
            item = json.loads(msg_body)
        except (json.JSONDecodeError, TypeError):
            return

        if isinstance(item, list) and len(item) >= 2:
            cmd = str(item[0])
            info = item[1] if isinstance(item[1], list) else []
            self._handle_danmu(cmd, info)
            return

        if not isinstance(item, dict):
            return

        cmd = item.get('cmd', '')
        info = item.get('info', [])
        data = item.get('data', {})

        self._handle_danmu(cmd, info)

        if 'SEND_GIFT' in cmd and isinstance(data, dict):
            self._emit('gift', {
                'type': 'gift',
                'user_id': data.get('uid', 0),
                'user_name': data.get('uname', ''),
                'gift_name': data.get('giftName', ''),
                'gift_count': data.get('num', 1),
                'value': data.get('price', 0) * data.get('num', 1),
                'room_id': self._real_room_id
            })

        if 'POPULARITY_CHANGE' in cmd and isinstance(data, dict):
            pop = data.get('popularity', 0)
            if pop:
                self._emit('stats', {
                    'type': 'heartbeat',
                    'popularity': pop,
                    'room_id': self._real_room_id
                })

        if 'GUARD_BUY' in cmd and isinstance(data, dict):
            self._emit('guard', {
                'type': 'guard',
                'user_id': data.get('uid', 0),
                'user_name': data.get('username', ''),
                'content': f"开通 {data.get('guard_type', 0)} 舰长",
                'value': data.get('price', 0),
                'room_id': self._real_room_id
            })

        if 'SUPER_CHAT_MESSAGE' in cmd and isinstance(data, dict):
            msg_data = data.get('message', {}) if isinstance(data.get('message'), dict) else data
            self._emit('superchat', {
                'type': 'superchat',
                'user_id': msg_data.get('uid', 0),
                'user_name': msg_data.get('uname', ''),
                'content': msg_data.get('message', ''),
                'value': data.get('price', 0),
                'room_id': self._real_room_id
            })

        if 'INTERACT_WORD' in cmd and isinstance(data, dict):
            self._emit('interact', {
                'type': 'enter',
                'user_id': data.get('uid', 0),
                'user_name': data.get('uname', ''),
                'content': '进入直播间',
                'value': 0,
                'room_id': self._real_room_id
            })

        # 房间实时信息（含在线人数）
        if 'ROOM_REAL_TIME_INFO_UPDATE' in cmd and isinstance(data, dict):
            online = data.get('online', 0) or 0
            if online > 0:
                self._emit('stats', {
                    'type': 'heartbeat',
                    'popularity': online,
                    'room_id': self._real_room_id
                })

    def _handle_danmu(self, cmd, info):
        """提取弹幕消息"""
        if 'DANMU_MSG' not in cmd:
            return
        if not isinstance(info, list) or len(info) < 3:
            return
        user_info = info[2] if len(info) > 2 else []
        if isinstance(user_info, list) and len(user_info) >= 2:
            uname = str(user_info[1]) if user_info[1] else ''
            uid = user_info[2] if len(user_info) > 2 else 0
        elif isinstance(user_info, dict):
            uname = str(user_info.get('1', '') or user_info.get('nickname', ''))
            uid = user_info.get('2', 0)
        else:
            uname = ''
            uid = 0
        content = str(info[1]) if info[1] else ''
        if not content:
            return
        self._emit('danmu', {
            'type': 'danmu',
            'user_id': uid,
            'user_name': uname,
            'content': content,
            'room_id': self._real_room_id
        })

    async def connect(self):
        """建立连接（在 asyncio 事件循环中运行）"""
        if self._running:
            return
        self._running = True

        retry_count = 0
        max_delay = 60

        while self._running:
            try:
                host, wss_port, token = await self._fetch_ws_config()
                self._real_room_id = await self._fetch_real_room_id()
                ws_url = f'wss://{host}:{wss_port}/sub'

                if retry_count > 3:
                    wait = min(10 * (retry_count - 3), max_delay)
                    logger.warning(f'房间 {self._real_room_id} 重连频繁，等待 {wait}s...')
                    await asyncio.sleep(wait)

                headers = {
                    'User-Agent': random.choice(UA_LIST),
                    'Referer': 'https://live.bilibili.com/',
                    'Origin': 'https://live.bilibili.com',
                }

                session = aiohttp.ClientSession()
                try:
                    self._ws = await session.ws_connect(
                        ws_url,
                        headers=headers,
                        autoping=False,
                    )

                    join_body = BilibiliProtocol.pack_join_room_body(self._real_room_id, token)
                    await self._ws.send_bytes(join_body)
                    logger.info(f'房间 {self._real_room_id} 已发送进入房间请求')

                    # 立即获取房间实时信息（在线人数），不等待心跳
                    # 这样第一个 flush 时缓冲区已经有热度数据
                    await self._fetch_room_info()

                    retry_count = 0

                    self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())

                    async for msg in self._ws:
                        if not self._running:
                            break
                        if msg.type == aiohttp.WSMsgType.BINARY:
                            await self._handle_message(msg.data)
                        elif msg.type in (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.ERROR):
                            logger.warning(f'房间 {self._real_room_id} 连接关闭')
                            break

                except asyncio.CancelledError:
                    self._running = False
                    raise
                finally:
                    if self._heartbeat_task:
                        self._heartbeat_task.cancel()
                        self._heartbeat_task = None
                    await session.close()

            except asyncio.CancelledError:
                self._running = False
                break
            except aiohttp.ClientError as e:
                logger.error(f'房间 {self._real_room_id} 连接异常: {e}')
            except Exception as e:
                logger.error(f'房间 {self._real_room_id} 发生错误: {e}')
            finally:
                if self._heartbeat_task:
                    self._heartbeat_task.cancel()
                    self._heartbeat_task = None

            if not self._running:
                break

            retry_count += 1
            delay = min(3 + retry_count * 2, max_delay)
            logger.info(f'房间 {self._real_room_id} 将在 {delay}s 后重连...')
            await asyncio.sleep(delay)

    def close(self):
        """关闭连接"""
        self._running = False
        if self._ws and not self._ws.closed:
            try:
                self._ws.close()
            except Exception:
                pass
        logger.info(f'房间 {self._real_room_id} WebSocket 连接已关闭')
