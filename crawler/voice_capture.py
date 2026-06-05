"""
语音采集与 ASR 转写模块

从 B站直播间获取音频流，通过 yt-dlp + FFmpeg 管道提取音频，
使用 faster-whisper 进行语音转写，结果持久化到 voice_transcripts 表。
"""
import os
import sys
import time
import queue
import tempfile
import threading
import subprocess
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

logger = logging.getLogger(__name__)

# 尝试导入 faster-whisper，未安装时提供优雅降级
try:
    from faster_whisper import WhisperModel
    WHISPER_AVAILABLE = True
except ImportError:
    WHISPER_AVAILABLE = False
    logger.warning('faster-whisper 未安装，ASR 转写功能将不可用')

from backend.models.voice_transcript import VoiceTranscriptModel

# 临时音频存储目录
TEMP_AUDIO_DIR = os.path.join(tempfile.gettempdir(), 'bilibili_voice')
os.makedirs(TEMP_AUDIO_DIR, exist_ok=True)

# 默认配置
DEFAULT_WHISPER_MODEL = 'small'
TRANSCRIBE_WORKERS = 2
SEGMENT_DURATION = 30      # 每段音频时长（秒）
STREAM_TIMEOUT = 15        # 流超时（秒）

# FFmpeg essentials 路径
FFMPEG_PATH = os.path.join(tempfile.gettempdir(), 'ffmpeg-bin', 'ffmpeg-8.1.1-essentials_build', 'bin', 'ffmpeg.exe')
if not os.path.exists(FFMPEG_PATH):
    FFMPEG_PATH = 'ffmpeg'

# B站直播间 URL 模板
def _room_url(room_id: int) -> str:
    return f'https://live.bilibili.com/{room_id}'


