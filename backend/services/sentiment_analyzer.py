"""
弹幕情感分析服务
使用词典 + 规则 + snownlp 三层判断，针对B站直播弹幕语境优化
"""
import re
import os
import logging
import threading
from typing import List, Dict, Tuple

logger = logging.getLogger(__name__)

# ─────────────── BosonNLP 情感词典（通用网络用语）───────────────
# 格式: word -> score（正分=正面，负分=负面，范围约 -9 ~ +9）
# 下载: https://raw.githubusercontent.com/flingjie/words_image/master/sentiment/BosonNLP_sentiment_score.txt
_BOSON_DICT: Dict[str, float] = {}
_BOSON_LOADED = False
_boson_lock = threading.Lock()


def _load_boson_dict() -> Dict[str, float]:
    """延迟加载 BosonNLP 词典（线程安全）"""
    global _BOSON_DICT, _BOSON_LOADED
    if _BOSON_LOADED:
        return _BOSON_DICT

    with _boson_lock:
        if _BOSON_LOADED:
            return _BOSON_DICT

        dict_path = os.path.join(os.path.dirname(__file__), '..', 'dicts', 'boson_sentiment.txt')
        temp_dict: Dict[str, float] = {}

        if os.path.exists(dict_path):
            try:
                with open(dict_path, 'r', encoding='utf-8') as f:
                    for line in f:
                        line = line.strip()
                        if not line or ' ' not in line:
                            continue
                        parts = line.rsplit(' ', 1)
                        if len(parts) == 2:
                            word, score = parts[0].strip(), parts[1].strip()
                            try:
                                temp_dict[word] = float(score)
                            except ValueError:
                                pass
                logger.info(f'BosonNLP 词典加载成功，共 {len(temp_dict)} 条词条')
            except Exception as e:
                logger.warning(f'BosonNLP 词典加载失败: {e}')
        else:
            logger.info('BosonNLP 词典文件不存在，跳过加载（请下载 boson_sentiment.txt 到 backend/dicts/）')

        _BOSON_DICT = temp_dict
        _BOSON_LOADED = True
        return _BOSON_DICT

# 延迟导入 snownlp（首次使用时初始化，不拖慢启动）
_snownlp = None


def _get_snownlp():
    """延迟加载 snownlp，避免启动时耗时"""
    global _snownlp
    if _snownlp is None:
        try:
            from snownlp import SnowNLP
            _snownlp = SnowNLP
            logger.info('SnowNLP 模型加载成功')
        except ImportError:
            logger.warning('snownlp 未安装，情感分析将不可用。请运行: pip install snownlp')
            return None
    return _snownlp


# ─────────────── B站弹幕情感词典 ───────────────
#
# 情感强度分级：
#   强正面 (0.95): 狂热粉丝用语、超级感叹
#   中正面 (0.80): 明确正面评价
#   弱正面 (0.65): 轻微正面、调侃式正面
#   中负面 (0.35): 明确负面评价
#   强负面 (0.20): 强烈厌恶
#
# 注：弹幕中大量"哈哈哈"和"666"属于气氛正向，不一定是内容正面

