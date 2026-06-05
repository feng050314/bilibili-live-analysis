"""
B站弹幕协议解析器
基于 B站官方协议文档和 blivedm 项目实现

协议格式（8字节头部 + Body）：
+--------+--------+--------+--------+--------+--------+--------+--------+--------+
|  Packet Size (4 Bytes, Big Endian) | Header Size (2B) | Protocol (2B) | 
+--------+--------+--------+--------+--------+--------+--------+--------+--------+
|        Sequence (4 Bytes, Big Endian)       | 
+--------+--------+--------+--------+--------+--------+--------+--------+--------+
|                           Body...
+--------+--------+--------+--------+--------+--------+--------+--------+

操作码（Operation）：
+----------+------------------+
| 操作码    | 说明              |
+----------+------------------+
| 2        | 心跳Reply         |
| 3        | 心跳               |
| 5        | 通知              |
| 7        | 进入房间请求       |
| 8        | 进入房间应答       |
| 16       | 房间信息（含人气值）|
+----------+------------------+
"""

import struct
import json
from enum import IntEnum

class BilibiliProtocol:
    """B站弹幕协议解析"""
    
    # 操作码定义
    class OpCode(IntEnum):
        HEARTBEAT_REPLY = 2      # 心跳回应
        HEARTBEAT = 3            # 心跳
        NOTIFY = 5               # 通知（弹幕、礼物等）
        JOIN_ROOM_REQUEST = 7   # 进入房间请求
        JOIN_ROOM_RESPONSE = 8   # 进入房间应答
        ROOM_INFO = 16          # 房间信息（含人气值）
    
    # 消息类型（弹幕协议内部类型）
    class MsgType:
        DANMAKU = 'DANMU_MSG'                    # 弹幕
        GIFT = 'SEND_GIFT'                       # 礼物
        GUARD_BUY = 'GUARD_BUY'                  # 大航海购买
        SUPER_CHAT = 'SUPER_CHAT_MESSAGE'        # 醒目留言
        LIKE = 'LIKE_INFO_V3_CLICK'               # 点赞
        INTERACT = 'INTERACT_WORD'                # 用户进入/关注
        ROOM_REAL_TIME_INFO = 'ROOM_REAL_TIME_INFO_UPDATE'  # 房间实时信息
    
    @staticmethod
    def unpack_header(data):
        """
        解析数据包头部
        返回：(header_size, protocol, operation, sequence)
        """
        if len(data) < 16:
            return None
        
        try:
            packet_size = struct.unpack('>I', data[0:4])[0]
            header_size = struct.unpack('>H', data[4:6])[0]
            protocol = struct.unpack('>H', data[6:8])[0]
            operation = struct.unpack('>I', data[8:12])[0]
            sequence = struct.unpack('>I', data[12:16])[0]
            
            return {
                'packet_size': packet_size,
                'header_size': header_size,
                'protocol': protocol,
                'operation': operation,
                'sequence': sequence,
                'body': data[header_size:packet_size]
            }
        except struct.error:
            return None
    
    @staticmethod
    def pack_heartbeat():
        """
        打包心跳包（Body 为空，服务端通过心跳回应返回房间人气值）
        心跳包说明：
        - 操作类型：2 (HEARTBEAT)
        - 协议版本：1（纯心跳包）
        - 发送频率：建议每 25 秒发送一次，超过 70 秒不发送则被服务端断开连接
        """
        header = struct.pack('>IHHII',
            16,              # packet_size（无 body，只有 16 字节头部）
            16,              # header_size
            1,               # protocol (raw heartbeat)
            BilibiliProtocol.OpCode.HEARTBEAT,
            1                # sequence
        )
        return header
    
    @staticmethod
    def pack_join_room_body(room_id, token=''):
        """
        打包进入房间请求包（返回完整二进制包体）
        token 参数可从 getConf API 获取，增强认证
        """
        body = json.dumps({
            'roomid': int(room_id),
            'uid': 0,
            'protover': 2,
            'platform': 'web',
            'clientver': '2.6.33',
            'type': 2,
            **({'key': token} if token else {})
        }, separators=(',', ':')).encode('utf-8')

        header = struct.pack('>IHHII',
            16 + len(body),
            16,
            1,
            BilibiliProtocol.OpCode.JOIN_ROOM_REQUEST,
            1
        )
        return header + body
    
    @staticmethod
    def parse_message(body):
        """
        解析消息体
        返回消息字典列表
        """
        messages = []
        
        # 尝试多种编码
        try:
            text = body.decode('utf-8')
        except UnicodeDecodeError:
            try:
                text = body.decode('gbk')
            except UnicodeDecodeError:
                return messages
        
        # JSON 数组格式（多条消息）
        if text.startswith('['):
            try:
                items = json.loads(text)
                for item in items:
                    msg = BilibiliProtocol._parse_danmu_item(item)
                    if msg:
                        messages.append(msg)
            except json.JSONDecodeError:
                pass
        
        # JSON 对象格式（单条消息）
        elif text.startswith('{'):
            try:
                item = json.loads(text)
                msg = BilibiliProtocol._parse_danmu_item(item)
                if msg:
                    messages.append(msg)
            except json.JSONDecodeError:
                pass
        
        return messages
    
    @staticmethod
    def _parse_danmu_item(item):
        """
        解析单条弹幕/礼物消息
        """
        if not isinstance(item, dict):
            return None
        
        cmd = item.get('cmd', '')
        
        # 弹幕消息
        if cmd == BilibiliProtocol.MsgType.DANMAKU:
            info = item.get('info', [])
            if len(info) >= 2:
                user = info[2] if len(info) > 2 else {}
                content = info[1] if len(info) > 1 else ''
                
                return {
                    'type': 'danmu',
                    'user_id': user.get('2', 0),
                    'user_name': user.get('1', ''),
                    'content': content,
                    'timestamp': item.get('ctime', '')
                }
        
        # 礼物消息
        elif cmd == BilibiliProtocol.MsgType.GIFT:
            return {
                'type': 'gift',
                'gift_name': item.get('data', {}).get('giftName', ''),
                'gift_count': item.get('data', {}).get('num', 1),
                'user_name': item.get('data', {}).get('uname', ''),
                'user_id': item.get('data', {}).get('uid', 0),
                'value': item.get('data', {}).get('price', 0) * item.get('data', {}).get('num', 1)
            }
        
        # 大航海
        elif cmd == BilibiliProtocol.MsgType.GUARD_BUY:
            return {
                'type': 'guard',
                'user_name': item.get('data', {}).get('username', ''),
                'user_id': item.get('data', {}).get('uid', 0),
                'guard_level': item.get('data', {}).get('guard_level', 0)
            }
        
        # 醒目留言
        elif cmd == BilibiliProtocol.MsgType.SUPER_CHAT:
            return {
                'type': 'superchat',
                'user_name': item.get('data', {}).get('uname', ''),
                'user_id': item.get('data', {}).get('uid', 0),
                'content': item.get('data', {}).get('message', ''),
                'price': item.get('data', {}).get('price', 0)
            }
        
        # 点赞
        elif 'like' in cmd.lower() or cmd == BilibiliProtocol.MsgType.LIKE:
            return {
                'type': 'like',
                'count': item.get('data', {}).get('click_count', 0)
            }
        
        # 用户进入
        elif cmd == BilibiliProtocol.MsgType.INTERACT:
            return {
                'type': 'interact',
                'user_name': item.get('data', {}).get('uname', ''),
                'user_id': item.get('data', {}).get('uid', 0),
                'msg_type': item.get('data', {}).get('msg_type', 1)
            }
        
        # 房间实时信息（人气值）
        elif cmd == BilibiliProtocol.MsgType.ROOM_REAL_TIME_INFO:
            return {
                'type': 'room_stats',
                'online': item.get('data', {}).get('online', 0),
                'fan_count': item.get('data', {}).get('fan_count', 0)
            }
        
        return None