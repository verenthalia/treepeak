"""Three shared dimensions, three source facts, one country-level clustering result."""
from __future__ import annotations
import pandas as pd
import hashlib
import uuid
import numpy as np
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from config import DB_HOST,DB_PORT,DB_USER,DB_PASSWORD,DB_NAME, YEARS,DRIVER_MAP, COUNTRY_ALIAS,ISO3, ASIA_STUDY_COUNTRIES, db_connect_args
import pycountry

# Ringkasan 9 indikator per negara; bukan fitur Z-score input K-Means.
PROFILE_DRIVER_FIELDS = [f'{d}_total_ha' for d in DRIVER_MAP.values()]
PROFILE_VALUE_FIELDS = PROFILE_DRIVER_FIELDS + ['carbon_total_mg_co2e', 'export_total_1000_usd']
PROFILE_ALL_FIELDS = PROFILE_VALUE_FIELDS + ['dominant_driver']
RUN_FIELDS = ('silhouette_k', 'dbi_k', 'borda_k', 'k_max_evaluated')
RESULT_FIELDS = {'model_run_id', 'country_id', 'cluster_label', 'created_at', *RUN_FIELDS, *PROFILE_ALL_FIELDS}
REMOVED_FIELDS = ('borda_points', 'dbi_score')
_ENGINE=None

def engine():
    global _ENGINE
    if _ENGINE is None:
        u=URL.create('mysql+pymysql',username=DB_USER,password=DB_PASSWORD,
                     host=DB_HOST,port=DB_PORT,database=DB_NAME,query={'charset':'utf8mb4'})
        _ENGINE=create_engine(u,pool_pre_ping=True,pool_recycle=280,future=True,connect_args=db_connect_args())
    return _ENGINE

def read(sql,params=None):
    with engine().connect() as c:
        return pd.read_sql(text(sql),c,params=params or {})

def one(sql,params=None):
    with engine().connect() as c:
        return c.execute(text(sql),params or {}).mappings().first()

def execute(sql,params=None):
    with engine().begin() as c:
        return c.execute(text(sql),params or {}).rowcount

def migrate_cluster_columns():
    with engine().begin() as con:
        columns = {row[0] for row in con.execute(text('SHOW COLUMNS FROM hasil_cluster_country'))}
        missing = RESULT_FIELDS - columns
        if missing:
            raise ValueError('Migrasi dibatalkan. Periksa cadangan tabel. Kolom yang perlu dipertahankan sudah hilang: '
                             + ', '.join(sorted(missing)))
        targets = [name for name in REMOVED_FIELDS if name in columns]
        if targets:
            clauses = ', '.join(f'DROP COLUMN `{name}`' for name in targets)
            con.execute(text('ALTER TABLE `hasil_cluster_country` ' + clauses))
        after = {row[0] for row in con.execute(text('SHOW COLUMNS FROM hasil_cluster_country'))}
        if after != columns.difference(targets):
            raise RuntimeError('Struktur hasil migrasi berbeda dari struktur yang diharapkan.')
    return len(targets)


def check_database():
    expected={'dim_country','dim_year','dim_driver','fact_treecover','fact_carbon','fact_export','hasil_cluster_country'}
    with engine().connect() as c:
        tables=set(r[0] for r in c.execute(text('SHOW TABLES')).all())
    if not expected.issubset(tables):
        raise RuntimeError('Schema belum lengkap: '+', '.join(sorted(expected-tables)))
    extra=tables-expected
    if extra:
        raise RuntimeError('Database harus berisi 7 tabel termasuk hasil_cluster_country. Tabel lain ditemukan: '
                           +', '.join(sorted(extra))
                           +'. Gunakan database baru; tabel tidak dihapus otomatis.')
    # Fail early with actionable migration instructions instead of SQL errors
    # when a user copied new Python files but has not run the updated SQL.
    with engine().connect() as c:
        columns = {r[0] for r in c.execute(text('SHOW COLUMNS FROM hasil_cluster_country')).all()}
    if missing := RESULT_FIELDS - columns:
        raise RuntimeError('Kolom hasil cluster belum lengkap: ' + ', '.join(sorted(missing)))
    if columns.intersection(REMOVED_FIELDS):
        raise RuntimeError('Jalankan manage.py rapikan-hasil-cluster dari folder proyek.')
    return {t:int(read(f'SELECT COUNT(*) AS n FROM `{t}`').iloc[0]['n']) for t in sorted(expected)}

