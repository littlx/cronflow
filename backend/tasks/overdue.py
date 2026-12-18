"""每日超期检查与短信提醒任务。

统一流程:
1. `_check_guard` 包裹任务主体，异常时记录日志、发送检测失败短信并继续抛出；
2. `_fetch_and_filter` / `_request_json` 统一外部接口请求与当天到期筛选；
3. `_split_sz_xq` / `_split_by_dept_tree` 将记录拆分为市直与县区；
4. `distribu_sms` 统一分发明细短信。
"""
from __future__ import annotations

import os
from collections import Counter
from contextlib import contextmanager
from datetime import datetime
from typing import Callable

import requests as rq

from app.registry import register_task
from tasks import storage
from tasks.config import REQUEST_TIMEOUT
from tasks.const import (
    DEPT_ROOT_ID,
    OVER_STATUS_WARNING,
    SWB_B,
)
from tasks.task_logging import get_task_logger
from tasks.util import now_str, send_sms, today_str

SIGN = "业务一科机器人"
YK_SMS_RECEIVER = os.environ.get("YK_SMS_RECEIVER", "")
EK_SMS_RECEIVER = os.environ.get("EK_SMS_RECEIVER", "")

logger = get_task_logger(__name__)


# ---------- 通用辅助 ----------

def is_expired(date_str: str, date_fmt: str = "%Y-%m-%d") -> bool:
    """判断给定日期是否已过期（包括今天）。"""
    target_date = datetime.strptime(date_str, date_fmt).date()
    return target_date <= datetime.now().date()


def get_win_leader_tel(dept: str) -> str | None:
    """读取部门的窗口负责人手机号码。"""
    try:
        return storage.get_win_leader_tel(dept)
    except Exception as exc:
        logger.warning("查询窗口负责人电话失败(%s): %s", dept, exc)
        return None


@contextmanager
def _check_guard(item: str, is_sz: bool = False):
    """任务异常时统一发送检测失败提醒。"""
    try:
        yield
    except Exception:
        logger.exception("%s检查失败", item)
        _send_check_failure(item, is_sz)
        raise


def _empty_message(item: str) -> str:
    msg = f"今日没有【{item}】"
    logger.info(msg)
    return msg


def _request_json(
    method: str,
    url: str,
    *,
    params: dict | None = None,
    data: dict | None = None,
    headers: dict | None = None,
) -> dict:
    """发起 GET/POST 请求并返回 JSON，统一超时与状态码检查。"""
    method = method.lower()
    if method not in ("get", "post"):
        raise ValueError(f"不支持的请求方法: {method}")
    resp = rq.request(
        method.upper(),
        url,
        params=params,
        data=data,
        headers=headers,
        timeout=REQUEST_TIMEOUT,
    )
    resp.raise_for_status()
    return resp.json()


def _fetch_and_filter(url: str, data: dict, method: str, is_today: Callable[[dict], bool]) -> list[dict]:
    """从省网办获取超期提示记录并筛选出今天到期。"""
    if method.lower() == "get":
        result = _request_json("get", url, params=data)
    else:
        result = _request_json("post", url, data=data)
    if result["count"] == 0:
        return []
    return [i for i in result["data"] if is_today(i)]


def _today_matcher(field: str) -> Callable[[dict], bool]:
    """返回判断记录指定日期字段是否以今天开头的谓词。"""
    today = today_str()
    return lambda record: record[field].startswith(today)


def _split_sz_xq(records: list[dict], area_key: str, dept_key: str) -> tuple[list[str], list[str]]:
    """按记录中的区域字段拆分市直与县区。"""
    is_sz = lambda i: i[area_key] == "漳州市"
    sz = [i[dept_key] for i in records if is_sz(i)]
    xq = [i[area_key] for i in records if not is_sz(i)]
    return sz, xq


