"""
简单的内存滑动窗口限流器 (线程安全)

用于限制单个客户端 (按 IP) 在时间窗口内的请求次数, 防止大批量无限请求。
无外部依赖; 多进程 worker 场景下为每进程独立计数 (够用, 如需全局请接 Redis)。
"""
import threading
import time
from collections import defaultdict, deque


class SlidingWindowRateLimiter:
    def __init__(self, max_requests: int, window_seconds: float):
        self.max_requests = max_requests
        self.window = window_seconds
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> tuple[bool, float]:
        """
        返回 (是否允许, 若拒绝需等待的秒数)。允许时会记录本次命中。
        """
        now = time.time()
        with self._lock:
            dq = self._hits[key]
            # 清理窗口外的旧记录
            cutoff = now - self.window
            while dq and dq[0] <= cutoff:
                dq.popleft()

            if len(dq) >= self.max_requests:
                retry_after = self.window - (now - dq[0])
                return False, max(0.0, retry_after)

            dq.append(now)
            # 顺手清理长期不活跃的 key, 防止内存增长
            if len(self._hits) > 10_000:
                self._gc(cutoff)
            return True, 0.0

    def _gc(self, cutoff: float) -> None:
        empty = [k for k, d in self._hits.items() if not d or d[-1] <= cutoff]
        for k in empty:
            del self._hits[k]
