## 2026-07-13 - Task: 使用 curl_cffi 和 IPIPGO 代理访问 Amazon Detail 页面

### What was done

- 增加通过命令行 ASIN 访问 Amazon Detail 页面的最小 Spider。
- 增加 curl_cffi 下载中间件，并为 HTTP、HTTPS 请求挂载 IPIPGO 代理。
- 访问完成后只记录状态码、最终 URL 和响应长度，不解析或保存商品数据。
- 避免把带认证信息的代理配置写回 feapder Request，防止失败日志泄露代理凭据。

### Testing

- Python 编译检查通过：`main.py`、`amazon_detail_task_spider.py`、`middlewares/download_middleware.py`、`setting.py` 均可编译。
- 命令行检查通过：`python main.py --help` 正常显示 `--asin` 参数。
- 中间件隔离验证通过：确认 timeout 只传递一次、curl_cffi 收到 IPIPGO 代理、Request 序列化结果不包含代理凭据。
- 真实访问验证通过：ASIN `0134685997` 经 IPIPGO 代理访问 Amazon，返回 HTTP 200，响应长度 2016153 字节。
- 404 场景验证通过：ASIN `B08N5WRWNW` 返回 HTTP 404，Spider 正常记录访问结果并退出。

### Notes

- `amazon_spider/setting.py`：增加 IPIPGO 代理连接配置。
- `amazon_spider/middlewares/__init__.py`：导出 curl_cffi 下载中间件。
- `amazon_spider/middlewares/download_middleware.py`：实现代理注入和 curl_cffi 页面下载。
- `amazon_spider/amazon_detail_task_spider.py`：实现 ASIN 校验、Detail 请求和访问结果记录。
- `amazon_spider/main.py`：替换模板入口，增加 `--asin` 启动参数。
- `docs/detail-access.md`：说明当前访问范围、启动方法和代理安全要求。
- `progress.md`：记录本轮实施内容、验证证据和回滚点。
- 回滚点：2026-07-13 18:25 的原始 feapder 模板；回滚时删除本轮新增的 Spider、middleware 和文档文件，并将 `main.py`、`setting.py` 恢复到该时间点版本。

## 2026-07-13 - Task: 并发消费 Redis Amazon Detail 任务

### What was done

- 将单 ASIN AirSpider 改为 Redis TaskSpider，按 master/worker 模式消费 DB 13 的 Detail ZSet 任务。
- 将 worker 并发设置为10线程，任务为空后保持等待，并保留5次下载重试。
- 按现有任务结构读取顶层 URL、method 和完整 meta，使用 `meta.asin` 记录访问结果。
- 增加 master、worker 和组合启动入口，不引入 MySQL、商品解析、数据入库或变体任务。

### Testing

- Python 编译检查通过，命令行 `--help` 正常显示 master、worker 和 all 三种角色。
- 样例任务映射验证通过：URL、GET方法、完整 meta 和原始 task 均正确进入 feapder Request。
- 中间件隔离验证通过：curl_cffi 收到 IPIPGO 代理，Request 序列化结果不包含代理凭据。
- Spider配置验证通过：Redis DB为13，worker线程数为10，重试次数为5。
- 构造参数验证通过：任务源和 redis_key 均为 `amazon:detail:queue`，`keep_alive=True`、`use_mysql=False`。
- 正式队列只读检查通过：类型为 ZSet，验证前后均为4942条，未启动 master/worker，未消费正式任务。
- 未执行正式 master/worker 联调；该验证会真实下发和消费现有任务，需要在用户决定启动正式采集时执行。

### Notes

- `amazon_spider/setting.py`：增加 Redis DB 13连接配置和 Detail 任务源 key。
- `amazon_spider/amazon_detail_task_spider.py`：改为10线程 Redis TaskSpider并适配现有任务结构。
- `amazon_spider/main.py`：增加 master、worker 和组合进程启动入口。
- `docs/detail-access.md`：更新 Redis任务格式、并发行为和启动命令。
- `progress.md`：追加本轮实施内容、验证证据和回滚点。
- 回滚点：本条记录之前的单 ASIN AirSpider版本；回滚时恢复上一版本的 `setting.py`、`amazon_detail_task_spider.py`、`main.py` 和 `docs/detail-access.md`。

