"""Local persistent ETL staging & run history, without adding SQL tables.

Manual source corrections are *not* warehouse facts.  They are source-grain
replacements applied by etl.prepare_sources(manuals=...) only during a later
Extract/Transform/Load.  The original source uploads are never rewritten.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import tempfile
from typing import Any

import pandas as pd
from config import BASE_DIR, YEARS, DRIVER_MAP, ASIA_STUDY_COUNTRIES, CLOUD_MODE

LOCAL_DIR = BASE_DIR / '.private'
MANUAL_RECORDS = LOCAL_DIR / 'etl_manual_records.json'
ETL_HISTORY = LOCAL_DIR / 'etl_history.json'
SOURCE_TYPES = ('drivers', 'carbon', 'export')


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _read_list(path: Path) -> list[dict]:
    if CLOUD_MODE and path in (MANUAL_RECORDS, ETL_HISTORY):
        from cloud_storage import read_payload
        result = read_payload(path.stem, [])
    else:
        if not path.exists():
            return []
        with path.open('r', encoding='utf-8') as f:
            result = json.load(f)
    if not isinstance(result, list) or not all(isinstance(item, dict) for item in result):
        raise ValueError(f'Format berkas lokal tidak valid: {path.name}')
    return result


def _write_list(path: Path, records: list[dict]) -> None:
    """Atomic write and restricted permissions, same local-private approach as auth.py."""
    if CLOUD_MODE and path in (MANUAL_RECORDS, ETL_HISTORY):
        from cloud_storage import write_payload
        write_payload(path.stem, records)
        return
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temporary = tempfile.mkstemp(prefix='.etl_', dir=str(path.parent))
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(records, stream, indent=2, ensure_ascii=False, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def read_manual_records(path: Path = MANUAL_RECORDS) -> list[dict]:
    return _read_list(path)


def validate_manual_record(record: dict) -> dict:
    """National export key; subnational source keys for Drivers/Carbon."""
    dataset = str(record.get('dataset', '')).strip()
    if dataset not in SOURCE_TYPES:
        raise ValueError('Dataset harus drivers, carbon, atau export.')
    country = str(record.get('country', '')).strip()
    if country not in ASIA_STUDY_COUNTRIES:
        raise ValueError('Negara harus termasuk 38 negara studi yang sudah diselaraskan.')
    year = int(record.get('year_id', -1))
    if year not in YEARS:
        raise ValueError('Tahun harus di antara 2001 dan 2024.')
    value = float(record.get('metric_value', float('nan')))
    if not math.isfinite(value) or value < 0:
        raise ValueError('Nilai harus nonnegatif dan finite. NULL bukan nol.')
    region = str(record.get('subnational1', '')).strip() if dataset != 'export' else ''
    if dataset != 'export' and not region:
        raise ValueError('Subnational 1 harus diisi persis sesuai nama wilayah pada berkas GFW.')
    driver = str(record.get('driver', '')).strip() if dataset == 'drivers' else ''
    if dataset == 'drivers' and driver not in DRIVER_MAP:
        raise ValueError('Kategori Drivers tidak sesuai daftar GFW.')
    # Optional for compatibility with manual records created by older UI versions.
    # Removing these UI inputs must not prevent staging corrections for ETL.
    reference = str(record.get('source_reference') or '').strip()
    note = str(record.get('verification_note') or '').strip()
    return {
        'dataset': dataset, 'country': country, 'subnational1': region,
        'year_id': year, 'metric_value': value, 'driver': driver,
        'threshold': 30 if dataset == 'drivers' else None,
        'source_reference': reference, 'verification_note': note,
        'updated_at': str(record.get('updated_at') or utc_now()),
    }


def manual_key(record: dict) -> tuple:
    return (record['dataset'], record['country'], record['subnational1'],
            int(record['year_id']), record.get('driver', ''))


def stage_manual_record(record: dict, path: Path = MANUAL_RECORDS) -> bool:
    """UPSERT a source-grain correction, never touch fact tables here."""
    clean = validate_manual_record(record)
    current = read_manual_records(path)
    key = manual_key(clean)
    found = any(manual_key(old) == key for old in current)
    next_records = [old for old in current if manual_key(old) != key] + [clean]
    _write_list(path, next_records)
    return found


def delete_manual_record(key: tuple, path: Path = MANUAL_RECORDS) -> bool:
    current = read_manual_records(path)
    remaining = [r for r in current if manual_key(r) != key]
    if len(current) == len(remaining):
        return False
    _write_list(path, remaining)
    return True


def manual_dataframe(records: list[dict]) -> pd.DataFrame | None:
    if not records:
        return None
    validated = [validate_manual_record(record) for record in records]
    keys = [manual_key(record) for record in validated]
    if len(keys) != len(set(keys)):
        raise ValueError('Terdapat kunci koreksi manual ganda.')
    # etl.prepare_sources validates and applies these keys to the source grain.
    return pd.DataFrame(validated)


def manual_signature(records: list[dict]) -> str:
    serialized = json.dumps(records, sort_keys=True, ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(serialized.encode('utf-8')).hexdigest()


def read_history(path: Path = ETL_HISTORY) -> list[dict]:
    return _read_list(path)


def append_history(entry: dict, path: Path = ETL_HISTORY) -> None:
    current = read_history(path)
    new_item = {'timestamp': utc_now(), **entry}
    _write_list(path, [new_item] + current[:199])