# ── 强正面词 ──
STRONG_POSITIVE = {
    'yyds', 'yydq', '永远滴神', '永远的神', '封神', '封神之作',
    '绝绝子', '绝了绝了', '天花板', '宇宙级', '世界级',
    '太秀了', '太牛了', '太强了', '太顶了', '太赞了',
    '爆哭', '暴风哭泣', '哭死', '泪目', '哭死啦', '哭了',
    '感动到哭', '感动哭', '破防了', '破大防',
    '爷青回', '爷青结', '爷青', '爷的青春回来了',
    '磕到了', '磕死', '上头', '太上头了',
    '无敌', '无敌了', '逆天', '离谱', '炸裂', '炸裂了',
    '顶级', '天花板级', '神中神', '顶级中顶级',
    '救命', '救命啊', '救命救命', '我靠', '我擦', '卧槽',
    '笑死', '笑死我', '笑死我了', '笑喷', '笑喷了',
    '笑到肚子疼', '笑到头掉', '笑到抽筋',
    '笑拉了', '笑麻了', '绷不住了', '蚌埠住了',
    '好可爱', '太可爱了', '超可爱', '可爱死了',
    '好帅', '太帅了', '超帅', '帅爆', '帅死了',
    '好美', '太美了', '超美', '美爆', '美死了',
    '好甜', '太甜了', '超甜', '甜死了', '甜死了',
    '燃', '太燃了', '超燃', '燃爆', '热血',
    '治愈', '太治愈了', '好暖', '暖到', '暖心',
    '冲冲冲', '冲就完了', '奥利给', '芜湖', '芜湖起飞',
    '优秀', '太优秀了', '神人', '神仙', '下凡',
    'nb', 'NB', '牛b', '牛B', '牛批', '牛逼', '牛哇', '牛牛牛',
    '厉害厉害', '厉害呀', '强强强', '顶顶顶',
    '666', '6666', '66666', '老铁666', '扎心了老铁',
}

# ── 中正面词 ──
MEDIUM_POSITIVE = {
    '厉害', '好厉害', '挺厉害', '真厉害',
    '支持', '支持一下', '支持主播', '力挺',
    '喜欢', '喜欢喜欢', '太喜欢了', '超喜欢',
    '可爱', '好可爱', '挺可爱的',
    '帅', '真帅', '挺帅',
    '美', '真美', '漂亮', '真漂亮',
    '棒', '好棒', '太棒了', '超棒',
    '赞', '很赞', '太赞', '点赞', '赞赞',
    '好', '很好', '真好', '挺好的', '还不错',
    '可以', '可以的', '还可以', '还不错',
    '期待', '很期待', '好期待', '超期待', '期待中',
    '搞笑', '太搞笑了', '超搞笑', '好笑', '好逗',
    '有趣', '太有趣了', '有意思',
    '舒服', '太舒服了', '舒坦', '爽', '太爽了',
    '燃', '好燃', '热血',
    '加油', '加加油', '加油加油', '冲冲', '冲鸭',
    '顶', '顶一下', '顶起来',
    '哈哈哈', '哈哈哈哈哈', '哈哈哈哈哈哈', '笑死我', '233', '2333',
    '23333', '233333', '红红火火恍恍惚惚',
    '优秀', '出色', '精彩', '精彩啊',
    '顶呱呱', '呱呱', '棒棒哒', '棒棒的',
    '稳', '稳住了', '太稳了', '稳如老狗',
    '干得漂亮', '漂亮', '漂亮啊',
    '爱了', '爱了爱了', '爱了爱了',
    '太可了', '可', '可可', '可以可以',
    '服了', '服了服了',  # "服了"在弹幕中常用于表达惊叹佩服，非负面
    '笑纳了', '收下', '收下了',
    '打call', '为爱发电', '疯狂打call',
    '无敌可爱', '超甜', '好顶',
    '太顶', '太顶了', '好顶啊',
    '血赚', '赚麻了', '赢麻了', '赢麻',
    '赢', '赢了', '太赢了',
    '舒服', '太舒服', '酥了', '酥麻',
}

# ── 弱正面 / 气氛词（已移除非中性词汇，由中性词典接管）──
WEAK_POSITIVE = {
    '哦', '看看', '瞅瞅', '瞄瞄',
    '已阅', '好嘞', '了解', '晓得',
    '摸鱼', '摸个鱼',
}

# ── 否定+负面=正面 的有效组合 ──
NEGATION_REVERSAL = {
    '不无聊', '不无聊啊', '不无聊吧',
    '没毛病', '没毛病啊', '没毛病吧',
    '不尴尬', '不尴尬啊',
    '不难受', '不难受啊',
    '不错', '不错啊', '还不错', '还不错啊',
    '不差', '不差啊',
    '不垃圾', '不拉胯',
    '还可以', '还可以啊',
    '不失望', '不失望啊',
    '不得不', '不得不服', '不得不承认',
    '没话说', '没得说', '没得黑',
}

