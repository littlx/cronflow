import os
from functools import lru_cache

from pymongo import MongoClient
from pymongo.collection import Collection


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
