"""每日执行任务"""
import logging
from logging.handlers import RotatingFileHandler
import os
from datetime import datetime
from collections import Counter
from typing import Callable

import requests as rq
from app.registry import register_task
from tasks.config import LOG_PATH
from tasks.util import send_sms, load_env, now_str
from tasks.mongo import get_db_collection
from tasks.const import SWB_B, DATE_FMT, WIN_LEADER_COLLECTION, SWB_ZHANGZHOU_DEPT_TREE



load_env()
REQUEST_TIMEOUT = int(os.environ.get("OVERDUE_REQUEST_TIMEOUT", "15"))

def today_str() -> str:
    return datetime.now().strftime("%Y-%m-%d")


SIGN = "业务一科机器人"
YK_SMS_RECEIVER=os.environ.get("YK_SMS_RECEIVER", "")
EK_SMS_RECEIVER=os.environ.get("EK_SMS_RECEIVER", "")



logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)
if not any(isinstance(h, RotatingFileHandler) for h in logger.handlers):
    try:
        _file_handler = RotatingFileHandler(
            LOG_PATH / "overdue.log",
            mode="a",
            maxBytes=5 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
        _file_handler.setLevel(logging.INFO)
        _file_handler.setFormatter(logging.Formatter("%(asctime)s - %(message)s", datefmt=DATE_FMT))
        logger.addHandler(_file_handler)
    except OSError as exc:
        logger.warning("无法初始化 overdue.log 文件日志: %s", exc)

def get_win_leader_tel(dept: str) -> str | None:
    """读取部门的窗口负责人手机号码"""
    clc = get_db_collection(WIN_LEADER_COLLECTION)
    try:
        result = clc.find_one({"dept": dept})
        if result is None:
            return None
        return result.get("telphone", None)
    except Exception as exc:
        logger.warning(f"查询窗口负责人电话失败({dept}): {exc}")
        return None



def matter_base_info_comparer(a, b):
    return a["DEPTNAME"] > b["DEPTNAME"] or a["SERVICENAME"] > b["SERVICENAME"]

def is_expired(date_str: str, date_fmt: str = "%Y-%m-%d") -> bool:
    """判断给定日期是否已过期（包括今天）, 日期文本格式"""
    # 解析日期字符串
    target_date = datetime.strptime(date_str, date_fmt).date()
    # 获取当前日期
    current_date = datetime.now().date()
    # 判断是否过期（如果目标日期小于等于当前日期，则为过期）
    return target_date <= current_date

def __fetch_and_filter(url: str, data: dict, method: str, is_today: Callable) -> None | list:
    """从省网办获取超期提示记录并筛选出今天到期"""
    assert method in ["get", "post"], "__fetch_and_filter: method 只支持get和post"
    if method == "get":
        resp = rq.get(url, params=data, timeout=REQUEST_TIMEOUT)
    else:
        resp = rq.post(url, data=data, timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()
    result = resp.json()
    if result["count"] == 0:
        return None

    # 剔除非当天到期
    return [i for i in result["data"] if is_today(i)]

def __send_sms(receiver: str, content: str):
    logger.info(f"给{receiver}发送短信: {content}")
    send_sms(receiver, content)

def __send_summary(receiver: str, dept_list: list, item: str):
    """短信提醒业务一、二科工作人员，今日到期情况"""
    item_counter = Counter(dept_list)
    detail = ""
    for k, v in item_counter.items():
        detail += f"{k}{v}条,"
    content = f"【{item}】截止{now_str()}共有{len(dept_list)}条: {detail[:-1]}。[{SIGN}]"
    __send_sms(receiver, content)

def __send_win_leader(dept_list: list[str], item: str):
    """短信提醒市直窗口负责人"""
    dept_counter = Counter(dept_list)
    not_found = []
    for dept, count in dept_counter.items():
        receiver = get_win_leader_tel(dept)
        if not receiver:
            not_found.append(dept)
            continue
        msg = f"{dept}窗口，系统检测到你们有{count}条「{item}」问题，须于今日处理完毕。[{SIGN}]"
        __send_sms(receiver, msg)
    # 通知一科工作人员窗口电话找不到
    if not_found:
        msg = f"程序找不到{','.join(not_found)}窗口负责人手机号码，请自行通知「{item}」。[{SIGN}]"
        __send_sms(YK_SMS_RECEIVER, msg)

def __send_check_failure(item: str, is_sz: bool = False):
    """短信提醒业务一、二科工作人员，此次程序检测失败，须自行前往查看"""
    sms_tmpl = f"【{item}】检测失败，请自行查看。[{SIGN}]"
    __send_sms(YK_SMS_RECEIVER, sms_tmpl)
    if not is_sz:
        __send_sms(EK_SMS_RECEIVER, sms_tmpl)

def __get_and_send(item: str, url: str, params: dict, headers: dict | None = None) -> str:
    """一些通用的市直超期查询模板代码"""
    try:
        resp = rq.get(url, params=params, headers=headers, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        ret = resp.json()
        total = ret["recordsTotal"]
        if total == 0:
            msg = f"今日没有【{item}】: {ret.get('message', '未知错误')}"
            logger.info(msg)
            return msg
        tmpl = f"【{item}】截止{now_str()}共有{total}条待处理。[{SIGN}]"
        __send_sms(YK_SMS_RECEIVER, tmpl)
        return tmpl
    except Exception:
        logger.exception(f"{item}检查失败")
        __send_check_failure(item, True)
        raise

def distribu_sms(sz_depts: list[str], xq_list: list[str], item: str, send_sz_dept: bool = True) -> str:
    """对检测结果进行短信分发
    Args:
        send_sz_dept: bool 是否把短信分发到市直部门
    """
    if sz_depts:
        __send_summary(YK_SMS_RECEIVER, sz_depts, item)
        if send_sz_dept:
            __send_win_leader(sz_depts, item)
    if xq_list:
        __send_summary(EK_SMS_RECEIVER, xq_list, item)
    return f"【{item}】市直 {len(sz_depts)} 条，县区 {len(xq_list)} 条"


@register_task(name="省网办标准化目录未绑定未登记剩0天", description="省网办标准化目录未绑定未登记剩0天")
def directory_bind():
    # 未绑定未登记
    item = "省网办标准化目录未绑定未登记剩0天"
    url = f"{SWB_B}smp/directory/jsp/service/view.action"
    over_status = ["超期预警（距离超期不足2天）", "未超期", "超期"]
    data = {
        "page": "1",
        "limit": "10000",
        "fn": "table_list",
        "ID": "2334D13905AB3B56ABB71293A48CCBB5",
        "viewUnid": "F4DEB3EF3EFE843EB5DEEB49204D07A1",
        "SEA_ITEMSTATUS": "0",  # '未修复': '0', '已修复': '1'
        "SEA_CHAOQI": over_status[0],# "超期预警（距离超期不足2天）", "未超期", "超期"
    }
    try:
        # 当天到期的
        today = today_str()
        is_today = lambda i: i["ITEM_ENDTIME"].startswith(today)
        record = __fetch_and_filter(url, data, "post", is_today)
        if not record:
            msg = f"今日没有【{item}】"
            logger.info(msg)
            return msg

        is_sz = lambda i: i["ITEM_AREANAME"] == "漳州市"
        sz = [i["DIR_DEPTNAME"] for i in record if is_sz(i)]
        xq = [i["ITEM_AREANAME"] for i in record if not is_sz(i)]
        # 标准化目录绑定没有定位到具体的部门
        return distribu_sms(sz, xq, item, send_sz_dept=False)
    except Exception:
        logger.exception(f"{item}检查失败")
        __send_check_failure(item)
        raise

@register_task(name="省网办预审剩0天", description="省网办预审剩0天")
def preaudit():
    """20260227 省网办启动新模块--省统一收件系统（原一窗受理平台）"""
    item = "省网办预审剩0天"
    url = "http://10.100.21.214:8300/api/hoox/owp/declare/single/v1/online/web-audit-list"
    params = {
        "expandParam": '{"uam_token":"SWB@@@@2b9d313b-a6e4-41fe-beb9-97ae7cda4bb9","menuId":"2004010208776552450"}',
        "currentPageNum": "1",
        "countPerPage": "1000",
        "handleState": "3",
        "condition": '{"belongAreaCode":"3506"}',
    }
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:147.0) Gecko/20100101 Firefox/147.0",
        "Referer": "http://10.100.21.214:8300/",
        "crsf_token": "",
        "Content-Language": "zh-CN",
        "sw8": "1-NDEzMjg4YWItMDVmYy00OTllLTg2MWUtNWY5ZGI2Yzc3YjJh-OTc5N2Y5MDItMGVlNy00OGE0LWE0ODEtYjZhYzgxNWJmMzZj-0-YnJvd3Nlcjo65LiA56qX5YmN56uv-5LiA56qX5YmN56uvdjIuMi4w-L3NpbmdsZS1zZXJ2aWNlLWhhbmRsZS9hbnRlY2VkZW50LXRyaWFs-MTAuMTAwLjIxLjIxNDo4MzAw"
    }
    try:
        resp = rq.get(url, params=params, headers=headers, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        data = resp.json()["data"]
        expired_today = [i for i in data if is_expired(i["promisePreAuditTime"])]
        if not expired_today:
            msg = f"今日没有【{item}】"
            logger.info(msg)
            return msg

        # 方便调试，后期可以删除。打印超期信息
        for i in expired_today:
            logger.info(f"{i['belongAreaName']}-{i['deptName']},{i['projid']} 申请时间：{i['receiveTime']}")
        # 区分县区与市直
        is_sz = lambda i: i["belongAreaName"] == "漳州市"
        sz = [i["deptName"] for i in expired_today if is_sz(i)]
        xq = [i["belongAreaName"] for i in expired_today if not is_sz(i)]
        return distribu_sms(sz, xq, item)
    except Exception:
        logger.exception(f"{item}检查失败")
        __send_check_failure(item)
        raise

@register_task(name="指标系统未完成台账", description="指标系统未完成台账")
def indicator_problem(year: int | None = None):
    target_year = year if year is not None else datetime.now().year
    url = "http://172.17.53.17:9401/swb-indicator/api/hoox/eva/problem/v1/list"
    params = {
        "expandParam": "{\"uam_token\":\"test\"}",
        "currentPageNum": "1",
        "countPerPage": "20",
        "warn": "false",
        "status": "0",
        "beginCreateTime": f"{target_year}-01-01",
        "endCreateTime": "{{today}}"
    }
    headers = {
        "Referer": "http://10.100.19.52:12000/",
        "Uam-Token": "",
    }
    item = "指标系统未完成台账"
    return __get_and_send(item, url, params, headers)

@register_task(name="帮代办待确认", description="帮代办待确认")
def proxy_assistance_applying():
    """帮代办"""
    item = "帮代办待确认"
    url =  "http://10.100.21.68:10600/api/hoox/cmp/hap/offline/v1/apply/applying-list"
    params = {
        "currentPageNum": "1",
        "countPerPage": "100",
        "areaCode": "350600000000",
        "deptId": "2334D13905AB3B56ABB71293A48CCBB5",
        "condition": '{"applyType":""}',
        "expandParam": '{"uam_token":"938aa3e1-b461-4ae9-a44e-743878f50881"}',
    }
    return __get_and_send(item, url, params)

@register_task(name="办不成事待审批", description="办不成事待审批")
def approve_undone_query():
    """办不成事"""
    item = "办不成事待审批"
    url = "http://10.100.21.68:10600/api/hoox/cmp/non/admin/v1/process-steps/approve-undone-query"
    params = {
        "currentPageNum": "1",
        "countPerPage": "100",
        "userId": "33DA34676E90CE6DBFACA6910B4FAEE9",
        "areaCode": "350600000000",
        "expandParam": '{"uam_token":"938aa3e1-b461-4ae9-a44e-743878f50881"}',
    }
    return __get_and_send(item, url, params)

@register_task(name="办不成事待处理", description="办不成事待处理")
def approve_undone_pend():
    """办不成事"""
    item = "办不成事待处理"
    url = "http://10.100.21.68:10600/api/hoox/cmp/non/admin/v1/process-steps/pendHandlelist"
    params = {
        "currentPageNum": "1",
        "countPerPage": "1000",
        "areaCode": "350600000000",
        "expandParam": '{"uam_token": "d41356a5-8de5-4529-a798-afc2df9124dc"}'
    }
    return __get_and_send(item, url, params)

@register_task(name="办不成事待核实", description="办不成事待核实")
def approve_undone_check():
    """办不成事"""
    item = "办不成事待核实"
    url = "http://10.100.21.68:10600/api/hoox/cmp/non/admin/v1/general-info/cmp-non-register-list"
    params = {
        "currentPageNum": "1",
        "countPerPage": "1000",
        "condition": "{\"registerStatus\":\"02\",\"areaCode\":\"350600000000\"}",
        "expandParam": "{\"uam_token\":\"e17b898d-3d61-4098-bd0b-fcae722edb59\"}"
    }
    return __get_and_send(item, url, params)

@register_task(name="省网办指南或绑定问题剩0天", description="省网办指南或绑定问题剩0天")
def service_guide():
    item = "省网办指南或绑定问题剩0天"
    url = f"{SWB_B}smp/app/new/view/service/view.action"
    over_status = ["超期预警（距离超期不足2天）", "未超期", "超期"]
    data = {
        "page": "1",
        "limit": "10000",
        "fn": "table_list",
        "ID": "2334D13905AB3B56ABB71293A48CCBB5",
        "viewUnid": "F4DEB3EF3EFE843EB5DEEB49204D0778",
        "IS_FINISH": "0",
        "IS_OVERDUE": over_status[0],# "超期预警（距离超期不足2天）", "未超期", "超期"
        "QUESTION_TYPE": "",  # 1 办事指南 2 绑定检测报告
    }
    try:
        # 当天到期的
        today = today_str()
        is_today = lambda i: i["OVERDUE_TIME"].startswith(today)
        record = __fetch_and_filter(url, data, "post", is_today)
        if not record:
            msg = f"今日没有【{item}】"
            logger.info(msg)
            return msg

        # 部门属于哪个县区, 市直为空
        dept_ids = [i["DEPTUNID"] for i in record]
        clc = get_db_collection(SWB_ZHANGZHOU_DEPT_TREE)
        dept_county = clc.find({"deptUnid": {"$in": dept_ids}})
        dept_county = {i["deptUnid"]: i.get("县", "") for i in dept_county}

        is_sz = lambda i: dept_county.get(i["DEPTUNID"], "") == ""
        sz = [i["DEPTNAME"] for i in record if is_sz(i)]
        xq = [dept_county[i["DEPTUNID"]] for i in record if not is_sz(i)]
        return distribu_sms(sz, xq, item)
    except Exception:
        logger.exception(f"{item}检查失败")
        __send_check_failure(item)
        raise

def __split_records(records: list[dict], dept_unid_key: str = "DEPTUNID", dept_name_key: str = "DEPTNAME") -> tuple[list, list]:
    """根据记录中的dept_unid将记录分成市直和县区两个list"""
    # 部门属于哪个县区, 市直为空
    dept_ids = [i[dept_unid_key] for i in records]
    clc = get_db_collection(SWB_ZHANGZHOU_DEPT_TREE)
    dept_county = clc.find({"deptUnid": {"$in": dept_ids}})
    dept_county = {i["deptUnid"]: i.get("县", "") for i in dept_county}

    is_sz = lambda i: dept_county.get(i[dept_unid_key], "") == ""
    # 市直返回部门名称，县区返回县称
    sz = [i[dept_name_key] for i in records if is_sz(i)]
    xq = [dept_county[i[dept_unid_key]] for i in records if not is_sz(i)]
    return sz, xq

@register_task(name="省网办一件事指南问题剩0天", description="省网办一件事指南问题剩0天")
def yjs_service_guide_problem():
    item = "省网办一件事指南问题剩0天"
    url = f"{SWB_B}smp/directory/jsp/onething/check/checkListData.jsp"
    data = {
      "page": "1",
      "limit": "1000",
      "questionType": "5",
      "deptId": "2334D13905AB3B56ABB71293A48CCBB5",
      "isFinish": "0",
      "isOverdue": "",
      "startTime": "",
      "endTime": "",
      "keyword": ""
    }
    try:
        # 当天到期的
        today = today_str()
        is_today = lambda i: i["overdue_time"].startswith(today)
        records = __fetch_and_filter(url, data, "post", is_today)
        if not records:
            msg = f"今日没有【{item}】"
            logger.info(msg)
            return msg
        sz, xq = __split_records(records, "deptunid", "deptname")
        return distribu_sms(sz, xq, item)
    except Exception:
        logger.exception(f"{item}检查失败")
        __send_check_failure(item)
        raise

if __name__ == "__main__":
    yjs_service_guide_problem()
    #pass