def load_cleaned(prepared):
    """Replace ONLY transformed country-level facts; commit all-or-nothing.

    Existing facts are not destroyed if an exception occurs before COMMIT.
    Data mentah, akun, dan staging tidak ditulis oleh ETL ke MySQL.
    Hasil model tersimpan di tabel ketujuh melalui fungsi terpisah.
    """
    countries=list(ASIA_STUDY_COUNTRIES)
    unknown=set(prepared.target_country)-set(countries)
    if unknown:
        raise ValueError(f'Area di luar daftar studi Asia: {sorted(unknown)}')
    with engine().begin() as con:
        # Old cluster labels are invalid when source fact data changes.
        con.execute(text('DELETE FROM hasil_cluster_country'))
        for t in ('fact_treecover','fact_carbon','fact_export'):
            con.execute(text('DELETE FROM '+t))
        for y in YEARS:
            con.execute(text('INSERT IGNORE INTO dim_year(year_id) VALUES (:y)'),{'y':y})
        for name,code in DRIVER_MAP.items():
            con.execute(text('''INSERT INTO dim_driver(driver_code,driver_name)
                VALUES (:c,:n) ON DUPLICATE KEY UPDATE driver_name=VALUES(driver_name)'''),{'c':code,'n':name})
        for name in countries:
            try: iso=ISO3.get(name) or pycountry.countries.lookup(name).alpha_3
            except LookupError: iso=None
            con.execute(text('''INSERT INTO dim_country(country_name,iso3_code,m49_code)
                VALUES (:n,:iso,:m) ON DUPLICATE KEY UPDATE iso3_code=VALUES(iso3_code),m49_code=VALUES(m49_code)'''),
                        {'n':name,'iso':iso,'m':prepared.fao_codes.get(name)})
        country_ids=dict(con.execute(text('SELECT country_name,country_id FROM dim_country')).all())
        driver_ids=dict(con.execute(text('SELECT driver_code,driver_id FROM dim_driver')).all())
        dr=prepared.tree_country.copy()
        dr=dr[dr.year.isin(YEARS)].copy()
        cr=prepared.carbon_country.copy()
        cr=cr[cr.year.isin(YEARS)&cr.gross_emissions_mg_co2e.notna()].copy()
        ex=prepared.export_country.copy()
        ex=ex[ex.year.isin(YEARS)].copy()
        if not dr.empty:
            v=pd.DataFrame({'country_id':dr.country.map(country_ids).astype(int),
              'year_id':dr.year.astype(int), 'driver_id':dr.driver_code.map(driver_ids).astype(int),
              'loss_ha':dr.tc_loss_ha.astype(float)})
            v.to_sql('fact_treecover',con,if_exists='append',index=False,chunksize=2000)
        if not cr.empty:
            v=pd.DataFrame({'country_id':cr.country.map(country_ids).astype(int),
              'year_id':cr.year.astype(int),'gross_emissions_mg_co2e':cr.gross_emissions_mg_co2e.astype(float)})
            v.to_sql('fact_carbon',con,if_exists='append',index=False,chunksize=2000)
        if not ex.empty:
            v=pd.DataFrame({'country_id':ex.country.map(country_ids).astype(int),
              'year_id':ex.year.astype(int),'export_value_1000_usd':ex.export_value_1000_usd,
              'source_flag':ex.source_flag.where(pd.notna(ex.source_flag),None),
              'flag_description':ex.flag_description.where(pd.notna(ex.flag_description),None)})
            v.to_sql('fact_export',con,if_exists='append',index=False,chunksize=2000)
    return check_database()

