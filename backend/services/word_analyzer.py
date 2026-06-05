"""
弹幕分词服务
使用 jieba 进行中文分词，统计高频词
"""
import jieba
import re
import logging
from collections import Counter
from typing import List, Dict, Tuple

logger = logging.getLogger(__name__)

# 停用词表
STOPWORDS = {
    # 标点符号
    '的', '了', '是', '在', '我', '有', '和', '就', '不', '人', '都', '一', '一个',
    '上', '也', '很', '到', '说', '要', '去', '你', '会', '着', '没有', '看', '好',
    '自己', '这', '那', '什么', '没', '他', '她', '它', '们', '这个', '那个', '吗',
    '呢', '吧', '啊', '哦', '嗯', '呀', '哈', '嘿', '呃', '噢', '诶', '唉', '诶',
    '哎', '喂', '嗨', '嘿', '哇', '哟', '嘞', '嘛', '咧', '咯', '喽',
    # 数字
    '1', '2', '3', '4', '5', '6', '7', '8', '9', '0', '十', '百', '千', '万',
    # 无意义词
    '还是', '但是', '如果', '因为', '所以', '可以', '已经', '就是', '这样', '那样',
    '怎么', '为什么', '哪里', '哪个', '多少', '几', '谁', '怎样', '这么', '那么',
    '这样', '那样', '一下', '一点', '真的', '其实', '然后', '然后呢', '然后就',
    '不是', '不能', '不会', '不要', '不用', '不用谢', '别', '不用管',
    # B站常用无意义弹幕
    '哈哈哈', '哈哈哈哈', '哈哈哈哈哈哈', '233', '2333', '23333',
    '666', '6666', '溜了', '来了', '报到', '打卡', '签到',
    '牛', '真牛', '厉害', '真厉害', '太厉害了', '强', '真强',
    '顶', '顶顶', '赞', '点赞', '支持', '前排', '前排占座',
    '主播', 'up', 'up主', '阿婆主', 'up主', 'UP主',
    # 英文
    'the', 'a', 'an', 'is', 'are', 'was', 'were', 'be', 'been', 'being',
    'to', 'of', 'in', 'for', 'on', 'with', 'as', 'at', 'by', 'from',
    'i', 'you', 'he', 'she', 'it', 'we', 'they', 'me', 'him', 'her',
    'ok', 'okay', 'yes', 'no', 'yeah', 'yep', 'nop',
}

STOPWORD_PATTERN = re.compile(r'^[0-9]+$')


class WordAnalyzer:
    """弹幕词频分析器"""

    def __init__(self, custom_words: List[str] = None):
        """
        初始化分析器

        Args:
            custom_words: 自定义词典词汇列表
        """
        self.counter = Counter()
        self.total_words = 0
        self.total_danmu = 0

        # 添加自定义词汇（主播名、梗词等）
        if custom_words:
            for word in custom_words:
                jieba.add_word(word)

    def add_word(self, word: str):
        """动态添加词汇到词典"""
        jieba.add_word(word)

    def analyze_danmu(self, danmu_list: List[str], min_length: int = 1) -> List[Dict]:
        """
        分析弹幕列表，返回词频统计

        Args:
            danmu_list: 弹幕内容列表
            min_length: 最小词长度（过滤单字）

        Returns:
            词频统计列表 [{'word': '词', 'count': 次数}, ...]
        """
        self.counter.clear()
        self.total_words = 0
        self.total_danmu = len(danmu_list)

        for content in danmu_list:
            if not content or not isinstance(content, str):
                continue

            # 清洗弹幕内容
            cleaned = self._clean_text(content)

            # 分词
            words = jieba.cut(cleaned, cut_all=False)

            # 过滤并统计
            for word in words:
                word = word.strip().lower()
                if self._is_valid_word(word, min_length):
                    self.counter[word] += 1
                    self.total_words += 1

        return self.get_top_words(limit=100)

    def _clean_text(self, text: str) -> str:
        """清洗弹幕文本"""
        if not text:
            return ''

        # 去除 URL
        text = re.sub(r'http[s]?://\S+', '', text)
        # 去除 @提及
        text = re.sub(r'@[\w]+', '', text)
        # 去除表情符号 [xxx]
        text = re.sub(r'\[[^\]]+\]', '', text)
        # 去除特殊符号（保留中文、英文、数字）
        text = re.sub(r'[^\u4e00-\u9fa5a-zA-Z0-9]', ' ', text)

        return text.strip()

    def _is_valid_word(self, word: str, min_length: int = 1) -> bool:
        """判断是否为有效词汇"""
        if not word or len(word) < min_length:
            return False

        # 过滤纯数字
        if word.isdigit():
            return False

        # 过滤纯英文（太短或无意义）
        if word.isascii() and len(word) < 3:
            return False

        # 过滤停用词
        if word.lower() in STOPWORDS:
            return False

        # 过滤匹配停用词正则的词
        if STOPWORD_PATTERN.match(word):
            return False

        return True

    def get_top_words(self, limit: int = 20, min_count: int = 1) -> List[Dict]:
        """
        获取高频词列表

        Args:
            limit: 返回数量限制
            min_count: 最小出现次数

        Returns:
            按频次排序的词汇列表
        """
        result = []
        for word, count in self.counter.most_common(limit):
            if count >= min_count:
                result.append({
                    'word': word,
                    'count': count,
                    'ratio': round(count / self.total_danmu * 100, 2) if self.total_danmu > 0 else 0
                })
        return result

    def get_stats(self) -> Dict:
        """获取统计信息"""
        return {
            'total_danmu': self.total_danmu,
            'total_words': self.total_words,
            'unique_words': len(self.counter),
            'avg_words_per_danmu': round(self.total_words / self.total_danmu, 2) if self.total_danmu > 0 else 0
        }


# 全局单例
_analyzer = None


def get_analyzer(custom_words: List[str] = None) -> WordAnalyzer:
    """获取全局分析器实例"""
    global _analyzer
    if _analyzer is None:
        _analyzer = WordAnalyzer(custom_words)
    return _analyzer


def analyze_danmu_content(danmu_list: List[str], top_n: int = 20) -> Dict:
    """
    便捷函数：分析弹幕内容

    Args:
        danmu_list: 弹幕内容列表
        top_n: 返回前 N 个高频词

    Returns:
        {
            'words': [{'word': '词', 'count': 次数}, ...],
            'stats': {统计信息}
        }
    """
    analyzer = get_analyzer()
    words = analyzer.analyze_danmu(danmu_list, min_length=2)
    stats = analyzer.get_stats()
    return {
        'words': words[:top_n],
        'stats': stats
    }


# 测试代码
if __name__ == '__main__':
    # 测试弹幕
    test_danmu = [
        '这波操作太秀了',
        '主播真厉害',
        '666666',
        '哈哈哈笑死我了',
        '这波是什么操作',
        '主播加油',
        '厉害厉害',
        '太强了',
        '哈哈哈',
        '这个主播真的很会整活',
        '期待下一期',
        '来了来了',
        '前排占座',
        '支持主播',
        '牛牛牛',
    ]

    analyzer = WordAnalyzer()
    result = analyzer.analyze_danmu(test_danmu, min_length=2)

    print("=" * 50)
    print("弹幕词频分析测试")
    print("=" * 50)
    print(f"\n输入弹幕数: {len(test_danmu)}")
    print(f"统计信息: {analyzer.get_stats()}")
    print(f"\n高频词 TOP 20:")
    for i, item in enumerate(result[:20], 1):
        print(f"  {i:2d}. {item['word']:<10s} {item['count']:>4d} 次 ({item['ratio']:.1f}%)")
