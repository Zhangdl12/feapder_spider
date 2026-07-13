from curl_cffi import requests as cffi_requests
from feapder.utils.log import log
from parsel import Selector

import setting


class CurlCffiDownloadMiddleware:
    """使用 curl_cffi 和 IPIPGO 代理下载页面。"""

    def download_middleware(self, request):
        asin = (getattr(request, "meta", None) or {}).get("asin", "")
        request_total = self._redisdb.hincrby(
            setting.DETAIL_STATS_KEY,
            "request_total",
            1,
        )
        request.request_total = request_total
        request_kwargs = request.requests_kwargs.copy()
        request_kwargs["proxies"] = {
            "http": setting.IPIPGO_PROXY_URI,
            "https": setting.IPIPGO_PROXY_URI,
        }
        timeout = request_kwargs.pop("timeout", 60)
        try:
            response = cffi_requests.request(
                method=request.method,
                url=request.url,
                timeout=timeout,
                **request_kwargs,
            )
        except Exception as error:
            self._redisdb.hincrby(setting.DETAIL_STATS_KEY, "error_total", 1)
            self._redisdb.hincrby(
                setting.DETAIL_STATS_KEY,
                "network_error_total",
                1,
            )
            log.error(
                f"ASIN访问网络异常 asin={asin} request_total={request_total} "
                f"url={request.url} error={error}"
            )
            raise

        self._redisdb.hincrby(setting.DETAIL_STATS_KEY, "response_total", 1)
        response.xpath = Selector(response.text).xpath
        return request, response
