import logging
from logging.handlers import RotatingFileHandler
from enum import Enum

import json5
import requests as rq

from app.registry import register_task
from tasks.config import LOG_PATH
from tasks.const import SWB_B, SWB_ZHANGZHOU_DEPT_TREE, DATE_FMT
from tasks.mongo import initialize_collection


logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)
if not any(isinstance(h, RotatingFileHandler) for h in logger.handlers):
    try:
        _file_handler = RotatingFileHandler(
            LOG_PATH / "dept.log",
            mode="a",
            maxBytes=5 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
        _file_handler.setLevel(logging.INFO)
        _file_handler.setFormatter(logging.Formatter("%(asctime)s - %(message)s", datefmt=DATE_FMT))
        logger.addHandler(_file_handler)
    except OSError as exc:
        logger.warning("无法初始化 dept.log 文件日志: %s", exc)

class ZONE_LEVEL(str, Enum):
    CITY = "市"
    COUNTY = "县"
    TOWN = "镇"
    VILLAGE = "村"



def get_dept_tree_l1(_id: str = "2334D13905AB3B56ABB71293A48CCBB5") -> list:
    """获取部门列表，只获取一层

    Args:
        id (str, optional): _description_. Defaults to "2334D13905AB3B56ABB71293A48CCBB5".

    Returns:
        list: _description_
    """
    url = f"{SWB_B}smp/app/new/view/menu/layuitree.action?class=com.linewell.tree.impl.DeptTreeByDept&myTreeType=1&dept_unid=88001"
    resp = rq.post(url=url, data={"id": _id})
    return json5.loads(resp.text)


def get_dept_in_city_and_county(_id: str = "2334D13905AB3B56ABB71293A48CCBB5") -> list:
    """只提取市直和县直的单位"""
    l1 = get_dept_tree_l1(_id)
    ret = []
    for item in l1:
        logger.info(f"正在获取{item['name']}本级直属单位")
        # 县级, 市直与县级同级，县直为县级的子级
        __id, __name = item["id"], item["name"]
        l2 = get_dept_tree_l1(__id)
        if __name != "漳州市直":
            __id = l2[0]["id"]
            __name = l2[0]["name"]
            l2 = get_dept_tree_l1(__id)
        l2 = [{**i, "parent_name": __name, "parent_id": __id} for i in l2]
        ret += l2
    return ret


def get_dept_tree(
    id: str = "2334D13905AB3B56ABB71293A48CCBB5",
    level: int = 1,
    hierachy: dict | None= None,
    parent: dict | None = None,
) -> list:
    if parent is None: parent = {}
    if hierachy is None:
        hierachy={
            ZONE_LEVEL.CITY: "漳州市",
            ZONE_LEVEL.COUNTY: "",
            ZONE_LEVEL.TOWN: "",
            ZONE_LEVEL.VILLAGE: "",
        }
    zone_level = {
        0: ZONE_LEVEL.CITY,
        1: ZONE_LEVEL.COUNTY,
        2: ZONE_LEVEL.TOWN,
        3: ZONE_LEVEL.VILLAGE,
    }
    data = get_dept_tree_l1(id)
    ret = []
    for item in data:
        for i in range(level, 4):
            hierachy[zone_level[i]] = ""
        unid, name = item["id"], item["name"]
        logger.info(f"正在获取{name}")
        in_zhi = parent.get("name", "").endswith("直")
        # 市直、县直的部门不再展开
        if item.get("spread", False) and not in_zhi:
            if not name.endswith("直"):  # 市直 县直  区直
                hierachy[zone_level[level]] = name
            ret += get_dept_tree(
                item["id"],
                level=level + 1,
                hierachy=hierachy,
                parent=item,
            )
        else:
            ret.append({**hierachy, "部门名称": name, "deptUnid": unid})
    return ret



@register_task(name="缓存全市部门表", description="缓存全市部门表")
def cache_zhangzhou_dept_tree():
    hierachy = {
        ZONE_LEVEL.CITY: "漳州市",
        ZONE_LEVEL.COUNTY: "",
        ZONE_LEVEL.TOWN: "",
        ZONE_LEVEL.VILLAGE: "",
    }
    data = get_dept_tree(
        id="2334D13905AB3B56ABB71293A48CCBB5",
        level=1,
        hierachy=hierachy,
    )
    with initialize_collection(SWB_ZHANGZHOU_DEPT_TREE) as clc:
        clc.insert_many(data)

if __name__ == "__main__":
    pass
