#!/usr/bin/env python3
"""美团问卷留言监控脚本 - 定时检查新留言并通知"""

import json
import os
import sys
import time
import hashlib
import logging
from datetime import datetime
from pathlib import Path

import requests
import schedule

# ---------------------------------------------------------------------------
# 日志配置
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# 路径 & 常量
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"
SEEN_PATH = BASE_DIR / "seen_messages.json"

# 美团问卷相关 API（常见接口路径，实际请根据抓包结果调整）
SURVEY_LIST_API = "https://survey.meituan.com/api/survey/answer/list"


def load_config():
    """加载配置文件"""
    if not CONFIG_PATH.exists():
        logger.error("配置文件 config.json 不存在，请参考 README 创建")
        sys.exit(1)
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def load_seen_ids() -> set:
    """加载已读留言 ID 集合"""
    if not SEEN_PATH.exists():
        return set()
    with open(SEEN_PATH, "r", encoding="utf-8") as f:
        return set(json.load(f))


def save_seen_ids(seen: set):
    """持久化已读留言 ID"""
    with open(SEEN_PATH, "w", encoding="utf-8") as f:
        json.dump(list(seen), f, ensure_ascii=False)


# ---------------------------------------------------------------------------
# 拉取问卷留言
# ---------------------------------------------------------------------------
def fetch_survey_answers(config: dict) -> list:
    """
    从美团问卷接口拉取回答列表。

    返回格式示例（需根据实际接口调整解析逻辑）:
    [
        {
            "id": "answer_001",
            "content": "留言内容...",
            "user": "用户昵称",
            "created_at": "2026-02-07 10:00:00"
        },
        ...
    ]
    """
    cookie = config.get("meituan_cookie", "")
    survey_id = config.get("survey_id", "")

    if not cookie or cookie == "YOUR_MEITUAN_COOKIE_HERE":
        logger.error("请在 config.json 中填入有效的 meituan_cookie")
        return []

    if not survey_id or survey_id == "YOUR_SURVEY_ID_HERE":
        logger.error("请在 config.json 中填入有效的 survey_id")
        return []

    headers = {
        "Cookie": cookie,
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
        "Referer": "https://survey.meituan.com/",
    }

    params = {
        "surveyId": survey_id,
        "pageNum": 1,
        "pageSize": 50,
    }

    try:
        resp = requests.get(
            SURVEY_LIST_API, headers=headers, params=params, timeout=15
        )
        resp.raise_for_status()
        data = resp.json()
    except requests.RequestException as e:
        logger.error("请求美团问卷接口失败: %s", e)
        return []

    # ------------------------------------------------------------------
    # 解析返回数据 —— 这里需要根据实际返回的 JSON 结构做适配
    # 下面给出一种常见的解析方式，如果字段名不同请自行修改
    # ------------------------------------------------------------------
    answers = []
    raw_list = (
        data.get("data", {}).get("list")
        or data.get("data", {}).get("answers")
        or data.get("data", {}).get("records")
        or []
    )

    for item in raw_list:
        answer_id = str(
            item.get("id")
            or item.get("answerId")
            or hashlib.md5(
                json.dumps(item, sort_keys=True, ensure_ascii=False).encode()
            ).hexdigest()
        )

        # 尝试多种可能的内容字段
        content = (
            item.get("content")
            or item.get("answerContent")
            or item.get("text")
            or item.get("comment")
            or json.dumps(item, ensure_ascii=False)
        )

        user = (
            item.get("user")
            or item.get("userName")
            or item.get("nickname")
            or "匿名用户"
        )

        created_at = (
            item.get("created_at")
            or item.get("createTime")
            or item.get("gmtCreate")
            or "未知时间"
        )

        answers.append(
            {
                "id": answer_id,
                "content": content,
                "user": user,
                "created_at": created_at,
            }
        )

    return answers


# ---------------------------------------------------------------------------
# 通知
# ---------------------------------------------------------------------------
def notify_console(new_answers: list):
    """控制台打印通知"""
    print("\n" + "=" * 60)
    print(f"  发现 {len(new_answers)} 条新留言！  ({datetime.now():%Y-%m-%d %H:%M:%S})")
    print("=" * 60)
    for ans in new_answers:
        print(f"\n  [{ans['created_at']}] {ans['user']}")
        print(f"  {ans['content']}")
    print("=" * 60 + "\n")


def notify_webhook(new_answers: list, webhook_url: str):
    """
    通过 Webhook 发送通知（兼容钉钉 / 飞书 / 企业微信）。
    """
    if not webhook_url:
        logger.warning("webhook_url 为空，跳过 webhook 通知")
        return

    lines = [f"**美团问卷新留言 ({len(new_answers)} 条)**\n"]
    for ans in new_answers:
        lines.append(f"- [{ans['created_at']}] **{ans['user']}**: {ans['content']}")

    text = "\n".join(lines)

    # 钉钉格式
    if "dingtalk" in webhook_url or "oapi.dingtalk.com" in webhook_url:
        payload = {"msgtype": "markdown", "markdown": {"title": "美团问卷新留言", "text": text}}
    # 飞书格式
    elif "feishu" in webhook_url or "larksuite" in webhook_url:
        payload = {"msg_type": "interactive", "card": {"elements": [{"tag": "markdown", "content": text}]}}
    # 企业微信格式
    elif "qyapi.weixin" in webhook_url:
        payload = {"msgtype": "markdown", "markdown": {"content": text}}
    # 通用 JSON
    else:
        payload = {"text": text}

    try:
        resp = requests.post(webhook_url, json=payload, timeout=10)
        resp.raise_for_status()
        logger.info("Webhook 通知发送成功")
    except requests.RequestException as e:
        logger.error("Webhook 通知发送失败: %s", e)


def send_notification(new_answers: list, config: dict):
    """根据配置发送通知"""
    if not new_answers:
        return

    notify_conf = config.get("notify", {})
    notify_type = notify_conf.get("type", "console")

    # 始终在控制台输出
    notify_console(new_answers)

    # 额外通过 webhook 通知
    if notify_type == "webhook" or notify_conf.get("webhook_url"):
        notify_webhook(new_answers, notify_conf.get("webhook_url", ""))


# ---------------------------------------------------------------------------
# 核心检查逻辑
# ---------------------------------------------------------------------------
def check_once(config: dict):
    """执行一次检查"""
    logger.info("正在检查美团问卷新留言...")

    answers = fetch_survey_answers(config)
    if not answers:
        logger.info("未获取到留言数据（可能是接口返回为空或配置有误）")
        return

    seen = load_seen_ids()
    new_answers = [a for a in answers if a["id"] not in seen]

    if new_answers:
        logger.info("发现 %d 条新留言", len(new_answers))
        send_notification(new_answers, config)
        seen.update(a["id"] for a in new_answers)
        save_seen_ids(seen)
    else:
        logger.info("暂无新留言")


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------
def main():
    config = load_config()
    interval = config.get("check_interval_seconds", 300)

    logger.info("美团问卷留言监控已启动")
    logger.info("检查间隔: %d 秒", interval)

    # 启动时立即检查一次
    check_once(config)

    # 定时调度
    schedule.every(interval).seconds.do(check_once, config)

    try:
        while True:
            schedule.run_pending()
            time.sleep(1)
    except KeyboardInterrupt:
        logger.info("监控已停止")


if __name__ == "__main__":
    main()