# ── 否定词（用于其他检测，不做全局反转） ──
NEGATION_WORDS = {
    '不', '没', '无', '非', '别', '莫', '休',
}

# ── 负面词 ──
NEGATIVE = {
    # 明确负面
    '垃圾', '垃圾东西', '屑', '屑主播',
    '烂', '烂透了', '太烂', '辣鸡', '辣姬',
    '难看', '丑', '丑死', '丑拒', '丑爆',
    '无聊', '太无聊了', '无聊死了', '无聊到爆',
    '尴尬', '太尴尬了', '尬', '尬住',
    '退钱', '退款', '要退款',
    '恶心', '恶心人', '恶心死了', '令人作呕',
    '下头', '下头了', '下头死',
    '拉胯', '太拉了', '拉了', '拉垮',
    '差', '太差', '太差了', '差劲', '差评',
    '无语', '太无语了', '无语了', '无大语',
    '麻了', '麻了麻了', '人麻了', '我麻了',
    '寄了', '寄', '要寄', '寄中寄',
    '自闭', '自闭了', '自闭ing',
    '破防', '破防了', '被破防', '破防ing',
    '服了', '真服了', '服了你了',  # 表达不满时的"服了"
    '滚', '滚粗', '爬', '爬走', '滚出',
    '吐了', '想吐', 'yue', 'yue了',
    '心塞', '难受', '扎心', '扎心了', '扎心啊',
    '失望', '太失望了', '略失望', '失望透顶',
    '差劲', '太差劲', '废', '废了', '废物',
    '没意思', '没劲', '无趣', '没看点',
    '低俗', '恶俗', '辣眼睛', '辣眼睛啊',
    '啥玩意', '什么东西', '什么玩意', '什么玩意这是',
    '整烂活', '烂活', '整活失败', '尬活',
    '崩了', '崩了崩了', '人设崩了', '心态崩了',
    '翻车', '翻车了', '大翻车', '翻大车',
    '塌房', '塌了', '房子塌了', '房塌',
    '丢人', '丢人现眼', '丢脸',
    '下播', '下播了', '要下播', '快下播',
    '溜', '溜了溜了', '撤', '撤了撤了',
    '小丑', '小丑竟是我自己', '小丑皇',
    '收收味', '收收味吧',
    '节奏', '带节奏', '节奏狗', '别带节奏',
    '魔怔', '魔怔人', '太魔怔',
    '抽象', '太抽象了',
    '傻', '傻逼', '傻b', 'sha', 'SB', 'sb',
    '笨', '蠢', '蠢货', '智障',
    '喷', '开喷', '开喷了', '别喷',
    '封号', '永封', '夹了', '被夹',
}

# ── 颜文字 / 颜表情 ──
# 开心系
KAOMAFACE_POSITIVE = {
    'w', 'www', 'wwwww', 'wwwwww',  # 日语"笑"的缩写，=哈哈哈
    'xswl', 'XSWL',  # 笑死我了
    '233', '2333', '23333',  # 开心
    '2333333',
    'hhhh', 'hhhhh',  # 哈哈哈
    'lol', 'LOL',  # laugh out loud
    'lmao', 'LMAO',  # 笑死
    '草', '草草', '草草草', '草草草草',  # "操"的谐音，开心/卧槽
    '233333',
}
# 难过系（负面）
KAOMAFACE_NEGATIVE = {
    'sad', 'Sad', 'SAD',
    '555', '5555', '55555',  # 呜呜呜（哭）
    'QAQ', 'qaq', 'TAT', 'tat',
    'RIP', 'rip',
    '大哭', '大哭特哭',
    '呜呜', '呜呜呜', '呜呜呜呜',
}

