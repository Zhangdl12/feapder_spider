# Amazon Detail Redis 消费说明

当前功能从 Redis DB 13 的 List 队列并发消费任务，通过 IPIPGO 代理访问 Amazon 商品详情页，不解析或保存商品数据。

## Redis 配置

```text
地址：localhost:6379
密码：空
数据库：13
任务源：amazon:detail:queue
统计：amazon:detail:stats
```

任务格式：

```json
{
  "url": "https://www.amazon.com/dp/B0GHXZ5JYW?th=1&psc=1",
  "method": "GET",
  "meta": {
    "asin": "B0GHXZ5JYW",
    "product_url": "https://www.amazon.com/dp/B0GHXZ5JYW?th=1&psc=1",
    "node_id": "3736091",
    "source_list_asin": "B0F21DWBQV",
    "parent_asin": "B0F21DWBQV",
    "is_variation_children_asin": true
  }
}
```

## 启动方式

在 `amazon_spider` 目录执行：

```powershell
..\.venv\Scripts\python.exe main.py --role master
..\.venv\Scripts\python.exe main.py --role worker
```

也可以同时启动 master 和 worker：

```powershell
..\.venv\Scripts\python.exe main.py --role all
```

worker 使用10个线程，master 每批最多下发100条任务，调度队列低于100条时继续补充，源队列为空后保持等待。访问结果只记录 ASIN、HTTP 状态码、最终 URL 和响应长度。

项目覆盖了 feapder 默认的 Redis 取任务方法，通过 List 弹出任务并使用 `json.loads()` 解析，支持任务中的 JSON 布尔值 `true` 和 `false`。不要把正式任务队列转换成 ZSet。

## 访问统计

累计统计保存在 Redis DB 13 的 Hash `amazon:detail:stats`，进程重启后继续累计：

- `request_total`：curl_cffi实际发起请求的次数，包含重试和失败。
- `response_total`：收到HTTP响应的次数。
- `success_total`：通过校验并进入成功回调的次数。
- `captcha_total`：验证码页面次数。
- `http_error_total`：404和其他非200响应次数。
- `network_error_total`：代理、连接和超时异常次数。
- `error_total`：验证码、HTTP异常和网络异常的合计次数。

网络异常、验证码、404、其他非200响应和最终重试失败都会打印明确日志。运行日志级别为 `INFO`，重试时不打印完整异常堆栈。验证码和可重试错误仍由 feapder按配置重试。

成功日志中的 `request_total` 是该次请求发起时获得的唯一累计序号，不会因并发完成时读取同一个全局值而重复。并发请求的完成顺序不固定，因此日志中的序号可能不会严格递增。

验证码页面仅按响应正文中的 `captcha` 字符串识别，普通 404、503 错误页中的自动化访问提示不再作为验证码特征。

命中验证码特征时，完整响应 HTML 以 UTF-8 保存到 `amazon_spider/runtime/captcha/`。文件名包含保存时间、ASIN 和验证码累计序号，日志只记录命中特征和 HTML 文件路径，不直接输出完整 HTML。

代理 URI 包含认证信息，不得在日志或对外文档中输出完整值。
