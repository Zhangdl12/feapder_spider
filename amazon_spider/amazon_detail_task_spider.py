import json
import random
import re
from datetime import datetime
from pathlib import Path

import feapder
from feapder.utils.log import log

import setting
from middlewares import CurlCffiDownloadMiddleware


class AmazonDetailTaskSpider(feapder.TaskSpider, CurlCffiDownloadMiddleware):
    """并发消费 Redis 任务并访问 Amazon 商品详情页。"""

    __custom_setting__ = {
        "REDISDB_DB": 13,
        "SPIDER_THREAD_COUNT": 10,
        "SPIDER_MAX_RETRY_TIMES": 5,
        "SPIDER_SLEEP_TIME": [5, 10],
        "SAVE_FAILED_REQUEST": False,
        "LOG_LEVEL": "INFO",
    }

    captcha_html_dir = Path(__file__).resolve().parent / "runtime" / "captcha"

    headers = {
        "accept": "text/html,image/webp,*/*",
        "accept-language": "zh-CN,zh;q=0.9,en;q=0.8",
        "cache-control": "no-cache",
        "content-type": "application/json",
        "device-memory": random.choice([16, 32, 48]),
        "dnt": "1",
        "downlink": "10",
        "dpr": "1",
        "ect": random.choice([2, 4, 6, 8]),
        "origin": "https://www.amazon.com",
        "referer": "https://www.amazon.com/",
        "pragma": "no-cache",
        "priority": "u=1, i",
        "user-agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/148.0.0.0 Safari/537.36"
        ),
        "x-requested-with": "XMLHttpRequest",
    }

    def get_task_from_redis(self):
        raw_tasks = self._redisdb.lpop(
            self._task_table,
            count=self._task_limit,
        )
        if not raw_tasks:
            return []
        if isinstance(raw_tasks, (str, bytes)):
            raw_tasks = [raw_tasks]
        return [json.loads(task) for task in raw_tasks]

    def start_requests(self, task):
        meta = task.get("meta") or {}
        asin = str(meta.get("asin") or "").strip().upper()
        if not re.fullmatch(r"[A-Z0-9]{10}", asin):
            raise ValueError("任务中的 ASIN 必须是10位字母或数字")

        url = task.get("url") or meta.get("product_url")
        if not url:
            url = f"https://www.amazon.com/dp/{asin}"

        yield feapder.Request(
            method=task.get("method") or "GET",
            url=url,
            meta=meta,
            task=task,
            headers=self.headers.copy(),
            callback=self.parse_detail,
            download_midware=self.download_middleware,
        )

    def parse_detail(self, request, response):
        asin = request.meta["asin"]
        success_total = self._redisdb.hincrby(
            setting.DETAIL_STATS_KEY,
            "success_total",
            1,
        )
        log.info(
            f"ASIN访问完成 asin={asin} status={response.status_code} "
            f"url={response.url} response_length={len(response.content)} "
            f"success_total={success_total} request_total={request.request_total}"
        )

    def save_captcha_html(self, asin, response, captcha_total):
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        file_path = self.captcha_html_dir / (
            f"{timestamp}_{asin}_{captcha_total}.html"
        )
        try:
            self.captcha_html_dir.mkdir(parents=True, exist_ok=True)
            file_path.write_text(response.text, encoding="utf-8")
        except OSError as error:
            log.error(
                f"验证码HTML保存失败 asin={asin} path={file_path} error={error}"
            )
            return None
        return file_path

    def validate(self, request, response):
        asin = request.meta["asin"]
        response_text = response.text.lower()
        captcha_markers = (
            "captcha",
        )
        matched_marker = next(
            (marker for marker in captcha_markers if marker in response_text),
            None,
        )
        if matched_marker:
            captcha_total = self._redisdb.hincrby(
                setting.DETAIL_STATS_KEY,
                "captcha_total",
                1,
            )
            self._redisdb.hincrby(setting.DETAIL_STATS_KEY, "error_total", 1)
            html_path = self.save_captcha_html(asin, response, captcha_total)
            log.warning(
                f"ASIN访问出现验证码 asin={asin} status={response.status_code} "
                f"url={request.url} marker={matched_marker} "
                f"captcha_total={captcha_total} html_path={html_path or '-'}"
            )
            raise RuntimeError("Amazon返回验证码页面")

        if response.status_code == 404:
            self._redisdb.hincrby(setting.DETAIL_STATS_KEY, "error_total", 1)
            http_error_total = self._redisdb.hincrby(
                setting.DETAIL_STATS_KEY,
                "http_error_total",
                1,
            )
            log.warning(
                f"ASIN页面不存在 asin={asin} status=404 url={request.url} "
                f"http_error_total={http_error_total}"
            )
            return False

        if response.status_code != 200:
            self._redisdb.hincrby(setting.DETAIL_STATS_KEY, "error_total", 1)
            http_error_total = self._redisdb.hincrby(
                setting.DETAIL_STATS_KEY,
                "http_error_total",
                1,
            )
            log.error(
                f"ASIN访问HTTP异常 asin={asin} status={response.status_code} "
                f"url={request.url} http_error_total={http_error_total}"
            )
            raise RuntimeError(f"Amazon返回异常状态码 {response.status_code}")

    def failed_request(self, request, response, error):
        asin = (getattr(request, "meta", None) or {}).get("asin", "")
        status = getattr(response, "status_code", None)
        log.error(
            f"ASIN访问最终失败 asin={asin} status={status} "
            f"url={request.url} error={error}"
        )