# ── 谐音梗 ──
HOMOPHONE_SLANG = {
    # 正面谐音
    '集美': 0.80,   # 姐妹，姐妹情
    '绝绝子': 0.95,
    '夺笋': 0.75,   # 多损啊（吐槽但带喜感）
    '干饭': 0.70,   # 吃饭，正面
    'emo': 0.45,   # 情绪不好，略微负面
    'emo了': 0.40,  # 情绪不好了
    '芭比Q': 0.50,  # barbecue，完了/炸了
    '芜湖': 0.85,
    '针不戳': 0.80,  # 真不错
    '拴Q': 0.60,    # thank you，网络感谢语
    '泰裤辣': 0.90,  # 太酷啦
    '老六': 0.60,   # 略带调侃的中性
    '完蛋': 0.30,   # 完了，负面
    '寄了': 0.25,   # 凉了，负面
    '润': 0.50,     # run，跑路，中性
    '摸鱼': 0.65,   # 轻松愉快
    '摆烂': 0.45,   # 负面但带调侃
    '躺平': 0.55,   # 轻微正面（轻松）
    '内卷': 0.45,   # 负面
    '卷王': 0.65,   # 褒义为主
    '社死': 0.25,   # 尴尬到死
    '社恐': 0.40,   # 略微负面
    '破防': 0.25,   # 负面（被伤害了）
    '芭比Q了': 0.30,  # 完了完了
    '麻了': 0.35,
    '我不好': 0.25,
    '我太难了': 0.25,
    '针不戳啊': 0.85,
    '太卷了': 0.40,
    '栓Q': 0.60,
    'yyds': 0.95,
    'yydq': 0.90,
    'xswl': 0.75,
    'xdm': 0.60,   # 兄弟们
    'nbcs': 0.50,  # nobody cares
    'srds': 0.50,  # 虽然但是
    'gkd': 0.70,   # 搞快点
    'doge': 0.70,  # 狗狗表情，开心
    'awsl': 0.85,  # 啊我死了（极度喜欢）
    'kswl': 0.85,  # 磕死了（CP太好嗑）
    '共发了': 0.70,  # 为爱发电
    'awsl': 0.85,
    'kswl': 0.85,
    'zqsg': 0.60,  # 真情实感
    'blx': 0.30,   # 玻璃心
    'nsdd': 0.50,  # 你说得对
    'yyzy': 0.50,  # 阴阳怪气
    'yygq': 0.40,  # 阴阳怪气
    'cpdd': 0.65,  # 处朋友吗
    'cdx': 0.50,   # 处对象
    'u1s1': 0.55,  # 有一说一
    'wdnmd': 0.55,  # 我带你们打（游戏梗）
    'woc': 0.80,   # 我操（惊叹，正面）
    'wc': 0.75,    # 我操（惊叹）
    'ywq': 0.60,   # 永远支持
}

_emoji_pattern = re.compile(
    r'\[' r'[^\]]+' r'\]|'
    '[\U0001F600-\U0001F64F]|'
    '[\U0001F300-\U0001F5FF]|'
    '[\U0001F680-\U0001F6FF]|'
    '[\U0001F1E0-\U0001F1FF]|'
    '[\U00002702-\U000027B0]|'
    '[\U000024C2-\U000024FE]|'
    '[\U0001F100-\U0001F1FF]|'
    '[\U0001F210-\U0001F23B]|'
    '[\U0001F240-\U0001F248]|'
    '[\U0001F250-\U0001F251]', re.UNICODE)

_bracket_emoji_pattern = re.compile(r'\[[^\]]+\]')