## 2026-07-13 - Task: 适配 Redis List JSON 任务源

### What was done

- 修复 feapder TaskSpider原生只支持 ZSet并使用 `eval()` 解析任务的问题，改为从现有 Redis List 弹出任务并使用 `json.loads()` 解析。
- 支持任务中的 JSON 布尔值 `true`、`false`，保持现有 URL、method 和 meta 字段结构不变。
- 将 master 单次下发量和调度低水位设置为100条，避免一次性把正式源队列全部移出。

### Testing

- Python 编译检查通过，master、worker 和 all 命令行入口可正常加载。
- List JSON 隔离验证通过：包含布尔值的任务可解析，URL和 `meta.asin` 可正确生成 feapder Request。
- Spider构造验证通过：`task_limit=100`、`min_task_count=100`、`use_mysql=False`。
- 正式队列只读检查通过：当前类型为 List、任务数为5142；修复验证未启动 master/worker，未消费正式任务。
- 未执行正式消费验证；需要先停止仍在运行的旧 master，再由用户重新启动加载修复后的代码。

### Notes

- `amazon_spider/amazon_detail_task_spider.py`：覆盖 Redis取任务方法，适配 List和标准 JSON。
- `amazon_spider/main.py`：限制每次下发和调度缓存为100条。
- `docs/detail-access.md`：更新 List任务源、JSON解析和批量下发说明。
- `progress.md`：追加本轮故障修复、验证证据和回滚点。
- 回滚点：本条记录之前的 ZSet TaskSpider版本；回滚会重新引入 List类型错误和 JSON布尔值解析错误，仅用于代码对照，不建议运行。

## 2026-07-13 - Task: 增加访问异常日志和累计统计

### What was done

- 增加持久化 Redis访问统计，每次 curl_cffi真实发起请求均累计总访问次数，包含重试和失败。
- 分别累计成功响应、HTTP响应、验证码、HTTP异常、网络异常和错误总数。
- 增加网络异常、验证码、404、非200响应和最终重试失败的明确日志。

### Testing

- Python 编译检查通过。
- 使用内存假 Redis和模拟响应验证成功：成功、验证码、HTTP 503和网络超时均写入对应计数并打印分类日志。
- 验证 request_total按实际请求尝试累计，验证码和可重试HTTP异常会抛出异常交给 feapder重试。
- 隔离测试未写入正式统计 Hash，测试后 `amazon:detail:stats` 不存在。
- 只读检查发现用户启动的旧 master/worker仍在运行：源 List剩余4842条，内部调度 ZSet存在待处理任务；旧进程需停止并重启后才会加载本轮统计代码。

### Notes

- `amazon_spider/setting.py`：增加 Detail统计 Hash key。
- `amazon_spider/middlewares/download_middleware.py`：累计请求、响应和网络异常次数，并打印网络异常日志。
- `amazon_spider/amazon_detail_task_spider.py`：增加成功、验证码、HTTP异常统计和校验日志。
- `docs/detail-access.md`：说明各统计字段、累计口径和日志行为。
- `progress.md`：追加本轮实施内容、验证证据和回滚点。
- 回滚点：本条记录之前的 List JSON消费版本；回滚将移除访问统计和分类错误日志，不影响任务消费结构。

## 2026-07-13 - Task: 补充 Amazon Robot Check 验证码识别

### What was done

- 在原有 Akamai验证码特征基础上，增加 Amazon Robot Check 页面的域名、表单、脚本和自动化访问提示特征。
- 验证码特征统一按小写匹配，命中后的累计统计、错误日志和 feapder重试行为保持不变。

### Testing

- Python 编译检查通过。
- 使用用户提供的验证码 HTML 验证通过，可命中 Robot Check 特征并进入验证码异常分支。
- 验证使用内存假 Redis，未写入正式统计、未消费正式任务、未发起网络请求。

### Notes

- `amazon_spider/amazon_detail_task_spider.py`：补充 Amazon Robot Check 验证码特征。
- `docs/detail-access.md`：记录当前验证码识别范围。
- `progress.md`：追加本轮实施内容、验证证据和回滚点。
- 回滚点：本条记录之前仅识别 `bm-verify` 和 `akam-logo` 的版本。