class VoiceCapture:
    """
    语音采集器。

    工作流程：
    1. yt-dlp 获取直播间真实流地址（绕过 CDN 403）
    2. yt-dlp → FFmpeg 管道持续截取音频片段（每 30 秒一段）
    3. Whisper 转写线程池对片段进行 ASR 转写
    4. 转写结果写入 voice_transcripts 表
    """

    def __init__(self, session_id: int, room_id: int,
                 whisper_model: str = DEFAULT_WHISPER_MODEL,
                 segment_duration: int = SEGMENT_DURATION):
        self.session_id = session_id
        self.room_id = room_id
        self.whisper_model = whisper_model
        self.segment_duration = segment_duration

        self._running = False
        self._ffmpeg_thread: Optional[threading.Thread] = None
        self._executor: Optional[ThreadPoolExecutor] = None
        self._audio_queue: queue.Queue = queue.Queue()
        self._session_start_time: Optional[datetime] = None

        self._whisper_model_instance = None
        self._model_lock = threading.Lock()

    def _check_ytdlp(self) -> bool:
        """检查 yt-dlp 是否可用"""
        try:
            subprocess.run(
                [sys.executable, '-m', 'yt_dlp', '--version'],
                capture_output=True, timeout=5
            )
            return True
        except Exception:
            return False

    def _get_ytdlp_stream_url(self) -> Optional[str]:
        """用 yt-dlp 获取直播间 FLV 流地址（绕过 CDN 403）"""
        try:
            result = subprocess.run(
                [
                    sys.executable, '-m', 'yt_dlp',
                    '--get-url',
                    '--no-warnings',
                    '--format', 'flv',
                    _room_url(self.room_id),
                ],
                capture_output=True, text=True,
                timeout=30,
            )
            if result.returncode == 0 and result.stdout.strip():
                url = result.stdout.strip().split('\n')[0]
                logger.info(f'[VoiceCapture] yt-dlp 获取流地址成功: {url[:80]}...')
                return url
            else:
                err = result.stderr.strip() or result.stdout.strip()
                logger.warning(f'[VoiceCapture] yt-dlp 获取流地址失败 (rc={result.returncode}): {err[:200]}')
                return None
        except subprocess.TimeoutExpired:
            logger.warning('[VoiceCapture] yt-dlp 获取流地址超时')
            return None
        except Exception as e:
            logger.error(f'[VoiceCapture] yt-dlp 调用异常: {e}')
            return None

    def _get_whisper_model(self):
        """懒加载 Whisper 模型（线程安全）"""
        if not WHISPER_AVAILABLE:
            return None
        if self._whisper_model_instance is None:
            with self._model_lock:
                if self._whisper_model_instance is None:
                    logger.info(f'[VoiceCapture] 加载 Whisper 模型: {self.whisper_model}')
                    self._whisper_model_instance = WhisperModel(
                        self.whisper_model,
                        device='cpu',
                        compute_type='int8',
                    )
        return self._whisper_model_instance

    def _transcribe_segment(self, audio_path: str,
                            start_time: datetime,
                            end_time: datetime) -> Optional[dict]:
        """
        对单个音频片段进行转写。

        Args:
            audio_path: 音频文件路径
            start_time: 片段开始时间
            end_time: 片段结束时间

        Returns:
            转写结果字典，未转写时返回 None
        """
        model = self._get_whisper_model()
        if model is None:
            return None

        try:
            segments, info = model.transcribe(
                audio_path,
                language='zh',
                vad_filter=True,
                vad_parameters=dict(min_silence_duration_ms=500),
            )

            transcript_parts = []
            total_confidence = 0.0
            segment_count = 0

            for seg in segments:
                transcript_parts.append(seg.text.strip())
                total_confidence += _seg_probability(seg)
                segment_count += 1

            transcript_text = ' '.join(transcript_parts)
            if not transcript_text.strip():
                return None

            duration_ms = int((end_time - start_time).total_seconds() * 1000)
            word_count = len(transcript_text.replace(' ', ''))
            wpm = (word_count / (duration_ms / 60000)) if duration_ms > 0 else 0.0
            confidence = total_confidence / segment_count if segment_count > 0 else 0.0

            return {
                'session_id': self.session_id,
                'room_id': self.room_id,
                'start_time': start_time,
                'end_time': end_time,
                'duration_ms': duration_ms,
                'transcript_text': transcript_text,
                'language': info.language if hasattr(info, 'language') else 'zh',
                'confidence': round(confidence, 3),
                'word_count': word_count,
                'wpm': round(wpm, 1),
            }
        except Exception as e:
            logger.error(f'[VoiceCapture] 转写失败: {e}')
            return None

    def _ffmpeg_extract_loop(self):
        """FFmpeg 直接读 URL 音频提取线程"""
        retry_count = 0
        max_retries = 5
        base_delay = 10
        stream_url = None

        while self._running:
            # 获取流地址
            if stream_url is None:
                stream_url = self._get_ytdlp_stream_url()
                if stream_url is None:
                    if retry_count >= max_retries:
                        logger.warning('[VoiceCapture] 无法获取推流地址，停止采集')
                        break
                    delay = min(base_delay + retry_count * 5, 120)
                    logger.info(f'[VoiceCapture] {delay}秒后重试获取推流地址...')
                    time.sleep(delay)
                    retry_count += 1
                    continue

                retry_count = 0
                self._session_start_time = datetime.now()
                logger.info(f'[VoiceCapture] 已获取推流地址，开始提取音频')

            segment_index = 0

            while self._running:
                segment_index += 1
                segment_start = datetime.now()
                output_path = os.path.join(
                    TEMP_AUDIO_DIR,
                    f'session_{self.session_id}_room_{self.room_id}_seg_{segment_index}.wav'
                )

                # FFmpeg 直接从 URL 读取（yt-dlp 获取的 URL 已包含认证信息）
                ffmpeg_cmd = [
                    FFMPEG_PATH,
                    '-reconnect', '1',
                    '-reconnect_streamed', '1',
                    '-reconnect_delay_max', '5',
                    '-i', stream_url,
                    '-t', str(self.segment_duration),
                    '-ar', '16000',
                    '-ac', '1',
                    '-acodec', 'pcm_s16le',
                    '-f', 'wav',
                    '-y',
                    output_path,
                ]

                log_file = os.path.join(TEMP_AUDIO_DIR, f'ffmpeg_seg_{segment_index}.log')
                returncode = -1
                try:
                    with open(log_file, 'w') as lf:
                        proc = subprocess.Popen(
                            ffmpeg_cmd,
                            stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL,
                            stderr=lf,
                        )
                        returncode = proc.wait(timeout=self.segment_duration + STREAM_TIMEOUT)
                    try:
                        with open(log_file, 'r', encoding='utf-8', errors='replace') as lf:
                            log_text = lf.read()[-500:]
                        if returncode != 0:
                            logger.warning(f'[VoiceCapture] 片段 {segment_index} FFmpeg 失败 (退出码={returncode}): {log_text}')
                    except Exception:
                        pass
                except subprocess.TimeoutExpired:
                    logger.warning(f'[VoiceCapture] 片段 {segment_index} FFmpeg 超时，跳过')
                    try:
                        os.remove(output_path)
                    except OSError:
                        pass
                    try:
                        os.remove(log_file)
                    except OSError:
                        pass
                    time.sleep(2)
                    break  # 流断了，重新获取地址
                except Exception as e:
                    logger.error(f'[VoiceCapture] 片段 {segment_index} 提取异常: {e}')
                    try:
                        os.remove(log_file)
                    except OSError:
                        pass
                    time.sleep(2)
                    break  # 流断了，重新获取地址

                # 检查输出文件有效性
                if not os.path.exists(output_path) or os.path.getsize(output_path) < 1024:
                    logger.warning(f'[VoiceCapture] 片段 {segment_index} 文件无效（退出码 {returncode}），跳过')
                    try:
                        os.remove(output_path)
                    except OSError:
                        pass
                    # 如果是流断开错误，重新获取地址
                    if returncode in (1, 3436169992) or (returncode != 0 and returncode > 1):
                        stream_url = None
                        logger.warning('[VoiceCapture] 流已断开，重新获取推流地址...')
                        break
                    continue

                segment_end = datetime.now()
                self._audio_queue.put((output_path, segment_start, segment_end))

        logger.info('[VoiceCapture] FFmpeg 提取线程结束')

    def _transcribe_loop(self):
        """Whisper 转写线程主循环"""
        while self._running:
            try:
                audio_path, start_time, end_time = self._audio_queue.get(timeout=2)
            except queue.Empty:
                continue

            result = self._transcribe_segment(audio_path, start_time, end_time)

            try:
                os.remove(audio_path)
            except OSError:
                pass

            if result is not None:
                try:
                    VoiceTranscriptModel().insert(result)
                    logger.debug(f'[VoiceCapture] 转写写入: {result["transcript_text"][:30]}...')
                except Exception as e:
                    logger.error(f'[VoiceCapture] 数据库写入失败: {e}')

    def start(self) -> bool:
        """
        启动语音采集与转写。

        Returns:
            True 启动成功，False 启动失败（无推流地址或未安装 Whisper）
        """
        if self._running:
            logger.warning('[VoiceCapture] 已处于运行状态')
            return True

        if not WHISPER_AVAILABLE:
            logger.error('[VoiceCapture] faster-whisper 未安装，无法启动转写')
            return False

        if not self._check_ytdlp():
            logger.error('[VoiceCapture] yt-dlp 未安装，无法启动采集（请运行: .venv\\Scripts\\pip.exe install yt-dlp）')
            return False

        self._running = True
        self._session_start_time = datetime.now()

        self._executor = ThreadPoolExecutor(max_workers=TRANSCRIBE_WORKERS + 1)
        self._executor.submit(self._ffmpeg_extract_loop)

        for _ in range(TRANSCRIBE_WORKERS):
            self._executor.submit(self._transcribe_loop)

        logger.info(f'[VoiceCapture] 启动成功 (session={self.session_id}, room={self.room_id})')
        return True

    def stop(self):
        """停止语音采集与转写"""
        if not self._running:
            return

        self._running = False

        if self._executor:
            self._executor.shutdown(wait=True)
            self._executor = None

        if self._whisper_model_instance is not None:
            del self._whisper_model_instance
            self._whisper_model_instance = None

        while not self._audio_queue.empty():
            try:
                self._audio_queue.get_nowait()
            except queue.Empty:
                break

        logger.info(f'[VoiceCapture] 停止 (session={self.session_id})')