class SentimentAnalyzer:
    """
    B站弹幕情感分析器

    采用词典 + 规则 + snownlp 三层判断：
    1. 颜文字/谐音梗检测（最高优先级）
    2. 词典快速匹配（强度分级）
    3. 否定词检测（情感反转）
    4. SnowNLP 情感值（兜底，阈值已针对弹幕语境调整）

    分数语义（0~1，越接近1越正面）：
    - >= 0.65  → 正面
    - <= 0.38  → 负面
    - 中间     → 中性
    """

    THRESHOLD_POS = 0.60
    THRESHOLD_NEG = 0.38

    def __init__(self):
        self.SnowNLP = _get_snownlp()

    def _clean_text(self, text: str) -> str:
        """清洗弹幕文本"""
        if not text or not isinstance(text, str):
            return ''
        text = _emoji_pattern.sub('', text)
        text = re.sub(r'http[s]?://\S+', '', text)
        text = re.sub(r'@[\w]+', '', text)
        text = re.sub(r'#\w+', '', text)
        return text.strip()

    def _check_kaomaface(self, text: str) -> Tuple[int, float]:
        """
        检测颜文字/网络用语，返回 (方向: 1/-1/0, 分数)
        """
        t = text.lower()
        # 开心系颜文字
        for kw in ['www', 'wwww', 'wwwww', '233', '2333', '23333',
                   'hhhh', 'hhhhh', 'lol', 'lmao', '草', '草草', '草草草',
                   'xswl', '233333']:
            if kw in t:
                return 1, 0.80
        # 难过系颜文字
        for kw in ['sad', '555', '5555', '55555', 'qaq', 'tat',
                   '呜呜', 'RIP', 'rip']:
            if kw in t:
                return -1, 0.28
        return 0, 0.5

    def _check_homophone(self, text: str) -> Tuple[int, float]:
        """
        检测谐音梗/网络缩写，返回 (方向: 1/-1/0, 分数)
        """
        t = text.lower()
        # 正面谐音
        positive_homo = {
            'yyds': 0.95, 'yydq': 0.90, 'xswl': 0.75, 'gkd': 0.70,
            'doge': 0.70, 'awsl': 0.88, 'kswl': 0.88, '针不戳': 0.82,
            '芜湖': 0.85, '泰裤辣': 0.90, '栓q': 0.62, '栓Q': 0.62,
            'cdx': 0.55, 'cpdd': 0.65, 'u1s1': 0.55, '共发了': 0.70,
            'zqsg': 0.60, '老六': 0.60, '摸鱼': 0.65, '干饭': 0.70,
            '集美': 0.80, '夺笋': 0.72, 'nb': 0.75, 'NB': 0.75,
            'woc': 0.82, 'wc': 0.78,
        }
        # 负面谐音
        negative_homo = {
            'emo': 0.40, 'emo了': 0.35, '完蛋': 0.28,
            '寄了': 0.22, '芭比q了': 0.28, '芭比Q了': 0.28,
            '社死': 0.25, '麻了': 0.32, '太卷了': 0.38,
            '摆烂': 0.42, '内卷': 0.40, '我不好': 0.25,
            '我太难了': 0.22, 'blx': 0.28,
        }
        for kw, score in positive_homo.items():
            if kw in t:
                return 1, score
        for kw, score in negative_homo.items():
            if kw in t:
                return -1, score
        return 0, 0.5

    def _check_dict(self, text: str) -> Tuple[int, float]:
        """
        词典检查，按优先级返回第一个匹配（短路优化：命中即返回）
        """
        # 否定+负面=正面 的有效组合（必须在独立负面词检测之前）
        if any(p in text for p in NEGATION_REVERSAL):
            return 1, 0.82
        # 强正面（按常见程度排序）
        if any(w in text for w in STRONG_POSITIVE):
            return 1, 0.95
        # 中性词（弹幕中大量功能性短句，单独检测避免误判为正面）
        if any(w in text for w in {
            '好的', '好的好的', '收到', '打卡', '签到', '嗯嗯', '嗯', '嗯嗯嗯',
            '来了', '到了', '来了来了', '我来了',
            '路过', '飘过', '随便看看', '加油', '报个到',
            '1111', '看到了', '等等', '等一下', '等会', '等一下下',
            '请问', '怎么进', '到哪了', '几点开始', '今天吃什么',
            '主播在吗', '有人吗', '看下进度',
            '这是啥', '这是怎么回事', '什么东西', '啥情况',
            '啊', '哈', '呃',
            'ok', 'OK', 'okk', '好', '行',
            'srds', 'u1s1', '有一说一', '虽然但是',
            '确实', '确实如此', '好像', '大概', '也许吧',
            '还行', '还行吧', '一般', '一般般', '就那样',
            '随便', '随意', '无所谓', '都行',
        }):
            return 0, 0.999   # 特殊值：中性词已命中，不再走 BosonNLP
        # 中正面
        if any(w in text for w in MEDIUM_POSITIVE):
            return 1, 0.80
        # 弱正面
        if any(w in text for w in WEAK_POSITIVE):
            return 1, 0.60
        # 负面
        if any(w in text for w in NEGATIVE):
            return -1, 0.25
        return 0, 0.5

    def _check_boson(self, text: str) -> Tuple[int, float]:
        """
        BosonNLP 词典检测
        BosonNLP 分数范围约 -9 ~ +9，映射到 0~1
        """
        boson = _load_boson_dict()
        if not boson:
            return 0, 0.5

        t = text
        most_positive = 0.0
        most_negative = 0.0

        for word, raw_score in boson.items():
            if word in t:
                if raw_score > 0:
                    most_positive = max(most_positive, raw_score)
                else:
                    most_negative = min(most_negative, raw_score)

        if most_positive == 0.0 and most_negative == 0.0:
            return 0, 0.5

        # 取绝对值最大的那个作为最终分数
        if abs(most_positive) >= abs(most_negative):
            final_score = most_positive
        else:
            final_score = most_negative

        # 映射到 0~1：BosonNLP [-9, +9] → [0, 1]
        mapped = (final_score + 9) / 18
        mapped = max(0.0, min(1.0, mapped))
        direction = 1 if final_score > 0 else -1
        return direction, round(mapped, 4)

    def _classify(self, score: float) -> str:
        if score >= self.THRESHOLD_POS:
            return 'positive'
        elif score <= self.THRESHOLD_NEG:
            return 'negative'
        return 'neutral'

    def _adjust_by_length(self, text: str, score: float, direction: int) -> float:
        """
        根据弹幕长度微调分数（仅对中性词有效，避免短负面词被误判为正面）
        direction: 1=正面, -1=负面, 0=中性
        """
        length = len(text)
        if direction != 0:
            return score
        if length <= 3:
            return score * 0.8 + 0.1
        if length >= 60:
            return score * 0.85 + 0.075
        return score

    def analyze(self, text: str) -> Dict:
        """
        分析单条弹幕的情感

        Returns:
            {
                'label': 'positive' | 'neutral' | 'negative',
                'score': 0.0~1.0,  # 越接近1越正面
                'method': 'fast_dict' | 'boson_dict' | 'snownlp' | 'emoticon'
            }
        """
        cleaned = self._clean_text(text)
        if not cleaned:
            return {'label': 'neutral', 'score': 0.5, 'method': 'fast_dict'}

        # 第一层：颜文字检测
        kf_dir, kf_score = self._check_kaomaface(cleaned)
        if kf_dir != 0:
            return {
                'label': 'positive' if kf_dir == 1 else 'negative',
                'score': kf_score,
                'method': 'emoticon'
            }

        # 第二层：谐音梗检测
        hm_dir, hm_score = self._check_homophone(cleaned)
        if hm_dir != 0:
            return {
                'label': 'positive' if hm_dir == 1 else 'negative',
                'score': hm_score,
                'method': 'slang'
            }

        # 第三层：词典检测（站内专用词典）
        dict_dir, dict_score = self._check_dict(cleaned)
        if dict_dir != 0:
            return {
                'label': 'positive' if dict_dir == 1 else 'negative',
                'score': self._adjust_by_length(cleaned, dict_score, dict_dir),
                'method': 'fast_dict'
            }
        # 中性词已命中（0.999 标记），直接返回中性，不再走 BosonNLP
        if dict_score == 0.999:
            return {
                'label': 'neutral',
                'score': 0.50,
                'method': 'fast_dict'
            }
        # 词典无命中，继续 BosonNLP 层

        # 第四层：BosonNLP 词典（通用网络用语，词量更大）
        boson_dir, boson_score = self._check_boson(cleaned)
        if boson_dir != 0:
            return {
                'label': 'positive' if boson_dir == 1 else 'negative',
                'score': self._adjust_by_length(cleaned, boson_score, boson_dir),
                'method': 'boson_dict'
            }

        # 第五层：SnowNLP（兜底，硬超时 5 秒防止卡死）
        if self.SnowNLP is None:
            return {'label': 'neutral', 'score': 0.5, 'method': 'unavailable'}

        snownlp_result = [0.5]
        snownlp_done = [False]

        def _snownlp_call():
            try:
                s = self.SnowNLP(cleaned)
                snownlp_result[0] = float(s.sentiments)
            except Exception:
                snownlp_result[0] = 0.5
            snownlp_done[0] = True

        t = threading.Thread(target=_snownlp_call, daemon=True)
        t.start()
        t.join(timeout=5)  # 硬超时 5 秒，超时直接返回中性分
        if not snownlp_done[0]:
            return {'label': 'neutral', 'score': 0.5, 'method': 'timeout'}
        raw = snownlp_result[0]

        # SnowNLP 原始阈值偏向正面（商品评论语料偏正面），
        # 弹幕更中性，适当向中性压缩
        # 原始 0.5 → 保持 0.5，原始 0.9 → 压到 0.75，原始 0.1 → 压到 0.30
        if raw >= 0.5:
            score = 0.5 + (raw - 0.5) * 0.55
        else:
            score = 0.5 - (0.5 - raw) * 0.55

        return {
            'label': self._classify(score),
            'score': self._adjust_by_length(cleaned, round(score, 4), 0),
            'method': 'snownlp'
        }

    def batch_analyze(self, texts: List[str], limit: int = 0) -> List[Dict]:
        """
        批量分析弹幕列表
        - limit > 0: 仅分析前 limit 条（防止超时）
        - limit = 0: 分析全部（默认行为）
        """
        if limit > 0:
            texts = texts[:limit]
        results = []
        for i, text in enumerate(texts):
            result = self.analyze(text)
            result['index'] = i
            results.append(result)
            if (i + 1) % 500 == 0:
                logger.debug(f'情感分析进度: {i + 1}/{len(texts)}')
        return results


