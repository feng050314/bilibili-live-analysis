"""
B站 WebSocket 弹幕客户端
基于 B站弹幕协议实现，支持断线重连和心跳机制
"""
import asyncio
import json
import struct
import zlib
import time
import logging
import threading
import brotli
import websocket
from crawler.protocol import BilibiliProtocol

logger = logging.getLogger(__name__)

# B站 API 请求头（必须包含这些才能通过验证）
BILI_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Referer': 'https://live.bilibili.com/',
    'Origin': 'https://live.bilibili.com'
}


class BilibiliWebSocketClient:
    """
    B站直播弹幕 WebSocket 客户端
    使用 websocket-client 库连接 B站弹幕服务器
    """

    def __init__(self, room_id, debug=False):
        self.room_id = int(room_id)
        self.debug = debug
        self._real_room_id = None
        self._running = False
        self._ws = None
        self._ws_thread = None
        self._zlib_decompressor = zlib.decompressobj()
        self._should_reconnect = False  # 独立标志：是否应该重连

        # 回调函数
        self._on_danmu = None
        self._on_gift = None
        self._on_stats = None
        self._on_guard = None
        self._on_superchat = None
        self._on_interact = None
        self._on_error = None

    def set_callbacks(self, on_danmu=None, on_gift=None, on_stats=None,
                     on_guard=None, on_superchat=None, on_interact=None, on_error=None):
        if on_danmu:
            self._on_danmu = on_danmu
        if on_gift:
            self._on_gift = on_gift
        if on_stats:
            self._on_stats = on_stats
        if on_guard:
            self._on_guard = on_guard
        if on_superchat:
            self._on_superchat = on_superchat
        if on_interact:
            self._on_interact = on_interact
        if on_error:
            self._on_error = on_error

    def _get_ws_config(self):
        """同步获取 WebSocket 连接配置"""
        import requests
        url = f'https://api.live.bilibili.com/room/v1/Danmu/getConf?room_id={self.room_id}&platform=pc&player=web'
        try:
            resp = requests.get(url, headers=BILI_HEADERS, timeout=10)
            data = resp.json()
            if data.get('code') == 0:
                conf = data['data']
                hsl = conf.get('host_server_list', [])
                if hsl:
                    srv = hsl[0]
                    host = srv.get('host', conf.get('host', 'zj-cn-live-comet.chat.bilibili.com'))
                    wss_port = srv.get('wss_port') or 443
                else:
                    host = conf.get('host', 'zj-cn-live-comet.chat.bilibili.com')
                    wss_port = conf.get('wss_port') or 443
                return host, wss_port, conf.get('token', '')
        except Exception as e:
            logger.error(f'获取WS配置失败: {e}')
        return 'zj-cn-live-comet.chat.bilibili.com', 443, ''

    def _get_real_room_id(self):
        """同步获取真实房间ID"""
        import requests
        url = f'https://api.live.bilibili.com/room/v1/Room/room_init?id={self.room_id}'
        try:
            resp = requests.get(url, headers=BILI_HEADERS, timeout=10)
            data = resp.json()
            if data.get('code') == 0:
                rid = data['data'].get('room_id')
                logger.info(f'房间 {self.room_id} -> 真实ID: {rid}')
                return rid
        except Exception as e:
            logger.error(f'获取真实房间ID失败: {e}')
        return self.room_id

    def connect(self):
        """启动连接（在独立线程中运行）"""
        if self._running:
            return
        self._running = True
        self._should_reconnect = True

        def run():
            self._connect_loop()

        self._ws_thread = threading.Thread(target=run, daemon=True)
        self._ws_thread.start()

    def _get_headers(self):
        """生成浏览器风格的 HTTP headers，模拟真实浏览器访问"""
        import random
        ua_list = [
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0',
        ]
        return {
            'User-Agent': random.choice(ua_list),
            'Referer': 'https://live.bilibili.com/',
            'Origin': 'https://live.bilibili.com',
        }

    def _connect_loop(self):
        """主连接循环"""
        import time as t
        import websocket
        import threading

        def heartbeat_sender(ws):
            """独立线程：每 25 秒发送一次心跳包，保持连接活跃"""
            while self._running and self._ws is ws:
                t.sleep(25)
                if not self._running or self._ws is not ws:
                    break
                try:
                    body = BilibiliProtocol.pack_heartbeat()
                    ws.send(body, opcode=websocket.ABNF.OPCODE_BINARY)
                    if self.debug:
                        logger.debug(f'房间 {self._real_room_id} 发送心跳包')
                except Exception:
                    break

        # 连接重试参数（指数退避）
        retry_count = 0
        max_retry_delay = 60

        while self._should_reconnect:
            try:
                # 重连前重新获取服务器配置（可能服务器已更换）
                host, wss_port, token = self._get_ws_config()
                self._real_room_id = self._get_real_room_id()
                ws_url = f'wss://{host}:{wss_port}/sub'

                self._zlib_decompressor = zlib.decompressobj()

                # 检查是否因频繁重连被限流
                if retry_count > 3:
                    wait = min(10 * (retry_count - 3), max_retry_delay)
                    logger.warning(f'房间 {self._real_room_id} 重连过于频繁，等待 {wait}s...')
                    t.sleep(wait)

                def on_open(ws):
                    # 发送进入房间请求
                    body = BilibiliProtocol.pack_join_room_body(self._real_room_id, token)
                    ws.send(body, opcode=websocket.ABNF.OPCODE_BINARY)
                    logger.info(f'房间 {self._real_room_id} 已发送进入房间请求')

                    # 启动心跳线程
                    hb = threading.Thread(target=heartbeat_sender, args=(ws,), daemon=True)
                    hb.start()

                def on_data(ws, data, data_type, fin):
                    # data_type: ABNF.OPCODE_TEXT(1) or OPCODE_BINARY(2)
                    if data_type == 2 and isinstance(data, bytes) and len(data) >= 16:
                        self._handle_message(data)

                def on_error(ws, err):
                    logger.error(f'房间 {self._real_room_id} WebSocket 错误: {err}')

                def on_close(ws, *args):
                    logger.warning(f'房间 {self._real_room_id} 连接关闭（was_running={self._running}）')

                ws = websocket.WebSocketApp(
                    ws_url,
                    header=self._get_headers(),
                    on_data=on_data,
                    on_error=on_error,
                    on_open=on_open,
                    on_close=on_close,
                )

                self._ws = ws
                headers = self._get_headers()
                logger.info(f'连接 WebSocket: {ws_url} (UA: {headers["User-Agent"][:60]}...)')
                # 记录重连次数，连接成功后重置
                retry_count = 0
                ws.run_forever(ping_interval=30)

                # 连接已断开
                if not self._should_reconnect:
                    break

                retry_count += 1
                # 退避等待
                delay = min(3 + retry_count * 2, max_retry_delay)
                logger.info(f'房间 {self._real_room_id} 将在 {delay}s 后重连（第 {retry_count} 次）...')
                t.sleep(delay)

            except Exception as e:
                logger.error(f'房间 {self._real_room_id} 连接异常: {e}')
                retry_count += 1
                if self._on_error:
                    self._on_error(str(e))
                if self._should_reconnect:
                    delay = min(3 + retry_count * 2, max_retry_delay)
                    t.sleep(delay)

    def _handle_message(self, msg):
        """处理收到的二进制消息"""
        if len(msg) < 16:
            return

        op = int.from_bytes(msg[8:12], 'big')
        ver = int.from_bytes(msg[6:8], 'big')
        hlen = int.from_bytes(msg[4:6], 'big')
        body = msg[hlen:]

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

        elif op == BilibiliProtocol.OpCode.HEARTBEAT:
            if len(body) >= 4:
                popularity = int.from_bytes(body[:4], 'big')
                if self.debug:
                    logger.info(f'心跳回应，人气值: {popularity}')
                if self._on_stats:
                    self._on_stats({
                        'type': 'heartbeat',
                        'popularity': popularity,
                        'room_id': self._real_room_id
                    })

        elif op == BilibiliProtocol.OpCode.NOTIFY:
            self._handle_notify(body)

    def _handle_notify(self, body):
        """解压并处理通知消息"""
        if not body:
            return

        raw = None

        # ver=2：zlib 压缩（国内直播间主要格式）
        if len(body) > 2 and body[:2] in (b'\x78\x9c', b'\x78\x01', b'\x78\xda'):
            try:
                raw = zlib.decompress(body)
            except Exception:
                try:
                    raw = self._zlib_decompressor.decompress(body)
                except Exception:
                    raw = None
        # ver=3：Brotli 压缩（部分直播间）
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
        """解析二进制数据流（可能包含多条子消息）"""
        offset = 0
        while offset + 16 <= len(raw):
            plen = int.from_bytes(raw[offset:offset + 4], 'big')
            hlen = int.from_bytes(raw[offset + 4:offset + 6], 'big')
            bstart = offset + hlen
            bend = offset + plen

            if plen <= 0 or bend > len(raw):
                break

            sub_body = raw[bstart:bend]
            # 子消息内容可能还包含下一级子包头（16字节），递归去掉
            if len(sub_body) >= 16:
                sub_plen = int.from_bytes(sub_body[0:4], 'big')
                sub_hlen = int.from_bytes(sub_body[4:6], 'big')
                if 0 < sub_plen <= len(sub_body) and sub_hlen >= 16:
                    sub_body = sub_body[sub_hlen:sub_plen]

            self._dispatch_single_msg(sub_body)
            offset += plen

    def _dispatch_single_msg(self, msg_body):
        """分发单条 JSON 消息"""
        # 去掉可能残留的子包头
        if len(msg_body) >= 16:
            try:
                plen = int.from_bytes(msg_body[0:4], 'big')
                hlen = int.from_bytes(msg_body[4:6], 'big')
                if 0 < plen <= len(msg_body) and hlen >= 16:
                    json_part = msg_body[hlen:plen]
                    if json_part.startswith(b'{') or json_part.startswith(b'['):
                        msg_body = json_part
            except Exception:
                pass

        if not msg_body:
            return

        try:
            item = json.loads(msg_body)
        except (json.JSONDecodeError, TypeError) as e:
            if self.debug:
                logger.warning(f'JSON解析失败: {e}, raw[:30]={msg_body[:30].hex()}')
            return

        if isinstance(item, list) and len(item) >= 2:
            # 数组格式：["DANMU_MSG", [...]]
            cmd = str(item[0])
            info = item[1] if isinstance(item[1], list) else []
            self._handle_danmu(cmd, info)
            return

        if not isinstance(item, dict):
            return

        cmd = item.get('cmd', '')
        info = item.get('info', [])
        data = item.get('data', {})

        # 处理弹幕
        self._handle_danmu(cmd, info)

        # 处理礼物
        if 'SEND_GIFT' in cmd and isinstance(data, dict) and self._on_gift:
            self._on_gift({
                'type': 'gift',
                'user_id': data.get('uid', 0),
                'user_name': data.get('uname', ''),
                'gift_name': data.get('giftName', ''),
                'gift_count': data.get('num', 1),
                'value': data.get('price', 0) * data.get('num', 1),
                'room_id': self._real_room_id
            })

        # 处理人气值变化（POPULARITY_CHANGE 命令）
        if 'POPULARITY_CHANGE' in cmd and isinstance(data, dict):
            popularity = data.get('popularity', 0)
            if popularity and self._on_stats:
                self._on_stats({
                    'type': 'heartbeat',
                    'popularity': popularity,
                    'room_id': self._real_room_id
                })

        # 处理舰长开通（GUARD_BUY）
        if 'GUARD_BUY' in cmd and isinstance(data, dict) and self._on_guard:
            self._on_guard({
                'type': 'guard',
                'user_id': data.get('uid', 0),
                'user_name': data.get('username', ''),
                'content': f"开通 {data.get('guard_type', 0)} 舰长",
                'value': data.get('price', 0),
                'room_id': self._real_room_id
            })

        # 处理醒目留言/超级聊天（SUPER_CHAT_MESSAGE）
        if 'SUPER_CHAT_MESSAGE' in cmd and isinstance(data, dict) and self._on_superchat:
            msg_data = data.get('message', {}) if isinstance(data.get('message'), dict) else data
            self._on_superchat({
                'type': 'superchat',
                'user_id': msg_data.get('uid', 0),
                'user_name': msg_data.get('uname', ''),
                'content': msg_data.get('message', ''),
                'value': data.get('price', 0),
                'room_id': self._real_room_id
            })

        # 处理用户入场（INTERACT_WORD）
        if 'INTERACT_WORD' in cmd and isinstance(data, dict) and self._on_interact:
            self._on_interact({
                'type': 'enter',
                'user_id': data.get('uid', 0),
                'user_name': data.get('uname', ''),
                'content': '进入直播间',
                'value': 0,
                'room_id': self._real_room_id
            })

    def _handle_danmu(self, cmd, info):
        """提取并分发弹幕"""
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

        if self._on_danmu:
            self._on_danmu({
                'type': 'danmu',
                'user_id': uid,
                'user_name': uname,
                'content': content,
                'room_id': self._real_room_id
            })

    def close(self):
        """关闭连接"""
        self._should_reconnect = False
        self._running = False
        if self._ws:
            try:
                self._ws.close()
            except Exception:
                pass
        logger.info('WebSocket 连接已关闭')
