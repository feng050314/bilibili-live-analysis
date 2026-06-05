"""
数据清洗服务
"""
from datetime import datetime

class DataCleaner:
    """数据清洗服务"""
    
    @staticmethod
    def clean_room_data(room_data):
        """清洗直播间数据"""
        if not room_data:
            return {}
        
        # 清理字符串字段
        for field in ['title', 'anchor_name', 'category']:
            if field in room_data and room_data[field]:
                room_data[field] = str(room_data[field]).strip()
        
        # 清理数值字段
        for field in ['online_count', 'total_watchers', 'followers']:
            if field in room_data:
                room_data[field] = max(0, int(room_data.get(field, 0)))
        
        return room_data
    
    @staticmethod
    def clean_stats_data(stats_data):
        """清洗统计数据"""
        if not stats_data:
            return []
        
        cleaned = []
        for record in stats_data:
            # 过滤异常值
            online = int(record.get('online_count', 0))
            if online < 0:
                online = 0
            
            # 限制极端值（超过1000万的在线人数）
            if online > 10000000:
                online = 10000000
            
            record['online_count'] = online
            cleaned.append(record)
        
        return cleaned
    
    @staticmethod
    def clean_interaction_data(interactions):
        """清洗互动数据"""
        if not interactions:
            return []
        
        cleaned = []
        for item in interactions:
            # 清理内容字段
            if 'content' in item and item['content']:
                content = str(item['content'])
                # 移除特殊字符
                content = content.replace('\x00', '').replace('\x1a', '')
                item['content'] = content[:500]  # 限制长度
            
            # 清理数值
            if 'value' in item:
                item['value'] = max(0, int(item.get('value', 0)))
            
            cleaned.append(item)
        
        return cleaned
    
    @staticmethod
    def fill_missing_values(data, default_values=None):
        """填充缺失值"""
        if default_values is None:
            default_values = {
                'online_count': 0,
                'total_watchers': 0,
                'like_count': 0,
                'follower_count': 0
            }
        
        for key, default in default_values.items():
            if key not in data or data[key] is None:
                data[key] = default
        
        return data
    
    @staticmethod
    def deduplicate_history(history):
        """去除历史数据中的重复记录"""
        if not history:
            return []
        
        seen = set()
        result = []
        
        for record in history:
            # 使用时间戳和在线人数作为去重键
            key = (record.get('room_id'), record.get('timestamp'))
            if key not in seen:
                seen.add(key)
                result.append(record)
        
        return result