def _split_by_dept_tree(
    records: list[dict],
    dept_unid_key: str = "DEPTUNID",
    dept_name_key: str = "DEPTNAME",
) -> tuple[list[str], list[str]]:
    """根据部门树将记录拆分为市直与县区：市直返回部门名，县区返回县名。"""
    dept_ids = [i[dept_unid_key] for i in records]
    dept_county = storage.get_dept_counties(dept_ids)

    is_sz = lambda i: dept_county.get(i[dept_unid_key], "") == ""
    sz = [i[dept_name_key] for i in records if is_sz(i)]
    xq = [dept_county[i[dept_unid_key]] for i in records if not is_sz(i)]
    return sz, xq


# ---------- 短信发送 ----------

def _send_sms(receiver: str, content: str) -> None:
    logger.info("给%s发送短信: %s", receiver, content)
    send_sms(receiver, content)


def _send_summary(receiver: str, dept_list: list[str], item: str) -> None:
    """短信提醒业务一、二科工作人员，今日到期情况。"""
    item_counter = Counter(dept_list)
    detail = ",".join(f"{dept}{count}条" for dept, count in item_counter.items())
    content = f"【{item}】截止{now_str()}共有{len(dept_list)}条: {detail}。[{SIGN}]"
    _send_sms(receiver, content)


def _send_win_leader(dept_list: list[str], item: str) -> None:
    """短信提醒市直窗口负责人。"""
    dept_counter = Counter(dept_list)
    not_found = []
    for dept, count in dept_counter.items():
        receiver = get_win_leader_tel(dept)
        if not receiver:
            not_found.append(dept)
            continue
        msg = f"{dept}窗口，系统检测到你们有{count}条「{item}」问题，须于今日处理完毕。[{SIGN}]"
        _send_sms(receiver, msg)
    # 通知一科工作人员窗口电话找不到
    if not_found:
        msg = f"程序找不到{','.join(not_found)}窗口负责人手机号码，请自行通知「{item}」。[{SIGN}]"
        _send_sms(YK_SMS_RECEIVER, msg)


def _send_check_failure(item: str, is_sz: bool = False) -> None:
    """短信提醒业务一、二科工作人员，此次程序检测失败，须自行前往查看。"""
    msg = f"【{item}】检测失败，请自行查看。[{SIGN}]"
    _send_sms(YK_SMS_RECEIVER, msg)
    if not is_sz:
        _send_sms(EK_SMS_RECEIVER, msg)


def _get_and_send(item: str, url: str, params: dict, headers: dict | None = None) -> str:
    """一些通用的市直超期查询模板代码。"""
    try:
        ret = _request_json("get", url, params=params, headers=headers)
        total = ret["recordsTotal"]
        if total == 0:
            msg = f"今日没有【{item}】: {ret.get('message', '未知错误')}"
            logger.info(msg)
            return msg
        tmpl = f"【{item}】截止{now_str()}共有{total}条待处理。[{SIGN}]"
        _send_sms(YK_SMS_RECEIVER, tmpl)
        return tmpl
    except Exception:
        logger.exception("%s检查失败", item)
        _send_check_failure(item, True)
        raise


def distribu_sms(sz_depts: list[str], xq_list: list[str], item: str, send_sz_dept: bool = True) -> str:
    """对检测结果进行短信分发。

    :param send_sz_dept: 是否把短信分发到市直部门
    """
    if sz_depts:
        _send_summary(YK_SMS_RECEIVER, sz_depts, item)
        if send_sz_dept:
            _send_win_leader(sz_depts, item)
    if xq_list:
        _send_summary(EK_SMS_RECEIVER, xq_list, item)
    return f"【{item}】市直 {len(sz_depts)} 条，县区 {len(xq_list)} 条"


def _run_daily_post(
    item: str,
    url: str,
    data: dict,
    date_field: str,
    split_records: Callable[[list[dict]], tuple[list[str], list[str]]],
    send_sz_dept: bool = True,
) -> str:
    """当天到期记录通用检查流程：请求 -> 筛选 -> 拆分 -> 分发短信。"""
    with _check_guard(item):
        records = _fetch_and_filter(url, data, "post", _today_matcher(date_field))
        if not records:
            return _empty_message(item)
        sz, xq = split_records(records)
        return distribu_sms(sz, xq, item, send_sz_dept=send_sz_dept)


