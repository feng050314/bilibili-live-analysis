"""
统计计算服务
"""
from backend.models.live_room import LiveRoomModel
from backend.models.live_stats import LiveStatsModel
from backend.models.interaction import InteractionModel

class StatsService:
    """统计计算服务"""
    
    def __init__(self):
        self.room_model = LiveRoomModel()
        self.stats_model = LiveStatsModel()
        self.interaction_model = InteractionModel()
    
    def get_category_heatmap_data(self):
        """获取分类热力图数据"""
        category_stats = self.stats_model.get_category_stats()
        
        result = []
        for item in category_stats:
            result.append({
                'category': item['category'],
                'avg_online': round(float(item['avg_online'] or 0)),
                'max_online': round(float(item['max_online'] or 0)),
                'room_count': item['room_count']
            })
        
        return result
    
    def get_top_rooms_stats(self, limit=10):
        """获取热门房间统计数据"""
        rooms = self.room_model.get_top_rooms(limit=limit)
        
        result = []
        for room in rooms:
            # 获取最近一小时的数据
            history = self.stats_model.get_history(room['room_id'], minutes=60)
            
            avg_online = 0
            max_online = 0
            if history:
                online_counts = [h['online_count'] for h in history]
                avg_online = sum(online_counts) // len(online_counts)
                max_online = max(online_counts)
            
            result.append({
                'room_id': room['room_id'],
                'title': room['title'],
                'anchor_name': room['anchor_name'],
                'category': room['category'],
                'current_online': room['online_count'],
                'avg_online': avg_online,
                'max_online': max_online
            })
        
        return result
    
    def get_interaction_correlation(self, room_id):
        """分析互动量与热度的相关性"""
        # 获取最近的历史数据
        history = self.stats_model.get_history(room_id, minutes=60)
        interactions = self.interaction_model.get_type_counts(room_id, minutes=60)
        
        if not history or not interactions:
            return {
                'correlation': 0,
                'insight': '数据不足，无法分析相关性'
            }
        
        # 简化计算：计算总互动数
        total_interactions = sum(item['count'] for item in interactions)
        avg_online = sum(h['online_count'] for h in history) // len(history)
        
        # 简单相关性估算（实际应使用更复杂的统计方法）
        if avg_online > 0:
            ratio = total_interactions / avg_online
            insight = f'平均每 {round(avg_online / max(total_interactions, 1), 1)} 人产生一次互动'
        else:
            ratio = 0
            insight = '当前在线人数为0'
        
        return {
            'total_interactions': total_interactions,
            'avg_online': avg_online,
            'ratio': round(ratio, 4),
            'insight': insight,
            'interactions_breakdown': interactions
        }
    
    def get_overview(self):
        """获取系统总览数据（每日汇总）"""
        try:
            live_rooms = self.room_model.get_all(live_only=True, limit=1000)

            conn = self.room_model.get_connection()
            cursor = conn.cursor()
            cursor.execute('SELECT SUM(total_watchers) FROM live_rooms')
            total_watchers = cursor.fetchone()[0] or 0
            cursor.close()
            conn.close()

            interactions = self.interaction_model.get_type_counts(minutes=60)
            total_interactions = sum(item['count'] for item in interactions)

            return {
                'live_rooms_count': len(live_rooms),
                'total_watchers': total_watchers,
                'total_interactions': total_interactions,
                'recent_interactions': interactions
            }
        except Exception as e:
            return {
                'error': str(e)
            }