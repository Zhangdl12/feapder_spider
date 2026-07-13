import argparse
import multiprocessing
import sys
import time

import setting
from amazon_detail_task_spider import AmazonDetailTaskSpider
from feapder.utils.log import log


def create_spider():
    return AmazonDetailTaskSpider(
        task_table_type="redis",
        redis_key=setting.DETAIL_SOURCE_QUEUE_KEY,
        task_table=setting.DETAIL_SOURCE_QUEUE_KEY,
        min_task_count=100,
        task_limit=100,
        keep_alive=True,
        delete_keys=False,
        use_mysql=False,
    )


def run_role(role):
    spider = create_spider()
    if role == "master":
        log.info("Amazon Detail master 启动")
        spider.start_monitor_task()
        return

    log.info("Amazon Detail worker 启动")
    spider.start()


def start_process(role):
    process = multiprocessing.Process(
        target=run_role,
        args=(role,),
        name=f"AmazonDetail-{role}",
    )
    process.start()
    return process


def run_all():
    processes = [start_process("master")]
    time.sleep(1)
    processes.append(start_process("worker"))
    try:
        for process in processes:
            process.join()
    except KeyboardInterrupt:
        log.info("收到中断信号，正在停止进程")
        for process in processes:
            if process.is_alive():
                process.terminate()
        for process in processes:
            process.join(timeout=5)


def main():
    multiprocessing.freeze_support()
    parser = argparse.ArgumentParser(description="并发消费 Redis Amazon Detail 任务")
    parser.add_argument(
        "--role",
        choices=["master", "worker", "all"],
        default="all",
        help="启动 master、worker 或同时启动两者",
    )
    args = parser.parse_args()

    if args.role == "all":
        run_all()
        return

    run_role(args.role)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
