import os
from datetime import datetime

import requests as rq
from dotenv import load_dotenv

from tasks.config import ROOT
from tasks.const import DATE_FMT

def load_env():
    if os.environ.get("FLASK_ENV") == "development":
        load_dotenv(ROOT / ".env_dev")
    else:
        load_dotenv(ROOT / ".env")

SMS_TIMEOUT = int(os.environ.get("SMS_REQUEST_TIMEOUT", "15"))

def now_str(fmt: str = DATE_FMT) -> str:
    return datetime.now().strftime(fmt)


# sms
def send_sms(receiver: str, content: str):
    data = {"destNum": receiver, "content": content, "msgType": "CS"}
    url = "http://10.32.118.20:1009/simENT/sms/sendSms"
    resp = rq.post(url, json=data, timeout=SMS_TIMEOUT)
    resp.raise_for_status()
    ret = resp.json()
    assert ret["returnCode"] == "1", f"短信发送失败: {ret}"
    return ret["respInfo"]
