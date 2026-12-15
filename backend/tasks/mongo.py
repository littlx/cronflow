from contextlib import contextmanager
import os
from functools import lru_cache

from pymongo import MongoClient
from pymongo.collection import Collection

from tasks.util import now_str


@lru_cache(maxsize=1)
def get_db_client() -> MongoClient:
    """返回复用的 MongoClient 单例，配置连接与选主超时避免长时间阻塞。"""
    timeout_ms = int(os.environ.get("MONGO_TIMEOUT_MS", "5000"))
    return MongoClient(
        host=os.environ.get("MONGO_HOST", "localhost"),
        port=int(os.environ.get("MONGO_PORT", "27017")),
        username=os.environ.get("MONGO_INITDB_ROOT_USERNAME"),
        password=os.environ.get("MONGO_INITDB_ROOT_PASSWORD"),
        authSource="admin",
        serverSelectionTimeoutMS=timeout_ms,
        connectTimeoutMS=timeout_ms,
        socketTimeoutMS=timeout_ms,
    )


def get_database():
    db_client = get_db_client()
    return db_client[os.environ.get("MONGO_INITDB_DATABASE", "test")]


def get_db_collection(collection_name: str = "matter_baes_info") -> Collection:
    database = get_database()
    return database[collection_name]

def upsert(collection: Collection | str, filter: dict, update: dict):
    if type(collection) == str:
        collection = get_db_collection(collection)
    collection.replace_one(filter, update, upsert=True)


@contextmanager
def initialize_collection(collection: str | Collection):
    """这个删除原有数据库"""
    if type(collection) == str:
        collection = get_db_collection(collection)
    collection.drop()

    yield collection

    filter = {"collection_name": collection.name}
    update = {"initialize_time": now_str(), **filter}
    upsert("last_refresh_time", filter, update)
