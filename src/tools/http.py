import logging

import requests
from tenacity import (before_sleep_log, retry, retry_if_exception_type,
                      stop_after_attempt, wait_exponential)

log = logging.getLogger(__name__)


class RetryableHTTPError(Exception):
    pass


@retry(
    retry=retry_if_exception_type((requests.ConnectionError, requests.Timeout, RetryableHTTPError)),
    wait=wait_exponential(multiplier=1, min=1, max=10),  # 1s, 2s, 4s...
    stop=stop_after_attempt(4),
    before_sleep=before_sleep_log(log, logging.WARNING),
    reraise=True,
)
def get_json(url: str, headers: dict | None = None, timeout: int = 20) -> dict:
    resp = requests.get(url, headers=headers, timeout=timeout)
    if resp.status_code in (429, 500, 502, 503, 504):
        # rate limited or server hiccup: worth retrying
        raise RetryableHTTPError(f"{resp.status_code} from {url}")
    resp.raise_for_status()  # anything else (404 etc.) is a real error
    return resp.json()