class SentimentAggregator:
    """
    情感聚合器：基于批量分析结果计算统计分布和趋势
    """

    def __init__(self, analysis_results: List[Dict]):
        self.results = analysis_results

    def get_distribution(self) -> Dict:
        """情感分布统计"""
        total = len(self.results)
        if total == 0:
            return {
                'total': 0,
                'positive': {'count': 0, 'percentage': 0},
                'neutral': {'count': 0, 'percentage': 0},
                'negative': {'count': 0, 'percentage': 0},
                'avg_score': 0,
            }

        counts = {'positive': 0, 'neutral': 0, 'negative': 0}
        total_score = 0

        for r in self.results:
            label = r['label']
            if label in counts:
                counts[label] += 1
            total_score += r['score']

        return {
            'total': total,
            'positive': {
                'count': counts['positive'],
                'percentage': round(counts['positive'] / total * 100, 2),
            },
            'neutral': {
                'count': counts['neutral'],
                'percentage': round(counts['neutral'] / total * 100, 2),
            },
            'negative': {
                'count': counts['negative'],
                'percentage': round(counts['negative'] / total * 100, 2),
            },
            'avg_score': round(total_score / total, 4),
        }

    def get_sample_examples(self, top_n: int = 5) -> Dict:
        """获取各情感类别的典型弹幕样例"""
        by_label = {'positive': [], 'neutral': [], 'negative': []}
        for r in self.results:
            label = r['label']
            if label in by_label and len(by_label[label]) < top_n:
                by_label[label].append({
                    'text': r.get('text', ''),
                    'score': r['score'],
                    'method': r['method']
                })
        return by_label