def apply_manual_export_record(record: dict) -> dict:
    """Persist a staged national Export correction in fact_export transactionally.

    The user must explicitly consent through Admin UI. No new tables are created;
    Drivers/Carbon still require full ETL because their source grain is subnational.
    """
    import math

    country = str(record.get('country', '')).strip()
    year = int(record.get('year_id', -1))
    value = float(record.get('metric_value', float('nan')))
    if record.get('dataset') != 'export':
        raise ValueError('Aksi ini hanya untuk koreksi Export industrial roundwood.')
    if country not in ASIA_STUDY_COUNTRIES or year not in YEARS:
        raise ValueError('Negara atau tahun berada di luar cakupan penelitian.')
    if not math.isfinite(value) or value < 0:
        raise ValueError('Nilai ekspor harus angka nonnegatif yang valid.')

    with engine().begin() as con:
        country_row = con.execute(text('''
            SELECT country_id FROM dim_country WHERE country_name = :name
        '''), {'name': country}).mappings().first()
        if country_row is None:
            raise ValueError('Negara belum ada pada dim_country. Jalankan ETL penuh dahulu.')
        year_row = con.execute(text('''
            SELECT year_id FROM dim_year WHERE year_id = :year
        '''), {'year': year}).mappings().first()
        if year_row is None:
            raise ValueError('Tahun belum ada pada dim_year. Jalankan ETL penuh dahulu.')
        country_id = int(country_row['country_id'])
        params = {'country_id': country_id, 'year': year, 'value': value}
        existing = con.execute(text('''
            SELECT export_value_1000_usd, source_flag
            FROM fact_export
            WHERE country_id = :country_id AND year_id = :year
        '''), params).mappings().first()

        changed = (existing is None or existing['export_value_1000_usd'] is None
                   or float(existing['export_value_1000_usd']) != value
                   or existing['source_flag'] != 'M')
        if changed:
            if existing is None:
                con.execute(text('''
                    INSERT INTO fact_export (
                        country_id, year_id, export_value_1000_usd,
                        source_flag, flag_description
                    ) VALUES (:country_id, :year, :value, 'M', 'Koreksi manual via aplikasi')
                '''), params)
            else:
                con.execute(text('''
                    UPDATE fact_export
                    SET export_value_1000_usd = :value,
                        source_flag = 'M',
                        flag_description = 'Koreksi manual via aplikasi'
                    WHERE country_id = :country_id AND year_id = :year
                '''), params)
            # All saved clusters are stale when the training feature values change.
            # Keep the invalidation in the SAME transaction as the fact update.
            con.execute(text('DELETE FROM hasil_cluster_country'))

        saved = con.execute(text('''
            SELECT export_value_1000_usd, source_flag, flag_description
            FROM fact_export
            WHERE country_id = :country_id AND year_id = :year
        '''), params).mappings().first()
        if (saved is None or saved['export_value_1000_usd'] is None or
                float(saved['export_value_1000_usd']) != value or saved['source_flag'] != 'M'):
            raise RuntimeError('Verifikasi nilai Export dalam transaksi MySQL gagal; perubahan dibatalkan.')
        return {
            'country': country, 'year_id': year,
            'export_value_1000_usd': float(saved['export_value_1000_usd']),
            'source_flag': saved['source_flag'], 'changed': changed,
        }


def read_manual_export_sql(country: str, year: int) -> dict | None:
    """Read-only verification of one Export country/year from MySQL."""
    if country not in ASIA_STUDY_COUNTRIES or int(year) not in YEARS:
        raise ValueError('Negara atau tahun tidak valid.')
    result = one('''
        SELECT c.country_name, f.year_id, f.export_value_1000_usd,
               f.source_flag, f.flag_description
        FROM fact_export AS f
        JOIN dim_country AS c ON c.country_id = f.country_id
        WHERE c.country_name = :country AND f.year_id = :year
    ''', {'country': country, 'year': int(year)})
    return dict(result) if result is not None else None


