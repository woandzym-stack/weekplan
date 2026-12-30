import base64
import hashlib
import hmac
import secrets
import threading
import time
from collections import deque
from typing import Deque, Dict

from cryptography.fernet import Fernet

TOKEN_PREFIX = "wp_"


def new_token() -> str:
    return TOKEN_PREFIX + secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    # Tokens carry 256 bits of entropy, a plain SHA-256 is sufficient.
    return hashlib.sha256(token.encode()).hexdigest()


def new_pairing_code() -> str:
    return f"{secrets.randbelow(10**6):06d}"


def hash_pairing_code(code: str, secret_key: str) -> str:
    # Only 10^6 possible codes: keyed HMAC so a leaked table can't be brute-forced offline.
    key = hashlib.sha256(b"pairing:" + secret_key.encode()).digest()
    return hmac.new(key, code.encode(), hashlib.sha256).hexdigest()


def make_fernet(secret_key: str) -> Fernet:
    key = hashlib.sha256(b"fernet:" + secret_key.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


class SlidingWindowLimiter:
    """In-process limiter keyed by client address.

    Good enough for a single uvicorn worker. With several workers each one
    keeps its own counters, so the effective limit is multiplied.
    """

    def __init__(self, max_attempts: int, window_seconds: float):
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._hits: Dict[str, Deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            hits = self._hits.setdefault(key, deque())
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if len(hits) >= self.max_attempts:
                return False
            hits.append(now)
            if len(self._hits) > 10_000:
                self._prune(cutoff)
            return True

    def _prune(self, cutoff: float) -> None:
        stale = [k for k, v in self._hits.items() if not v or v[-1] <= cutoff]
        for k in stale:
            del self._hits[k]
