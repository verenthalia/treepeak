"""Operational storage in a separate MySQL schema, never in the 7-table DW."""
import json
from functools import lru_cache
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from config import DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME, AUTH_DB_NAME, db_connect_args

@lru_cache(maxsize=1)
def engine():
    if not AUTH_DB_NAME or AUTH_DB_NAME == DB_NAME:
        raise RuntimeError('AUTH_DB_NAME must name a separate operational database.')
    return create_engine(URL.create('mysql+pymysql', username=DB_USER,
        password=DB_PASSWORD, host=DB_HOST, port=DB_PORT, database=AUTH_DB_NAME,
        query={'charset':'utf8mb4'}), pool_pre_ping=True, pool_recycle=280,
        connect_args=db_connect_args())

def read_payload(key, default=None):
    with engine().connect() as con:
        value = con.execute(text('SELECT payload FROM app_payload WHERE storage_key=:k'), {'k':key}).scalar_one_or_none()
    return default if value is None else json.loads(value)

def write_payload(key, payload):
    value = json.dumps(payload, ensure_ascii=False, allow_nan=False)
    with engine().begin() as con:
        con.execute(text('''INSERT INTO app_payload(storage_key,payload) VALUES(:k,:v)
            ON DUPLICATE KEY UPDATE payload=:v'''), {'k':key,'v':value})