# ---------- 注册任务 ----------

@register_task(name="省网办标准化目录未绑定未登记剩0天", description="省网办标准化目录未绑定未登记剩0天")
def directory_bind():
    """检查省网办标准化目录未绑定未登记当天到期记录。"""
    item = "省网办标准化目录未绑定未登记剩0天"
    url = f"{SWB_B}smp/directory/jsp/service/view.action"
    data = {
        "page": "1",
        "limit": "10000",
        "fn": "table_list",
        "ID": DEPT_ROOT_ID,
        "viewUnid": "F4DEB3EF3EFE843EB5DEEB49204D07A1",
        "SEA_ITEMSTATUS": "0",  # '未修复': '0', '已修复': '1'
        "SEA_CHAOQI": OVER_STATUS_WARNING,  # "超期预警（距离超期不足2天）", "未超期", "超期"
    }
    return _run_daily_post(
        item,
        url,
        data,
        "ITEM_ENDTIME",
        lambda records: _split_sz_xq(records, "ITEM_AREANAME", "DIR_DEPTNAME"),
        send_sz_dept=False,
    )


@register_task(name="省网办预审剩0天", description="省网办预审剩0天")
def preaudit():
    """20260227 省网办启动新模块--省统一收件系统（原一窗受理平台）。"""
    item = "省网办预审剩0天"
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:147.0) Gecko/20100101 Firefox/147.0",
        "Host": "10.100.21.214:8300",
        "Referer": "http://10.100.21.214:8300/",
        "Origin": "http://10.100.21.214:8300",
        "Content-Language": "zh-CN",
    }
    params = {
        "expandParam": '{"uam_token":"SWB@@@@4e7187a9-16d1-43b5-8bb2-adcd934ac050","menuId":"1846098725212348418"}',
        "currentPageNum": "1",
        "countPerPage": "1000",
        "handleState": "3",
        "condition": '{"belongAreaCode":"3506"}',
        # "condition": '{"areaCode":"350600000000"}'  # 只有市直
    }
    url = "http://172.17.53.17:9401/swb-preaduit/api/hoox/owp/declare/single/v1/online/web-audit-list"

    with _check_guard(item):
        result = _request_json("get", url, params=params, headers=headers)
        expired_today = [i for i in result["data"] if is_expired(i["promisePreAuditTime"])]
        if not expired_today:
            return _empty_message(item)

        # 方便调试，后期可以删除。打印超期信息
        for i in expired_today:
            logger.info("%s-%s,%s 申请时间：%s", i["belongAreaName"], i["deptName"], i["projid"], i["receiveTime"])
        sz, xq = _split_sz_xq(expired_today, "belongAreaName", "deptName")
        print(sz)
        #return distribu_sms(sz, xq, item)


@register_task(name="指标系统未完成台账", description="指标系统未完成台账")
def indicator_problem(year: int | None = None):
    target_year = year if year is not None else datetime.now().year
    url = "http://172.17.53.17:9401/swb-indicator/api/hoox/eva/problem/v1/list"
    params = {
        "expandParam": '{"uam_token":"test"}',
        "currentPageNum": "1",
        "countPerPage": "20",
        "warn": "false",
        "status": "0",
        "beginCreateTime": f"{target_year}-01-01",
        "endCreateTime": "{{today}}",
    }
    headers = {
        "Referer": "http://10.100.19.52:12000/",
        "Uam-Token": "",
    }
    item = "指标系统未完成台账"
    return _get_and_send(item, url, params, headers)