def data_frames():
    """Build merged country-year and wide matrices in Python from fact/dim tables."""
    from config import DRIVER_NAMES,WIDE_NAMES,ENV_YEAR_METRICS
    countries=read('SELECT country_id,country_name,iso3_code FROM dim_country ORDER BY country_name')
    if countries.empty:
        return pd.DataFrame(),pd.DataFrame(),pd.DataFrame()
    idx=pd.MultiIndex.from_product([countries.country_id.astype(int),YEARS],names=['country_id','year_id'])
    cy=idx.to_frame(index=False)
    tc=read('''SELECT f.country_id,f.year_id,d.driver_code,f.loss_ha
          FROM fact_treecover f JOIN dim_driver d ON f.driver_id=d.driver_id''')
    carbon=read('SELECT country_id,year_id,gross_emissions_mg_co2e FROM fact_carbon')
    exp=read('SELECT country_id,year_id,export_value_1000_usd,source_flag,flag_description FROM fact_export')
    if not tc.empty:
        piv=tc.pivot_table(index=['country_id','year_id'],columns='driver_code',values='loss_ha',aggfunc='sum')
        piv=piv.rename(columns={d:d+'_ha' for d in DRIVER_NAMES}).reset_index()
        cy=cy.merge(piv,on=['country_id','year_id'],how='left')
    for d in DRIVER_NAMES:
        if d+'_ha' not in cy:cy[d+'_ha']=float('nan')
    if not carbon.empty:
        cy=cy.merge(carbon,on=['country_id','year_id'],how='left',validate='one_to_one')
    else:cy['gross_emissions_mg_co2e']=float('nan')
    if not exp.empty:
        cy=cy.merge(exp,on=['country_id','year_id'],how='left',validate='one_to_one')
    else:
        cy['export_value_1000_usd']=float('nan')
        cy['source_flag']=None;cy['flag_description']=None
    cy=cy.merge(countries,on='country_id',how='left')
    cy['complete_environment']=cy[ENV_YEAR_METRICS].notna().all(axis=1).astype(int)
    cy['complete_export']=cy.export_value_1000_usd.notna().astype(int)
    wide=countries.copy().set_index('country_id')
    for d in DRIVER_NAMES:
        piv=cy.pivot(index='country_id',columns='year_id',values=f'{d}_ha')
        piv.columns=[f'{d}_{y}' for y in piv.columns]
        wide=wide.join(piv)
    piv=cy.pivot(index='country_id',columns='year_id',values='gross_emissions_mg_co2e')
    piv.columns=[f'carbon_{y}' for y in piv.columns]
    wide=wide.join(piv)
    # Export participates in the same country-by-year feature matrix.
    piv=cy.pivot(index='country_id',columns='year_id',values='export_value_1000_usd')
    piv.columns=[f'export_{y}' for y in piv.columns]
    wide=wide.join(piv)
    wide=wide.reset_index()
    wide=wide.reindex(columns=['country_id','country_name','iso3_code']+WIDE_NAMES)
    wide['complete_for_clustering']=wide[WIDE_NAMES].notna().all(axis=1).astype(int)
    e=cy.groupby('country_id',as_index=False).agg(export_total_1000_usd=('export_value_1000_usd',lambda s: s.sum(min_count=len(YEARS))),
                                                   observed_export_years=('export_value_1000_usd','count'))
    e['complete_export_period']=e.observed_export_years.eq(len(YEARS)).astype(int)
    return cy,wide,e

# Ringkasan hasil clustering per negara (tabel ketujuh, tanpa data preprocessing).
def wide_fingerprint(wide: pd.DataFrame) -> str:
    """Hash ALL raw feature values, including NULLs, to detect stale results."""
    from config import WIDE_NAMES
    stable = wide.sort_values('country_id')[['country_id'] + WIDE_NAMES]
    digest = hashlib.sha256()
    digest.update(','.join(WIDE_NAMES).encode('utf-8'))
    for row in stable.itertuples(index=False, name=None):
        digest.update(str(int(row[0])).encode('ascii'))
        digest.update(b':')
        for value in row[1:]:
            number = float(value)
            digest.update((number.hex() if np.isfinite(number) else 'NULL').encode('ascii'))
            digest.update(b',')
    return digest.hexdigest()


def execute_fact_change(sql: str, params=None) -> int:
    """Manual fact edit and cluster invalidation in ONE transaction."""
    with engine().begin() as con:
        changed = con.execute(text(sql), params or {}).rowcount
        if changed:
            con.execute(text('DELETE FROM hasil_cluster_country'))
        return changed