# ─────────────── 便捷函数 ───────────────

_analyzer = None


def get_analyzer() -> SentimentAnalyzer:
    """获取全局情感分析器单例"""
    global _analyzer
    if _analyzer is None:
        _analyzer = SentimentAnalyzer()
    return _analyzer


def analyze_text(text: str) -> Dict:
    """便捷函数：分析单条弹幕"""
    return get_analyzer().analyze(text)


def batch_analyze_texts(texts: List[str]) -> List[Dict]:
    """便捷函数：批量分析弹幕"""
    return get_analyzer().batch_analyze(texts)


# ─────────────── 测试代码 ───────────────

if __name__ == '__main__':
    import logging
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s')

    test_danmu = [
        # ── 强正面 ──
        '这波操作太秀了！',
        '太牛了YYDS',
        '爷青回',
        '笑死我了我',
        '破防了呜呜呜',
        '封神了封神了',
        '芜湖起飞',
        'nb!',
        '牛批啊',
        'awsl',
        'kswl',
        '针不戳啊',
        '泰裤辣',
        '草草草草草',
        'xswl',
        '233333',
        '666666',
        '冲冲冲',
        # ── 中正面 ──
        '主播真厉害',
        '支持一下',
        '喜欢喜欢',
        '太可爱了',
        '好帅啊',
        '好甜',
        '加油加油',
        '期待下一期',
        '哈哈哈',
        '233',
        '来看看',
        '到了到了',
        '干饭去',
        '摸鱼中',
        'gkd！',
        '集美们冲',
        '栓Q了',
        # ── 负面 ──
        '什么垃圾操作',
        '无聊死了',
        '难看死了',
        '尴尬到抠脚',
        '太拉了',
        '下头了',
        '自闭了',
        'emo了',
        '寄了寄了',
        '芭比Q了',
        '麻了麻了',
        '社死现场',
        '翻车了',
        '塌房了',
        '服了服了',
        '无语子',
        # ── 否定反转（应判正面） ──
        '没毛病啊',
        '不无聊啊',
        '不得不服',
        '没话说',
        # ── 中性 / 短弹幕 ──
        '看看',
        '好的',
        'ok',
        '嗯嗯',
        '来了',
        '路过',
        '打卡',
        '这是什么操作',
        '还行吧',
        'u1s1',
        'srds',
        # ── 容易误判的边界 ──
        '毒女x，请多多关照',
        '感谢来自外国的馈赠',
        '明星星9',
        '原来3气是能跟后反进的吗',
        '看到没有走丢包的',
        'OK我去看看',
    ]

    analyzer = get_analyzer()
    print("=" * 60)
    print(f"弹幕情感分析测试（共 {len(test_danmu)} 条）")
    print("=" * 60)

    results = analyzer.batch_analyze(test_danmu)

    counts = {'positive': 0, 'neutral': 0, 'negative': 0}
    for danmu, r in zip(test_danmu, results):
        counts[r['label']] += 1
        icon = {'positive': '😀', 'neutral': '😐', 'negative': '😟'}[r['label']]
        print(f"  {icon} [{r['label']:8s}] ({r['score']:.3f}, {r['method']:10s}) {danmu}")

    agg = SentimentAggregator(results)
    dist = agg.get_distribution()

    print(f"\n分布统计:")
    print(f"  正面: {dist['positive']['count']} 条 ({dist['positive']['percentage']}%)")
    print(f"  中性: {dist['neutral']['count']} 条 ({dist['neutral']['percentage']}%)")
    print(f"  负面: {dist['negative']['count']} 条 ({dist['negative']['percentage']}%)")
    print(f"  平均情感得分: {dist['avg_score']:.4f}")