class VoiceCaptureManager:
    """
    语音采集管理器（全局单例）。

    管理各会话的 VoiceCapture 实例生命周期。
    """
    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._captures = {}
                    cls._instance._captures_lock = threading.Lock()
        return cls._instance

    def start_capture(self, session_id: int, room_id: int,
                      whisper_model: str = DEFAULT_WHISPER_MODEL) -> bool:
        """为指定会话启动语音采集"""
        with self._captures_lock:
            key = (session_id, room_id)
            if key in self._captures:
                logger.warning(f'[VoiceCaptureManager] 会话 {session_id} 已在采集中')
                return True

            capture = VoiceCapture(session_id, room_id, whisper_model)
            if capture.start():
                self._captures[key] = capture
                return True
            return False

    def stop_capture(self, session_id: int, room_id: int):
        """停止指定会话的语音采集"""
        with self._captures_lock:
            key = (session_id, room_id)
            capture = self._captures.pop(key, None)
            if capture:
                capture.stop()

    def stop_all(self):
        """停止所有语音采集"""
        with self._captures_lock:
            for capture in list(self._captures.values()):
                capture.stop()
            self._captures.clear()

    def get_capture_status(self, session_id: int) -> dict:
        """获取指定会话的采集状态"""
        with self._captures_lock:
            active_keys = [(s, r) for (s, r) in self._captures.keys() if s == session_id]
            is_active = len(active_keys) > 0

        transcript_count = 0
        try:
            transcript_count = VoiceTranscriptModel().get_count(session_id)
        except Exception:
            pass

        return {
            'is_capturing': is_active,
            'transcript_count': transcript_count,
        }


def _seg_probability(seg):
    """获取音频片段的平均词置信度"""
    try:
        if hasattr(seg, 'words') and seg.words:
            return sum(w.probability for w in seg.words if hasattr(w, 'probability')) / len(seg.words)
        elif hasattr(seg, 'avg_logprob'):
            return pow(2.71828, seg.avg_logprob)
    except Exception:
        pass
    return 0.5


def get_capture_status(session_id: int) -> dict:
    """全局获取采集状态（兼容旧接口）"""
    return VoiceCaptureManager().get_capture_status(session_id)


def start_capture(session_id: int, room_id: int,
                  whisper_model: str = DEFAULT_WHISPER_MODEL) -> bool:
    """全局启动语音采集（兼容旧接口）"""
    return VoiceCaptureManager().start_capture(session_id, room_id, whisper_model)


def stop_capture(session_id: int, room_id: int):
    """全局停止语音采集（兼容旧接口）"""
    VoiceCaptureManager().stop_capture(session_id, room_id)
