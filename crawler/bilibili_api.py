"""
B站开放平台 API 封装
用于获取弹幕、礼物、点赞等互动数据

B站开放平台文档：https://open-live.bilibili.com/document/
申请地址：https://open-live.bilibili.com/
"""

import time
import json
import hmac
import asyncio
import hashlib
import base64
import requests
import logging
import aiohttp
from urllib.parse import urlencode

logger = logging.getLogger(__name__)


class BilibiliOpenPlatformAPI:
    """
    B站直播开放平台 API 客户端
    
    使用说明：
    1. 注册开发者账号：https://open-live.bilibili.com/
    2. 创建应用，获取 app_id 和 app_secret
    3. 实例化此类并调用相关方法
    
    示例：
        api = BilibiliOpenPlatformAPI(app_id, app_secret)
        api.connect(room_id)
    """
    
    # API 基础地址
    BASE_URL = 'https://open-live.bilibili.com'
    
    # API 端点
    ENDPOINTS = {
        'token': '/compatible/v2/XliveStreamData/getTokenByCode',  # 获取 Token
        'websocket': '/compatible/v2/XliveStreamData/getWebSocketLink',  # 获取 WebSocket 连接
        'gift_info': '/compatible/v2/XliveStreamData/getGiftList',  # 礼物列表
        'user_info': '/compatible/v2/XliveStreamData/getUserInfo',  # 用户信息
    }
    
    def __init__(self, app_id, app_secret, debug=False):
        """
        初始化 API 客户端
        
        Args:
            app_id: 应用ID
            app_secret: 应用密钥
            debug: 是否开启调试模式
        """
        self.app_id = app_id
        self.app_secret = app_secret
        self.debug = debug
        
        self.access_token = None
        self.expires_at = 0  # Token 过期时间戳
        
        # 缓存的连接信息
        self.connections = {}  # room_id -> connection_info
    
    def _generate_signature(self, params):
        """
        生成签名
        
        B站开放平台使用 HMAC-SHA256 签名：
        1. 将参数按 key 升序排列
        2. 拼接成 key=value&key=value 格式
        3. 使用 app_secret 作为密钥进行 HMAC-SHA256 签名
        4. 将签名结果 Base64 编码
        """
        # 按 key 升序排列
        sorted_params = sorted(params.items(), key=lambda x: x[0])
        query_string = '&'.join([f'{k}={v}' for k, v in sorted_params])
        
        # 生成签名
        signature = hmac.new(
            self.app_secret.encode('utf-8'),
            query_string.encode('utf-8'),
            hashlib.sha256
        ).digest()
        
        # Base64 编码
        sign = base64.b64encode(signature).decode('utf-8')
        
        return sign
    
    def _make_request(self, endpoint, params=None, method='GET'):
        """
        发送 API 请求
        
        Args:
            endpoint: API 端点
            params: 请求参数
            method: 请求方法 (GET/POST)
        
        Returns:
            API 响应数据
        """
        if params is None:
            params = {}
        
        # 添加通用参数
        params['app_id'] = self.app_id
        params['timestamp'] = int(time.time())
        params['nonce'] = int(time.time() * 1000) % 1000000
        
        # 生成签名
        params['sign'] = self._generate_signature(params)
        
        # 构建 URL
        url = self.BASE_URL + endpoint
        
        if method == 'GET':
            response = requests.get(url, params=params, timeout=30)
        else:
            response = requests.post(url, json=params, timeout=30)
        
        if response.status_code == 200:
            data = response.json()
            if data.get('code') == 0:
                return data.get('data', {})
            else:
                logger.error(f"API 请求失败: {data.get('message')}")
                return None
        else:
            logger.error(f"HTTP 请求失败: {response.status_code}")
            return None
    
    def get_token(self, room_id):
        """
        获取访问令牌
        
        Args:
            room_id: 直播间ID
        
        Returns:
            访问令牌信息
        """
        params = {
            'room_id': int(room_id)
        }
        
        data = self._make_request(self.ENDPOINTS['token'], params)
        
        if data:
            self.access_token = data.get('access_token')
            self.expires_at = time.time() + data.get('expires_in', 3600)
            logger.info(f"获取 Token 成功，有效期至 {self.expires_at}")
        
        return data
    
    def get_websocket_link(self, room_id):
        """
        获取 WebSocket 连接信息
        
        Args:
            room_id: 直播间ID
        
        Returns:
            WebSocket 连接信息，包含 wss_link 和 auth_string
        """
        if not self.access_token or time.time() >= self.expires_at:
            self.get_token(room_id)
        
        params = {
            'room_id': int(room_id),
            'access_token': self.access_token
        }
        
        data = self._make_request(self.ENDPOINTS['websocket'], params)
        
        if data:
            # 缓存连接信息
            self.connections[room_id] = data
            logger.info(f"获取 WebSocket 连接信息成功")
        
        return data
    
    def get_gift_list(self, platform_id=1):
        """
        获取礼物列表
        
        Args:
            platform_id: 平台ID (1: PC, 2: H5, 3: Android, 4: iOS)
        
        Returns:
            礼物列表
        """
        params = {
            'platform_id': platform_id
        }
        
        return self._make_request(self.ENDPOINTS['gift_info'], params)
    
    def get_user_info(self, uid):
        """
        获取用户信息
        
        Args:
            uid: 用户ID
        
        Returns:
            用户信息
        """
        params = {
            'uid': int(uid)
        }
        
        return self._make_request(self.ENDPOINTS['user_info'], params)
    
    def is_connected(self, room_id):
        """检查是否已连接指定房间"""
        return room_id in self.connections