@register_task(name="帮代办待确认", description="帮代办待确认")
def proxy_assistance_applying():
    """帮代办。"""
    item = "帮代办待确认"
    url = "http://10.100.21.68:10600/api/hoox/cmp/hap/offline/v1/apply/applying-list"
    params = {
        "currentPageNum": "1",
        "countPerPage": "100",
        "areaCode": "350600000000",
        "deptId": DEPT_ROOT_ID,
        "condition": '{"applyType":""}',
        "expandParam": '{"uam_token":"938aa3e1-b461-4ae9-a44e-743878f50881"}',
    }
    return _get_and_send(item, url, params)


@register_task(name="办不成事待审批", description="办不成事待审批")
def approve_undone_query():
    """办不成事。"""
    item = "办不成事待审批"
    url = "http://10.100.21.68:10600/api/hoox/cmp/non/admin/v1/process-steps/approve-undone-query"
    params = {
        "currentPageNum": "1",
        "countPerPage": "100",
        "userId": "33DA34676E90CE6DBFACA6910B4FAEE9",
        "areaCode": "350600000000",
        "expandParam": '{"uam_token":"938aa3e1-b461-4ae9-a44e-743878f50881"}',
    }
    return _get_and_send(item, url, params)


@register_task(name="办不成事待处理", description="办不成事待处理")
def approve_undone_pend():
    """办不成事。"""
    item = "办不成事待处理"
    url = "http://10.100.21.68:10600/api/hoox/cmp/non/admin/v1/process-steps/pendHandlelist"
    params = {
        "currentPageNum": "1",
        "countPerPage": "1000",
        "areaCode": "350600000000",
        "expandParam": '{"uam_token": "d41356a5-8de5-4529-a798-afc2df9124dc"}',
    }
    return _get_and_send(item, url, params)


@register_task(name="办不成事待核实", description="办不成事待核实")
def approve_undone_check():
    """办不成事。"""
    item = "办不成事待核实"
    url = "http://10.100.21.68:10600/api/hoox/cmp/non/admin/v1/general-info/cmp-non-register-list"
    params = {
        "currentPageNum": "1",
        "countPerPage": "1000",
        "condition": '{"registerStatus":"02","areaCode":"350600000000"}',
        "expandParam": '{"uam_token":"e17b898d-3d61-4098-bd0b-fcae722edb59"}',
    }
    return _get_and_send(item, url, params)


@register_task(name="省网办指南或绑定问题剩0天", description="省网办指南或绑定问题剩0天")
def service_guide():
    """检查省网办指南或绑定问题当天到期记录。"""
    item = "省网办指南或绑定问题剩0天"
    url = f"{SWB_B}smp/app/new/view/service/view.action"
    data = {
        "page": "1",
        "limit": "10000",
        "fn": "table_list",
        "ID": DEPT_ROOT_ID,
        "viewUnid": "F4DEB3EF3EFE843EB5DEEB49204D0778",
        "IS_FINISH": "0",
        "IS_OVERDUE": OVER_STATUS_WARNING,  # "超期预警（距离超期不足2天）", "未超期", "超期"
        "QUESTION_TYPE": "",  # 1 办事指南 2 绑定检测报告
    }
    return _run_daily_post(
        item,
        url,
        data,
        "OVERDUE_TIME",
        lambda records: _split_by_dept_tree(records, "DEPTUNID", "DEPTNAME"),
    )


@register_task(name="省网办一件事指南问题剩0天", description="省网办一件事指南问题剩0天")
def yjs_service_guide_problem():
    """检查省网办一件事指南问题当天到期记录。"""
    item = "省网办一件事指南问题剩0天"
    url = f"{SWB_B}smp/directory/jsp/onething/check/checkListData.jsp"
    data = {
        "page": "1",
        "limit": "1000",
        "questionType": "5",
        "deptId": DEPT_ROOT_ID,
        "isFinish": "0",
        "isOverdue": "",
        "startTime": "",
        "endTime": "",
        "keyword": "",
    }
    return _run_daily_post(
        item,
        url,
        data,
        "overdue_time",
        lambda records: _split_by_dept_tree(records, "deptunid", "deptname"),
    )


if __name__ == "__main__":
    preaudit()
