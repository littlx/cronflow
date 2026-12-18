"""任务层通用工具函数。"""
from __future__ import annotations

from datetime import datetime

import requests as rq

from tasks.config import SMS_TIMEOUT
from tasks.const import DATE_FMT


def now_str(fmt: str = DATE_FMT) -> str:
    """当前时间格式化字符串，默认 `YYYY-MM-DD HH:MM:SS`。"""
    return datetime.now().strftime(fmt)


def today_str() -> str:
    """今天的日期字符串 `YYYY-MM-DD`。"""
    return now_str("%Y-%m-%d")


def send_sms(receiver: str, content: str):
    """通过内部短信网关发送短信。"""
    data = {"destNum": receiver, "content": content, "msgType": "CS"}
    url = "http://10.32.118.20:1009/simENT/sms/sendSms"
    resp = rq.post(url, json=data, timeout=SMS_TIMEOUT)
    resp.raise_for_status()
    ret = resp.json()
    if ret["returnCode"] != "1":
        raise RuntimeError(f"短信发送失败: {ret}")
    return ret["respInfo"]
