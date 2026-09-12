import pymysql
from dbutils.pooled_db import PooledDB
from contextlib import contextmanager
from ikb.core.config import settings
from ikb.core.exceptions import DatabaseException
import logging

logger = logging.getLogger(__name__)

connection_pool = None

def _parse_db_url():
    url = settings.DATABASE_URL
    # 格式: mysql+pymysql://user:password@host:port/dbname?params
    prefix, rest = url.split("://", 1)
    user_pass, host_db = rest.split("@", 1)
    user, pwd = user_pass.split(":", 1)
    host_port, db = host_db.split("/", 1)
    if "?" in db:
        db, _ = db.split("?", 1)
    if ":" in host_port:
        host, port = host_port.split(":", 1)
    else:
        host = host_port
        port = 3306
    return {
        "host": host,
        "port": int(port),
        "user": user,
        "password": pwd,
        "db": db,
        "charset": "utf8mb4"
    }

def init_pool():
    global connection_pool
    try:
        cfg = _parse_db_url()
        connection_pool = PooledDB(
            creator=pymysql,
            maxconnections=10,
            mincached=2,
            maxcached=5,
            blocking=True,
            **cfg
        )
        logger.info("MySQL connection pool initialized")
    except Exception as e:
        logger.error(f"Failed to init MySQL pool: {e}")
        raise DatabaseException("Database initialization failed")

def get_connection():
    if connection_pool is None:
        init_pool()
    return connection_pool.connection()

def release_connection(conn):
    if conn:
        conn.close()

@contextmanager
def get_db():
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        release_connection(conn)