## 2026-07-13 - Task: 修复并发日志 request_total 重复

### What was done

- 将 Redis原子累加返回的 request_total序号绑定到对应 Request。
- 成功日志改为打印该请求自己的累计序号，不再在回调阶段读取并发共享的最新总值。

### Testing

- Python 编译检查通过。
- 使用内存假 Redis模拟多个请求，验证每个 Request获得不同的 request_total序号。
- 验证成功日志使用绑定序号，未写入正式 Redis、未消费正式任务、未发起网络请求。

### Notes

- `amazon_spider/middlewares/download_middleware.py`：把累计请求序号绑定到 Request。
- `amazon_spider/amazon_detail_task_spider.py`：成功日志读取请求自身序号。
- `docs/detail-access.md`：说明并发下序号唯一但完成顺序不固定。
- `progress.md`：追加本轮修复、验证证据和回滚点。
- 回滚点：本条记录之前在成功回调中读取全局 request_total的版本。

## 2026-07-13 - Task: 优化验证码日志并保存响应 HTML

### What was done

- 将爬虫运行日志级别调整为 INFO，避免验证码重试时重复打印完整异常堆栈。
- 验证码日志增加命中特征和 HTML 文件路径，完整响应以 UTF-8 保存到运行目录。
- 验证码 HTML 文件名包含保存时间、ASIN 和验证码累计序号，避免并发写入互相覆盖。

### Testing

- Python 编译检查通过。
- 使用临时目录、模拟 Redis 和模拟 404 验证码响应完成隔离测试，确认抛出原有重试异常、生成唯一 HTML 文件且文件内容与响应正文一致。
- 确认隔离测试未访问 Amazon、未连接或消费正式 Redis 任务、未在仓库运行目录留下测试 HTML。

### Notes

- `amazon_spider/amazon_detail_task_spider.py`：保存验证码响应 HTML，并精简验证码运行日志。
- `docs/detail-access.md`：补充 INFO 日志级别、验证码 HTML 保存目录和文件命名说明。
- `progress.md`：追加本轮实施内容、验证证据和回滚点。
- 回滚点：本条记录之前仅打印验证码错误、不保存响应 HTML 的版本；回滚时移除 `save_captcha_html`、验证码文件路径日志和 `LOG_LEVEL` 自定义配置，并删除本轮文档说明。

## 2026-07-13 - Task: 收窄验证码页面匹配条件

### What was done

- 验证码页面仅匹配响应正文中的 `captcha` 字符串。
- 移除会让普通 404、503 错误页被误判为验证码的其他匹配特征。

### Testing

- Python 编译检查通过。
- 检查现有 102 个已保存 HTML 样本，按 `captcha` 字符串匹配的页面数量为 0；其中 30 个为 404 页面，72 个为 503 页面。

### Notes

- `amazon_spider/amazon_detail_task_spider.py`：验证码特征列表仅保留 `captcha`。
- `docs/detail-access.md`：同步验证码识别范围及普通错误页处理说明。
- `progress.md`：追加本轮修改、验证证据和回滚点。
- 回滚方式：恢复 `amazon_detail_task_spider.py` 中原有验证码特征列表，并恢复 `docs/detail-access.md` 对应识别范围说明。

## 2026-07-13 - Task: 删除误存的验证码 HTML

### What was done

- 删除 `amazon_spider/runtime/captcha/` 中误判保存的 102 个 HTML。
- 删除范围仅包含已确认的 30 个 404 页面和 72 个 503 页面。

### Testing

- 删除后检查 `amazon_spider/runtime/captcha/`，HTML 文件数量为 0。
- 复核验证码识别条件仍仅包含 `captcha`，后续普通 404、503 页面不会因自动化访问提示而保存到该目录。

### Notes

- `amazon_spider/runtime/captcha/*.html`：删除 102 个误判生成的运行时页面。
- `progress.md`：追加本轮删除范围、验证证据和回滚点。
- 回滚方式：如需恢复历史运行文件，从删除前备份执行 `Copy-Item <备份目录>\*.html amazon_spider\runtime\captcha\`；未保留备份时这些运行时文件不可恢复。
