"""漳州市部门树抓取与缓存任务。"""
from __future__ import annotations

from enum import Enum

import json5
import requests as rq

from app.registry import register_task
from tasks.config import REQUEST_TIMEOUT
from tasks.const import DEPT_ROOT_ID, SWB_B
from tasks.storage import replace_dept_tree
from tasks.task_logging import get_task_logger

logger = get_task_logger(__name__)


class ZoneLevel(str, Enum):
    """行政区划层级（用于组装部门层级字典的键）。"""

    CITY = "市"
    COUNTY = "县"
    TOWN = "镇"
    VILLAGE = "村"


_LEVELS = (ZoneLevel.CITY, ZoneLevel.COUNTY, ZoneLevel.TOWN, ZoneLevel.VILLAGE)


def _default_hierarchy() -> dict[ZoneLevel, str]:
    return {
        ZoneLevel.CITY: "漳州市",
        ZoneLevel.COUNTY: "",
        ZoneLevel.TOWN: "",
        ZoneLevel.VILLAGE: "",
    }


def get_dept_tree_l1(_id: str = DEPT_ROOT_ID) -> list[dict]:
    """获取指定部门节点的下一层部门列表。"""
    url = (
        f"{SWB_B}smp/app/new/view/menu/layuitree.action"
        "?class=com.linewell.tree.impl.DeptTreeByDept&myTreeType=1&dept_unid=88001"
    )
    resp = rq.post(url, data={"id": _id}, timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()
    return json5.loads(resp.text)


def get_dept_in_city_and_county(_id: str = DEPT_ROOT_ID) -> list[dict]:
    """只提取市直和县直的单位。"""
    l1 = get_dept_tree_l1(_id)
    ret = []
    for item in l1:
        dept_id, dept_name = item["id"], item["name"]
        logger.info("正在获取%s本级直属单位", dept_name)
        # 县级, 市直与县级同级，县直为县级的子级
        children = get_dept_tree_l1(dept_id)
        if dept_name != "漳州市直":
            first = children[0]
            dept_id, dept_name = first["id"], first["name"]
            children = get_dept_tree_l1(dept_id)
        ret += [{**i, "parent_name": dept_name, "parent_id": dept_id} for i in children]
    return ret


def get_dept_tree(
    id: str = DEPT_ROOT_ID,
    level: int = 1,
    hierarchy: dict[ZoneLevel, str] | None = None,
    parent: dict | None = None,
) -> list[dict]:
    """递归展开部门树，返回 {市/县/镇/村, 部门名称, deptUnid} 扁平列表。"""
    parent = parent or {}
    hierarchy = dict(hierarchy) if hierarchy is not None else _default_hierarchy()

    data = get_dept_tree_l1(id)
    ret = []
    for item in data:
        for i in range(level, len(_LEVELS)):
            hierarchy[_LEVELS[i]] = ""
        unid, name = item["id"], item["name"]
        logger.info("正在获取%s", name)
        in_zhi = parent.get("name", "").endswith("直")
        # 市直、县直的部门不再展开
        if item.get("spread", False) and not in_zhi:
            if not name.endswith("直"):  # 市直 县直 区直
                hierarchy[_LEVELS[level]] = name
            ret += get_dept_tree(
                item["id"],
                level=level + 1,
                hierarchy=hierarchy,
                parent=item,
            )
        else:
            ret.append({**hierarchy, "部门名称": name, "deptUnid": unid})
    return ret


@register_task(name="缓存全市部门表", description="缓存全市部门表")
def cache_zhangzhou_dept_tree() -> dict:
    """抓取全市部门树并重建 SQLite dept_tree 缓存表。"""
    data = get_dept_tree(id=DEPT_ROOT_ID, level=1, hierarchy=_default_hierarchy())
    records = [
        {
            "dept_unid": r["deptUnid"],
            "city": r.get(ZoneLevel.CITY, ""),
            "county": r.get(ZoneLevel.COUNTY, ""),
            "town": r.get(ZoneLevel.TOWN, ""),
            "village": r.get(ZoneLevel.VILLAGE, ""),
            "dept_name": r["部门名称"],
        }
        for r in data
    ]
    inserted = replace_dept_tree(records)
    return {"inserted": inserted}