def save_cluster_result(result, drivers_missing_mode: str, source_fingerprint: str) -> str:
    # Satu run = satu hasil cluster per negara, tanpa matriks fitur/Z-score.
    if drivers_missing_mode not in ('strict', 'assume_zero'):
        raise ValueError('Mode missing Drivers tidak dikenal.')
    current_wide = data_frames()[1]
    if current_wide.empty or wide_fingerprint(current_wide) != source_fingerprint:
        raise ValueError('Data sumber berubah sejak perhitungan. Jalankan K-Means ulang sebelum menyimpan.')
    assignments = result.countries
    if assignments.empty or assignments.country_id.duplicated().any():
        raise ValueError('Hasil clustering kosong atau negara terduplikasi.')
    if not assignments.cluster_label.between(1, int(result.chosen_k)).all():
        raise ValueError('Label cluster tidak konsisten dengan K final.')
    if not np.isfinite(assignments.distance_to_centroid.to_numpy(dtype=float)).all():
        raise ValueError('Jarak centroid tidak valid.')
    if not set(assignments.country_id).issubset(set(current_wide.country_id)):
        raise ValueError('Ada negara hasil clustering yang tidak terdapat di dim_country.')
    # Extract the exact raw-unit snapshot computed from the SAME input matrix
    # that was fed to K-Means (important for the assume_zero simulation mode).
    metrics = result.country_metrics
    if (metrics.empty or metrics.country_id.duplicated().any()
            or set(metrics.country_id.astype(int)) != set(assignments.country_id.astype(int))):
        raise ValueError('Ringkasan karakteristik negara tidak konsisten dengan anggota cluster.')
    merged = assignments.merge(metrics.drop(columns=['country_name'], errors='ignore'),
                               on=['country_id', 'cluster_label'], how='left',
                               validate='one_to_one')
    if len(merged) != len(assignments) or merged[PROFILE_VALUE_FIELDS].isna().any().any():
        raise ValueError('Karakteristik negara belum lengkap untuk hasil K-Means.')
    if not np.isfinite(merged[PROFILE_VALUE_FIELDS].to_numpy(dtype=float)).all():
        raise ValueError('Ada karakteristik negara dengan nilai tak hingga.')
    if (merged[PROFILE_VALUE_FIELDS].to_numpy(dtype=float) < 0).any():
        raise ValueError('Ada total karakteristik bernilai negatif.')

    run_id = uuid.uuid4().hex
    run_metrics = {
        'silhouette_k': int(result.silhouette_k),
        'dbi_k': int(result.dbi_k),
        'borda_k': int(result.borda_k),
        'k_max_evaluated': int(result.scores.k.max()),
    }
    rows = [
        {
            **run_metrics,
            'model_run_id': run_id,
            'country_id': int(item.country_id),
            'cluster_label': int(item.cluster_label),
            **{field: float(getattr(item, field)) for field in PROFILE_VALUE_FIELDS},
            'dominant_driver': item.dominant_driver if pd.notna(item.dominant_driver) else None,
        }
        for item in merged.itertuples(index=False)
    ]
    columns = ['model_run_id', 'country_id', 'cluster_label', *RUN_FIELDS, *PROFILE_ALL_FIELDS]
    names = ', '.join(columns)
    values = ', '.join(':' + col for col in columns)
    statement = text(f'INSERT INTO hasil_cluster_country ({names}) VALUES ({values})')
    with engine().begin() as con:
        con.execute(statement, rows)
    return run_id


def read_cluster_runs() -> pd.DataFrame:
    return read('''SELECT model_run_id, COUNT(*) AS country_count,
                 COUNT(DISTINCT cluster_label) AS cluster_count, MAX(created_at) AS created_at,
                 MAX(silhouette_k) AS silhouette_k, MAX(dbi_k) AS dbi_k,
                 MAX(borda_k) AS borda_k,
                 MAX(k_max_evaluated) AS k_max_evaluated
                 FROM hasil_cluster_country GROUP BY model_run_id
                 ORDER BY created_at DESC, model_run_id''')


def read_cluster_result(model_run_id: str) -> pd.DataFrame:
    return read('''SELECT r.*, c.country_name, c.iso3_code
                FROM hasil_cluster_country r
                JOIN dim_country c ON c.country_id=r.country_id
                WHERE r.model_run_id=:r
                ORDER BY r.cluster_label, c.country_name''', {'r': model_run_id})