class BilibiliOpenPlatformWebSocket:
    """
    B站开放平台 WebSocket 客户端
    
    用于接收弹幕、礼物、点赞等实时数据
    
    使用示例：
        client = BilibiliOpenPlatformWebSocket(app_id, app_secret, room_id)
        client.set_callbacks(on_danmu, on_gift, on_stats)
        asyncio.run(client.connect())
    """
    
    def __init__(self, app_id, app_secret, room_id, debug=False):
        self.api = BilibiliOpenPlatformAPI(app_id, app_secret, debug)
        self.room_id = int(room_id)
        self.debug = debug
        
        self._ws = None
        self._running = False
        
        # 回调函数
        self._on_danmu = None
        self._on_gift = None
        self._on_stats = None
        self._on_error = None
    
    def set_callbacks(self, on_danmu=None, on_gift=None, on_stats=None, on_error=None):
        """设置回调函数"""
        if on_danmu:
            self._on_danmu = on_danmu
        if on_gift:
            self._on_gift = on_gift
        if on_stats:
            self._on_stats = on_stats
        if on_error:
            self._on_error = on_error
    
    async def connect(self):
        """
        建立 WebSocket 连接
        """
        # 获取连接信息
        conn_info = self.api.get_websocket_link(self.room_id)
        
        if not conn_info:
            logger.error("获取 WebSocket 连接信息失败")
            return False
        
        wss_link = conn_info.get('wss_link')
        auth_string = conn_info.get('auth_string')
        
        if not wss_link or not auth_string:
            logger.error("WebSocket 连接信息不完整")
            return False
        
        try:
            async with aiohttp.ClientSession() as session:
                self._ws = await session.ws_connect(
                    wss_link,
                    timeout=aiohttp.ClientTimeout(total=30)
                )
                
                # 发送认证
                await self._ws.send_str(auth_string)
                
                self._running = True
                
                # 开始接收消息
                await self._receive_loop()
                
                return True
                
        except Exception as e:
            logger.error(f"WebSocket 连接失败: {e}")
            if self._on_error:
                self._on_error(str(e))
            return False
    
    async def _receive_loop(self):
        """消息接收循环"""
        while self._running:
            if self._ws is None or self._ws.closed:
                break
            
            try:
                msg = await self._ws.receive()
                
                if msg.type == aiohttp.WSMsgType.TEXT:
                    await self._handle_message(msg.data)
                elif msg.type == aiohttp.WSMsgType.CLOSED:
                    logger.warning('WebSocket 连接已关闭')
                    break
                    
            except Exception as e:
                logger.error(f'接收消息异常: {e}')
                break
    
    async def _handle_message(self, data):
        """处理接收到的消息"""
        try:
            msg = json.loads(data)
            msg_type = msg.get('cmd', '')
            
            # 弹幕消息
            if msg_type == 'DANMU_MSG':
                info = msg.get('info', [])
                if isinstance(info, list) and len(info) >= 3:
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
                    if uname and content and self._on_danmu:
                        danmu_data = {
                            'type': 'danmu',
                            'user_id': uid,
                            'user_name': uname,
                            'content': content,
                            'room_id': self.room_id
                        }
                        self._on_danmu(danmu_data)
            
            # 礼物消息
            elif msg_type == 'SEND_GIFT':
                data = msg.get('data', {})
                gift_data = {
                    'type': 'gift',
                    'gift_name': data.get('giftName', ''),
                    'gift_count': data.get('num', 1),
                    'user_name': data.get('uname', ''),
                    'user_id': data.get('uid', 0),
                    'value': data.get('price', 0) * data.get('num', 1),
                    'room_id': self.room_id
                }
                if self._on_gift:
                    self._on_gift(gift_data)
            
            # 房间统计
            elif msg_type == 'ROOM_REAL_TIME_INFO_UPDATE':
                data = msg.get('data', {})
                stats_data = {
                    'type': 'stats',
                    'online': data.get('online', 0),
                    'fan_count': data.get('fan_count', 0),
                    'room_id': self.room_id
                }
                if self._on_stats:
                    self._on_stats(stats_data)
            
        except json.JSONDecodeError:
            pass
    
    async def close(self):
        """关闭连接"""
        self._running = False
        if self._ws and not self._ws.closed:
            await self._ws.close()


# 便捷函数：使用开放平台获取弹幕
async def get_open_live_danmu(app_id, app_secret, room_id, duration=60, on_message=None):
    """
    使用 B站开放平台获取弹幕（需要申请）
    
    Args:
        app_id: 应用ID
        app_secret: 应用密钥
        room_id: 直播间ID
        duration: 持续时间（秒）
        on_message: 消息回调函数
    
    Returns:
        收集到的消息列表
    """
    messages = []
    
    def on_danmu(msg):
        messages.append(msg)
        if on_message:
            on_message(msg)
    
    client = BilibiliOpenPlatformWebSocket(app_id, app_secret, room_id, debug=True)
    client.set_callbacks(on_danmu=on_danmu)
    
    task = asyncio.create_task(client.connect())
    await asyncio.sleep(duration)
    
    await client.close()
    task.cancel()
    
    return messages


if __name__ == '__main__':
    # 测试代码（需要先申请开放平台权限）
    print("=" * 50)
    print("B站开放平台 API 测试")
    print("=" * 50)
    print()
    print("使用方法：")
    print("1. 访问 https://open-live.bilibili.com/ 注册账号")
    print("2. 创建应用，获取 app_id 和 app_secret")
    print("3. 修改本文件中的 app_id 和 app_secret")
    print("4. 运行此脚本进行测试")
    print()
    print("注意：开放平台需要申请权限，部分接口可能需要企业资质")