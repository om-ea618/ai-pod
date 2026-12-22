# Small disk cache: the same request inside the TTL is served from .cache/
# instead of hitting the network again. Makes reruns fast, free and polite
# to the data providers.

import functools
import hashlib
import json
import logging
import time

from src.config import ROOT, load_config

log = logging.getLogger(__name__)


def cached(namespace: str):
    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            cfg = load_config()["cache"]
            ttl = cfg["ttl_hours"][namespace] * 3600
            key = hashlib.sha256(
                json.dumps([fn.__name__, args, kwargs], sort_keys=True, default=str).encode()
            ).hexdigest()[:24]
            path = ROOT / cfg["dir"] / namespace / f"{key}.json"

            if path.exists() and time.time() - path.stat().st_mtime < ttl:
                log.debug("cache hit %s %s", namespace, fn.__name__)
                return json.loads(path.read_text())

            result = fn(*args, **kwargs)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(result, default=str))
            return result
        return wrapper
    return decorator
