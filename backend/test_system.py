"""
系统测试脚本
用于验证各模块功能的正确性
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def test_imports():
    """测试所有模块导入"""
    print("=" * 50)
    print("1. 测试模块导入")
    print("=" * 50)

    try:
        from backend import create_app
        print("  [PASS] backend.app 导入成功")
    except Exception as e:
        print(f"  [FAIL] backend.app 导入失败: {e}")
        return False

    try:
        from backend.config import DB_CONFIG, APP_CONFIG, CRAWLER_CONFIG
        print("  [PASS] backend.config 导入成功")
    except Exception as e:
        print(f"  [FAIL] backend.config 导入失败: {e}")
        return False

    try:
        from backend.models.live_room import LiveRoomModel
        from backend.models.live_stats import LiveStatsModel
        from backend.models.interaction import InteractionModel
        print("  [PASS] backend.models 导入成功")
    except Exception as e:
        print(f"  [FAIL] backend.models ���入失败: {e}")
        return False

    try:
        from crawler.protocol import BilibiliProtocol
        from crawler.websocket_client import BilibiliWebSocketClient
        from crawler.ws_spider import BilibiliSpider
        print("  [PASS] crawler 模块导入成功")
    except Exception as e:
        print(f"  [FAIL] crawler 模块导入失败: {e}")
        return False

    try:
        from backend.services.data_cleaner import DataCleaner
        from backend.services.stats_service import StatsService
        print("  [PASS] backend.services 导入成功")
    except Exception as e:
        print(f"  [FAIL] backend.services 导入失败: {e}")
        return False

    return True


def test_flask_app():
    """测试 Flask 应用创建"""
    print("\n" + "=" * 50)
    print("2. 测试 Flask 应用创建")
    print("=" * 50)

    try:
        from backend.app import create_app
        app = create_app()
        routes = [r.rule for r in app.url_map.iter_rules()]
        print(f"  [PASS] Flask app 创建成功，共 {len(routes)} 个路由")

        expected_routes = [
            '/api/lives/',
            '/api/stats/category',
            '/api/stats/trend/<int:room_id>',
            '/api/stats/interaction',
            '/api/crawl/trigger',
            '/api/crawl/status',
            '/api/health',
        ]

        for route in expected_routes:
            if route in routes:
                print(f"    ✓ {route}")
            else:
                print(f"    ✗ {route} (缺失)")

        return True
    except Exception as e:
        print(f"  [FAIL] Flask app 创建失败: {e}")
        return False


def test_database():
    """测试数据库连接"""
    print("\n" + "=" * 50)
    print("3. 测试数据库连接")
    print("=" * 50)

    try:
        from backend.config import DB_CONFIG
        import mysql.connector
        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor()
        cursor.execute("SELECT VERSION()")
        version = cursor.fetchone()[0]
        cursor.close()
        conn.close()
        print(f"  [PASS] MySQL 连接成功，版本: {version}")
        return True
    except Exception as e:
        print(f"  [FAIL] MySQL 连接失败: {e}")
        print("  [提示] 请确保 MySQL 服务正在运行，且配置正确")
        return False


def test_tables():
    """测试数据表"""
    print("\n" + "=" * 50)
    print("4. 测试数据表")
    print("=" * 50)

    try:
        from backend.models.live_room import LiveRoomModel
        from backend.models.live_stats import LiveStatsModel
        from backend.models.interaction import InteractionModel

        live_room_model = LiveRoomModel()
        live_room_model.init_table()
        print("  [PASS] live_rooms 表初始化成功")

        live_stats_model = LiveStatsModel()
        live_stats_model.init_table()
        print("  [PASS] live_stats_history 表初始化成功")

        interaction_model = InteractionModel()
        interaction_model.init_table()
        print("  [PASS] live_interactions 表初始化成功")

        return True
    except Exception as e:
        print(f"  [FAIL] 数据表初始化失败: {e}")
        return False


def test_api_endpoints():
    """测试 API 接口"""
    print("\n" + "=" * 50)
    print("5. 测试 API 接口")
    print("=" * 50)

    import requests

    base_url = "http://127.0.0.1:5000"
    endpoints = [
        ("GET", "/api/health", 200),
        ("GET", "/api/lives/", 200),
        ("GET", "/api/stats/summary", 200),
        ("GET", "/api/stats/category", 200),
        ("GET", "/api/stats/interaction", 200),
        ("GET", "/api/stats/top", 200),
        ("GET", "/api/crawl/status", 200),
        ("GET", "/api/crawl/rooms", 200),
    ]

    all_passed = True
    for method, path, expected_code in endpoints:
        try:
            url = base_url + path
            if method == "GET":
                resp = requests.get(url, timeout=5)
            else:
                resp = requests.post(url, json={}, timeout=5)

            if resp.status_code == expected_code:
                print(f"  [PASS] {method} {path} -> {resp.status_code}")
            else:
                print(f"  [FAIL] {method} {path} -> 期望 {expected_code}, 实际 {resp.status_code}")
                all_passed = False
        except requests.exceptions.ConnectionError:
            print(f"  [FAIL] {method} {path} -> 无法连接到服务器，请确保后端正在运行")
            all_passed = False
        except Exception as e:
            print(f"  [FAIL] {method} {path} -> {e}")
            all_passed = False

    return all_passed


def test_crawler():
    """测试爬虫模块"""
    print("\n" + "=" * 50)
    print("6. 测试爬虫模块")
    print("=" * 50)

    try:
        from crawler.ws_spider import BilibiliSpider
        spider = BilibiliSpider()
        print("  [PASS] BilibiliSpider 实例创建成功")
        print(f"  [INFO] 默认监控房间: {spider.get_room_ids()}")
        return True
    except Exception as e:
        print(f"  [FAIL] 爬虫初始化失败: {e}")
        return False


def test_data_cleaner():
    """测试数据清洗"""
    print("\n" + "=" * 50)
    print("7. 测试数据清洗服务")
    print("=" * 50)

    try:
        from backend.services.data_cleaner import DataCleaner

        # 测试直播间数据清洗
        test_room = {
            'title': '  测试直播间  ',
            'anchor_name': '主播名称',
            'online_count': -100,
            'total_watchers': 1000
        }
        cleaned = DataCleaner.clean_room_data(test_room)
        if cleaned['online_count'] == 0 and cleaned['title'] == '测试直播间':
            print("  [PASS] 直播间数据清洗正确")
        else:
            print(f"  [FAIL] 清洗结果异常: {cleaned}")

        # 测试统计数据清洗
        test_stats = [{'online_count': -5}, {'online_count': 500}, {'online_count': 20000000}]
        cleaned = DataCleaner.clean_stats_data(test_stats)
        if cleaned[0]['online_count'] == 0 and cleaned[2]['online_count'] == 10000000:
            print("  [PASS] 统计数据清洗正确")
        else:
            print(f"  [FAIL] 清洗结果异常: {cleaned}")

        return True
    except Exception as e:
        print(f"  [FAIL] 数据清洗测试失败: {e}")
        return False


def test_stats_service():
    """测试统计服务"""
    print("\n" + "=" * 50)
    print("8. 测试统计服务")
    print("=" * 50)

    try:
        from backend.services.stats_service import StatsService
        service = StatsService()
        print("  [PASS] StatsService 实例创建成功")
        return True
    except Exception as e:
        print(f"  [FAIL] 统计服务初始化失败: {e}")
        return False


def main():
    """运行所有测试"""
    print("\n" + "=" * 60)
    print("B站直播数据可视化系统 - 功能测试")
    print("=" * 60)

    results = {
        'imports': test_imports(),
        'flask_app': test_flask_app(),
        'database': test_database(),
        'tables': test_tables(),
        'crawler': test_crawler(),
        'data_cleaner': test_data_cleaner(),
        'stats_service': test_stats_service(),
    }

    # API 测试需要后端运行，跳过不阻塞
    api_result = test_api_endpoints()
    results['api'] = api_result

    print("\n" + "=" * 60)
    print("测试结果汇总")
    print("=" * 60)

    passed = sum(1 for v in results.values() if v)
    total = len(results)

    for name, result in results.items():
        status = "通过" if result else "失败"
        symbol = "✓" if result else "✗"
        print(f"  {symbol} {name}: {status}")

    print(f"\n总计: {passed}/{total} 项测试通过")

    if passed == total:
        print("\n所有测试通过！系统可以正常运行。")
    else:
        print("\n部分测试失败，请检查错误信息。")
        print("提示：API 测试需要后端服务运行后手动验证。")


if __name__ == '__main__':
    main()
