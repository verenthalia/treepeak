"""Import only saved chart inputs from original ZIP, matching model runs in remote DW.
Run locally after DW data has been restored; does not import accounts or ETL history.
"""
import argparse
import json
import re
from zipfile import ZipFile
from config import CLOUD_MODE
from db import read_cluster_runs
from cloud_storage import read_payload, write_payload

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive')
    args = parser.parse_args()
    if not CLOUD_MODE:
        raise SystemExit('Set TREEPEAK_CLOUD=true in local .env first.')
    valid = set(read_cluster_runs().model_run_id.astype(str))
    count = 0
    with ZipFile(args.archive) as z:
        for path in z.namelist():
            match = re.fullmatch(r'source_code_skripsi/\.private/cluster_charts/([0-9a-fA-F]{32})\.json', path)
            if not match or match[1] not in valid:
                continue
            key = 'chart:'+match[1]
            if read_payload(key) is not None:
                continue
            payload = json.loads(z.read(path))
            if not all(isinstance(payload.get(k), dict) and {'columns','data'} <= payload[k].keys()
                       for k in ('scores','scaled','annual')):
                raise ValueError('Invalid chart archive: '+path)
            write_payload(key, payload)
            count += 1
    print(f'{count} matching chart archives imported.')
