"""任务文件日志 — 与前端「执行日志 -> 文件日志」页面联动的滚动日志。

用法:
    from tasks.task_logging import get_task_logger

    logger = get_task_logger(__name__)
    logger.info("...")

日志文件名为模块名的最后一段 + `.log`（如 `tasks.dept` -> `dept.log`），
写入 tasks.config.LOG_PATH，单文件 5MB、保留 5 个备份。
"""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from tasks.config import LOG_PATH
from tasks.const import DATE_FMT

_MAX_BYTES = 5 * 1024 * 1024
_BACKUP_COUNT = 5
_FORMAT = logging.Formatter("%(asctime)s - %(message)s", datefmt=DATE_FMT)


def get_task_logger(name: str) -> logging.Logger:
    """获取带滚动文件 handler 的任务 logger（重复调用不会重复添加 handler）。"""
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    if not any(isinstance(h, RotatingFileHandler) for h in logger.handlers):
        filename = f"{name.rsplit('.', 1)[-1]}.log"
        try:
            handler = RotatingFileHandler(
                Path(LOG_PATH) / filename,
                mode="a",
                maxBytes=_MAX_BYTES,
                backupCount=_BACKUP_COUNT,
                encoding="utf-8",
            )
            handler.setLevel(logging.INFO)
            handler.setFormatter(_FORMAT)
            logger.addHandler(handler)
        except OSError as exc:
            logger.warning("无法初始化 %s 文件日志: %s", filename, exc)
    return logger
