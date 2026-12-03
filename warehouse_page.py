"""
tab upload, maual, etl, riwayat admin
"""
from __future__ import annotations

"""ETL inspection and maintenance aligned with the seven-table warehouse.

The warehouse schema is unchanged. This module shows accurate grains and
separates a read-only ETL preview from the explicit DB load transaction.
"""
import hashlib
import math
import time
import traceback
from typing import Any
import pandas as pd
from ui import info_note
from config import YEARS, DRIVER_MAP, ASIA_STUDY_COUNTRIES

# Source-of-truth mapping for the existing schema.sql, not invented tables.
WAREHOUSE_TABLES = {
    'dim_country': ('Dimensi', 'Negara', 'country_id', '38 negara studi; ID diberikan MySQL'),
    'dim_year': ('Dimensi', 'Tahun', 'year_id', '2001–2024'),
    'dim_driver': ('Dimensi', 'Kategori penyebab', 'driver_id', 'Hanya untuk fact_treecover'),
    'fact_treecover': ('Fakta', 'Drivers GFW', 'country_id + year_id + driver_id', 'loss_ha (ha)'),
    'fact_carbon': ('Fakta', 'Carbon GFW', 'country_id + year_id', 'gross_emissions_mg_co2e (Mg CO₂e)'),
    'fact_export': ('Fakta', 'FAOSTAT industrial roundwood', 'country_id + year_id', 'export_value_1000_usd (1000 USD)'),
    'hasil_cluster_country': ('Hasil K-Means', 'Keanggotaan negara', 'model_run_id + country_id', 'Diisi dari Hasil Cluster, bukan ETL'),
}

FACT_OPTIONS = {
    'fact_treecover': ('Kehilangan tutupan pohon (GFW Drivers)', 'loss_ha', 'Hektar (ha)'),
    'fact_carbon': ('Emisi karbon bruto (GFW)', 'gross_emissions_mg_co2e', 'Mg CO₂e'),
    'fact_export': ('Nilai ekspor industrial roundwood (FAOSTAT)', 'export_value_1000_usd', '1000 USD'),
}


def schema_summary() -> pd.DataFrame:
    return pd.DataFrame([
        {'Tabel MySQL': name, 'Jenis': info[0], 'Isi': info[1],
         'Kunci / grain': info[2], 'Kolom nilai / catatan': info[3]}
        for name, info in WAREHOUSE_TABLES.items()
    ])


def prepared_table_previews(prepared: Any) -> dict[str, pd.DataFrame]:
    """Match the rows/columns written by db.load_cleaned without changing source data.

    Warehouse foreign key IDs are generated/looked up during LOAD, hence the
    preview explicitly shows readable country/driver names in their place.
    """
    country_names = sorted(ASIA_STUDY_COUNTRIES)
    out = {
        'dim_country': pd.DataFrame({'country_name': country_names}),
        'dim_year': pd.DataFrame({'year_id': YEARS}),
        'dim_driver': pd.DataFrame([
            {'driver_code': code, 'driver_name': label}
            for label, code in DRIVER_MAP.items()
        ]),
    }
    tree = prepared.tree_country.copy()
    tree = tree.loc[tree['year'].isin(YEARS),
                    ['country', 'year', 'driver_code', 'tc_loss_ha']]
    out['fact_treecover'] = tree.rename(columns={
        'country': 'country_name (→ country_id)', 'year': 'year_id',
        'driver_code': 'driver_code (→ driver_id)', 'tc_loss_ha': 'loss_ha'
    }).reset_index(drop=True)
    carbon = prepared.carbon_country.copy()
    carbon = carbon.loc[carbon['year'].isin(YEARS) & carbon['gross_emissions_mg_co2e'].notna(),
                        ['country', 'year', 'gross_emissions_mg_co2e']]
    out['fact_carbon'] = carbon.rename(columns={
        'country': 'country_name (→ country_id)', 'year': 'year_id'
    }).reset_index(drop=True)
    export = prepared.export_country.copy()
    export = export.loc[export['year'].isin(YEARS),
                        ['country', 'year', 'export_value_1000_usd', 'source_flag', 'flag_description']]
    out['fact_export'] = export.rename(columns={
        'country': 'country_name (→ country_id)', 'year': 'year_id'
    }).reset_index(drop=True)
    return out


def upload_signature(uploads: dict[str, Any]) -> str | None:
    """Invalidate previews after changing any of the three raw source files."""
    if not all(uploads.get(key) is not None for key in ('drivers', 'carbon', 'export')):
        return None
    signature = hashlib.sha256()
    for key in ('drivers', 'carbon', 'export'):
        stream = uploads[key]
        signature.update(key.encode())
        signature.update(stream.name.encode('utf-8', errors='replace'))
        signature.update(stream.getvalue())
    return signature.hexdigest()


def build_fact_upsert(table: str, country_id: int, year_id: int,
                      value: float, driver_id: int | None = None) -> tuple[str, dict]:
    """Safe literal SQL for the three existing fact tables; NO dynamic table SQL."""
    if table not in FACT_OPTIONS:
        raise ValueError('Hanya tiga tabel fakta yang dapat diubah melalui formulir.')
    if isinstance(value, bool) or not math.isfinite(float(value)) or float(value) < 0:
        raise ValueError('Nilai harus berupa angka nonnegatif dan finite.')
    c, y = int(country_id), int(year_id)
    if c < 1 or y not in YEARS:
        raise ValueError('Negara/tahun tidak valid.')
    params = {'c': c, 'y': y, 'v': float(value)}
    if table == 'fact_treecover':
        if driver_id is None or int(driver_id) < 1:
            raise ValueError('Kategori driver dari dim_driver diperlukan.')
        params['d'] = int(driver_id)
        return ('''INSERT INTO fact_treecover(country_id, year_id, driver_id, loss_ha)
                   VALUES (:c, :y, :d, :v)
                   ON DUPLICATE KEY UPDATE loss_ha = VALUES(loss_ha)''', params)
    if table == 'fact_carbon':
        return ('''INSERT INTO fact_carbon(country_id, year_id, gross_emissions_mg_co2e)
                   VALUES (:c, :y, :v)
                   ON DUPLICATE KEY UPDATE gross_emissions_mg_co2e = VALUES(gross_emissions_mg_co2e)''', params)
    return ('''INSERT INTO fact_export(country_id, year_id,
               export_value_1000_usd, source_flag, flag_description)
               VALUES (:c, :y, :v, 'M', 'Input manual')
               ON DUPLICATE KEY UPDATE
               export_value_1000_usd = VALUES(export_value_1000_usd),
               source_flag = 'M', flag_description = 'Input manual' ''', params)


def existing_fact_query(table: str) -> str:
    if table == 'fact_treecover':
        return '''SELECT loss_ha AS metric_value
                  FROM fact_treecover
                  WHERE country_id=:c AND year_id=:y AND driver_id=:d'''
    if table == 'fact_carbon':
        return '''SELECT gross_emissions_mg_co2e AS metric_value
                  FROM fact_carbon WHERE country_id=:c AND year_id=:y'''
    if table == 'fact_export':
        return '''SELECT export_value_1000_usd AS metric_value,
                         source_flag, flag_description
                  FROM fact_export WHERE country_id=:c AND year_id=:y'''
    raise ValueError('Tabel fakta tidak dikenal.')


# Static SQL whitelist for read-only inspection of all SEVEN warehouse tables.
INSPECT_SQL = {
    'dim_country': '''SELECT country_id, country_name, iso3_code, m49_code
                      FROM dim_country ORDER BY country_name LIMIT 200''',
    'dim_year': '''SELECT year_id FROM dim_year ORDER BY year_id LIMIT 200''',
    'dim_driver': '''SELECT driver_id, driver_code, driver_name
                     FROM dim_driver ORDER BY driver_id LIMIT 200''',
    'fact_treecover': '''SELECT c.country_name, f.country_id, f.year_id,
                               d.driver_name, f.driver_id, f.loss_ha
                        FROM fact_treecover f
                        JOIN dim_country c ON c.country_id=f.country_id
                        JOIN dim_driver d ON d.driver_id=f.driver_id
                        ORDER BY f.year_id DESC,c.country_name,d.driver_id LIMIT 200''',
    'fact_carbon': '''SELECT c.country_name, f.country_id, f.year_id,
                            f.gross_emissions_mg_co2e
                     FROM fact_carbon f JOIN dim_country c ON c.country_id=f.country_id
                     ORDER BY f.year_id DESC,c.country_name LIMIT 200''',
    'fact_export': '''SELECT c.country_name,f.country_id,f.year_id,
                            f.export_value_1000_usd,f.source_flag,f.flag_description
                     FROM fact_export f JOIN dim_country c ON c.country_id=f.country_id
                     ORDER BY f.year_id DESC,c.country_name LIMIT 200''',
    'hasil_cluster_country': '''SELECT c.country_name,h.model_run_id,h.cluster_label, h.dominant_driver
                               FROM hasil_cluster_country h
                               JOIN dim_country c ON c.country_id=h.country_id
                               ORDER BY h.model_run_id, h.cluster_label, c.country_name LIMIT 200''',
}


# The four-tab screen below intentionally follows the requested ETL workflow.
# Pure schema/upsert/preview helpers above remain backward compatible.


def _etl_styles():
    import streamlit as st
    st.markdown('<style>\n      .stApp:has(#tp-etl-screen) [data-testid="stMainBlockContainer"] {\n          padding-top: 3.65rem; max-width: 1380px;\n      }\n      .stApp:has(#tp-etl-screen) [data-testid="stTabs"] [data-baseweb="tab-list"] {\n          gap: .2rem; border-bottom: 1px solid #D9DBD3;\n          justify-content: space-between;\n      }\n      .stApp:has(#tp-etl-screen) [data-testid="stTabs"] button[role="tab"] {\n          font-size: .89rem; padding: .7rem .65rem; font-weight: 400;\n          color: #4d6954;\n      }\n      .stApp:has(#tp-etl-screen) [data-testid="stTabs"] button[aria-selected="true"] {\n          color: #394F43; font-weight:600;\n      }\n      .tp-etl-title {font-size:var(--tp-title-size); font-weight:800;\n          color:#263C31; letter-spacing:-.045em; line-height:1.12;margin:0 0 .38rem;}\n      .tp-etl-kicker {font-weight:400; font-size:var(--tp-eyebrow-size);letter-spacing:.13em;\n          color:#4d6954; margin-bottom:.5rem;}\n      .tp-etl-subtitle {font-size:var(--tp-body-size);color:#4d6954;line-height:1.5;margin-bottom:1.2rem;}\n      .tp-etl-step {background:#E2E7DF;border-radius:9px;padding:.55rem .85rem;\n          color:#36533e;font-weight:400;font-size:.8rem;}\n      @media(max-width: 850px){\n         .stApp:has(#tp-etl-screen) [data-testid="stTabs"] button[role="tab"] {\n             font-size: .72rem; padding: .56rem .28rem;\n         }\n      }\n    </style>',unsafe_allow_html=True)


def _all_uploads() -> dict:
    import streamlit as st
    return {key: st.session_state.get('wh_source_' + key)
            for key in ('drivers', 'carbon', 'export')}


def _combined_signature(uploads: dict, records: list[dict]) -> str | None:
    from etl_workspace import manual_signature
    signature = upload_signature(uploads)
    if signature is None:
        return None
    return hashlib.sha256((signature + manual_signature(records)).encode()).hexdigest()


def _upload_tab() -> None:
    import streamlit as st
    from etl import file_to_dataframe
    st.markdown('### Unggah berkas sumber')
    st.caption('Pilih ketiga sumber data yang sesuai dengan Data Warehouse. '
               'Unggahan tidak langsung mengubah MySQL; proses Load tersedia pada tab Jalankan ETL.')
    choices = [
        ('drivers', 'Drivers — Global Forest Watch', '7 kategori penyebab; threshold 30%'),
        ('carbon', 'Carbon — Global Forest Watch', 'Gross carbon emissions tahunan'),
        ('export', 'Export — FAOSTAT', 'Industrial roundwood · Export value · 1000 USD'),
    ]
    columns = st.columns(3, gap='small')
    uploads = {}
    for col,(key,label,help_text) in zip(columns, choices):
        with col:
            with st.container(border=True):
                st.markdown('**'+label+'**')
                st.caption(help_text)
                uploads[key] = st.file_uploader(
                    'Excel / CSV', type=['xlsx','xls','csv'],
                    key='wh_source_' + key, label_visibility='collapsed')
                if uploads[key] is None:
                    st.caption('Belum dipilih')
                else:
                    st.caption(f'{uploads[key].name} · {uploads[key].size / (1024*1024):.2f} MB')

    signature = upload_signature(uploads)
    st.markdown('**Pemeriksaan berkas sebelum ETL**')
    if st.button('Validasi kolom dan lihat contoh data', disabled=signature is None,
                 key='tp_validate_uploads'):
        report={}
        for key,_,_ in choices:
            try:
                raw = file_to_dataframe(uploads[key].getvalue(), uploads[key].name, key)
                report[key] = {'rows': len(raw), 'columns': raw.columns.tolist(),
                               'head': raw.head(7)}
            except Exception as exc:
                report[key] = {'error': str(exc)}
        st.session_state['tp_upload_report']={'signature':signature,'items':report}
    report=st.session_state.get('tp_upload_report')
    if report and report['signature']==signature:
        summary=pd.DataFrame([{'Dataset':key,
                               'Hasil':'Valid' if 'error' not in report['items'][key] else 'Gagal',
                               'Jumlah baris':report['items'][key].get('rows',0),
                               'Catatan':report['items'][key].get('error','Struktur kolom sesuai')}
                             for key in ('drivers','carbon','export')])
        st.dataframe(summary,hide_index=True,use_container_width=True)
        for key,_,_ in choices:
            item=report['items'][key]
            if 'head' in item:
                with st.expander(f'Contoh 7 baris · {key}'):
                    st.dataframe(item['head'],hide_index=True,use_container_width=True)
    elif signature is not None:
        info_note('Ketiga file siap diproses. Pilih Validasi untuk memeriksa format atau lanjut ke Jalankan ETL.')
    else:
        info_note('Unggah ketiga file Drivers, Carbon, dan Export terlebih dahulu.')
    st.caption('Sumber: GFW Drivers, GFW Carbon dan FAOSTAT. Periode 2001–2024, '
               'wilayah studi 38 negara Asia. File asli tetap berada di komputer, '
               'dan tidak ditulis sebagai tabel tambahan di MySQL.')


def _manual_tab() -> None:
    import streamlit as st
    from etl_workspace import (read_manual_records, stage_manual_record,
                               delete_manual_record, manual_key)
    st.markdown('### Tambahkan atau koreksi nilai secara manual')
    st.caption('Catatan koreksi disimpan pada berkas lokal `.private/etl_manual_records.json`, '
               'bukan langsung pada tabel fakta. Koreksi diterapkan saat Extract & Transform '
               'berikutnya, lalu dimuat ke MySQL hanya setelah Load disetujui.')
    dataset = st.radio('Dataset', ['drivers','carbon','export'], horizontal=True,
                       format_func=lambda x:{'drivers':'Data Drivers',
                                             'carbon':'Data Carbon',
                                             'export':'Export Roundwood'}[x],
                       key='tp_manual_dataset')
    if dataset != 'export':
        info_note('Nama <strong>Subnational 1 / Provinsi</strong> harus sama persis dengan berkas GFW. ')
    with st.form('tp_manual_source_form', clear_on_submit=False):
        country=st.selectbox('Country / Negara', sorted(ASIA_STUDY_COUNTRIES))
        if dataset in ('drivers','carbon'):
            region=st.text_input('Subnational 1 / Provinsi',
                                 placeholder='Nama wilayah persis seperti berkas GFW')
        else:
            region=''
        col_year, col_driver = st.columns([1,1])
        with col_year:
            year=st.selectbox('Year / Tahun', list(reversed(YEARS)))
        with col_driver:
            driver=st.selectbox('Kategori penyebab (GFW)',list(DRIVER_MAP)) if dataset=='drivers' else ''
        label={'drivers':'Tree Cover Loss — Hektar (ha)',
               'carbon':'Gross Emissions — Mg CO₂e',
               'export':'Export Value — 1000 USD'}[dataset]
        value=st.number_input(label,min_value=0.0,value=0.0,format='%.6f')
        st.caption('Nilai 0 hanya boleh digunakan jika **sumber memang memverifikasi nol**, bukan mengisi missing value.')
        submit=st.form_submit_button('Simpan catatan manual (lokal)',type='primary',use_container_width=True)
    if submit:
        try:
            replaced=stage_manual_record({
                'dataset':dataset,'country':country,'subnational1':region,
                'year_id':int(year),'metric_value':float(value),
                'driver':driver,
            })
            st.session_state.pop('wh_etl_preview',None)
            st.success('Catatan diperbarui.' if replaced else 'Catatan tersimpan untuk proses ETL berikutnya.')
            st.rerun()
        except Exception as exc:
            st.error('Gagal menyimpan catatan: '+str(exc))
    records=read_manual_records()
    st.markdown('#### Catatan manual aktif')
    if records:
        # Legacy correction metadata is retained on disk but not displayed.
        display_records = pd.DataFrame(records).drop(
            columns=['source_reference', 'verification_note'], errors='ignore')
        st.dataframe(display_records.rename(columns={
            'dataset':'Dataset','country':'Negara','subnational1':'Wilayah sumber',
            'year_id':'Tahun','metric_value':'Nilai','driver':'Driver'}),
            use_container_width=True,hide_index=True)
        labels=[f"{r['dataset']} · {r['country']} · {r['subnational1'] or '-'} · "
                f"{r['year_id']} · {r.get('driver') or '-'}" for r in records]
        picked=st.selectbox('Pilih koreksi yang akan dibatalkan',range(len(records)),
                             format_func=lambda i:labels[i], key='tp_manual_delete_select')
        if st.button('Hapus koreksi terpilih',key='tp_manual_delete'):
            if delete_manual_record(manual_key(records[picked])):
                st.session_state.pop('wh_etl_preview',None)
                st.success('Catatan lokal dihapus. Data MySQL tidak otomatis dipulihkan; jalankan ETL dan Load ulang untuk mengembalikan nilai sumber asli.')
                st.rerun()
        st.download_button('Unduh catatan manual (CSV)',
                           display_records.to_csv(index=False).encode('utf-8-sig'),
                           'koreksi_sumber.csv','text/csv',key='tp_manual_download')
    else:
        info_note('Belum ada catatan manual..')
    # An explicit shortcut for national Export facts only. Drivers and Carbon
    # corrections have subnational source grain and MUST pass through full ETL.
    if records and records[picked]['dataset'] == 'export':
        import db
        from etl_workspace import append_history
        active = records[picked]
        st.markdown('#### Terapkan koreksi Export ke MySQL')
        st.info('**Simpan catatan manual** hanya mengantrekan koreksi di JSON lokal. '
                'Gunakan tombol di bawah untuk memperbarui **fact_export** langsung '
                'tanpa mengunggah ulang tiga file. Koreksi tetap disimpan untuk ETL berikutnya.')
        st.warning('Mengubah nilai Export akan membatalkan **seluruh hasil clustering tersimpan**, '
                   'karena data sumbernya berubah. Backup database sebelum melanjutkan.')
        consent = st.checkbox('Saya sudah mencadangkan database dan setuju '
                              'memperbarui fact_export serta membatalkan hasil cluster lama.',
                              key='tp_manual_export_sql_consent')
        if st.button('Terapkan koreksi Export ke MySQL',
                     key='tp_manual_export_sql_apply', type='primary',
                     disabled=not consent):
            try:
                saved = db.apply_manual_export_record(active)
                st.session_state.pop('candidate', None)
                st.session_state.pop('wh_etl_preview', None)
                st.success('Terverifikasi tersimpan di MySQL: '
                           f"{saved['country']} / {saved['year_id']} = "
                           f"{saved['export_value_1000_usd']:,.6f} (1000 USD), "
                           f"source_flag={saved['source_flag']}.")
                if saved['changed']:
                    st.info('Hasil cluster tersimpan telah dibatalkan. '
                            'Jalankan clustering ulang jika ingin menampilkan hasil terbaru.')
                try:
                    append_history({
                        'stage': 'Koreksi Export MySQL', 'status': 'Berhasil',
                        'country': saved['country'], 'year_id': saved['year_id'],
                        'metric_value': saved['export_value_1000_usd'],
                        'message': 'fact_export diverifikasi; hasil cluster lama dibatalkan jika berubah',
                        'manual_count': len(records)
                    })
                except Exception as log_exc:
                    st.warning('MySQL berhasil diperbarui, tetapi riwayat lokal gagal disimpan: '
                               + str(log_exc))
            except Exception as exc:
                st.error('Gagal memperbarui MySQL (transaksi dibatalkan): ' + str(exc))
        if st.button('Cek nilai Export ini di MySQL',
                     key='tp_manual_export_sql_check'):
            try:
                stored = db.read_manual_export_sql(active['country'], active['year_id'])
                if stored is None:
                    st.warning('Baris belum ditemukan di fact_export. '
                               'Klik Terapkan koreksi Export ke MySQL atau jalankan ETL + Load.')
                else:
                    st.dataframe(pd.DataFrame([stored]), hide_index=True, width='stretch')
            except Exception as exc:
                st.error('Gagal membaca MySQL: ' + str(exc))
    elif records:
        st.caption('Koreksi Drivers dan Carbon harus diterapkan lewat tab ETL '
                   'karena data sumbernya memakai kunci Subnational 1; '
                   'mengubah satu nilai pada fakta tingkat negara secara langsung '
                   'akan menghasilkan agregasi yang keliru.')
    st.caption('Catatan manual disimpan pada komputer ini dan tetap aktif untuk ETL berikutnya. '
               'Menghapus koreksi lokal tidak membatalkan perubahan yang sudah diterapkan di MySQL; '
               'untuk memulihkan nilai dari berkas sumber jalankan ETL + Load ulang. '
               'Tidak ada tabel SQL baru atau perubahan skema tujuh tabel Data Warehouse.')


def _run_tab() -> None:
    import streamlit as st
    import db
    from etl import file_to_dataframe, prepare_sources
    from etl_workspace import (read_manual_records, manual_dataframe,
                               append_history, utc_now)

    uploads=_all_uploads()
    staged=read_manual_records()
    signature=_combined_signature(uploads,staged)
    st.markdown('### Jalankan proses ETL')
    st.caption('Extract → Transform → pemeriksaan hasil → Load. '
               'Tahap pertama **tidak mengubah database**.')
    states=st.columns(3,gap='small')
    with states[0]:
        st.markdown('<div class="tp-etl-step">01 · EXTRACT — Baca 3 berkas</div>',unsafe_allow_html=True)
    with states[1]:
        st.markdown('<div class="tp-etl-step">02 · TRANSFORM — Validasi & agregasi</div>',unsafe_allow_html=True)
    with states[2]:
        st.markdown('<div class="tp-etl-step">03 · LOAD — Tulis ke MySQL</div>',unsafe_allow_html=True)
    st.caption(f'Berkas: {sum(v is not None for v in uploads.values())}/3 · '
               f'Koreksi manual aktif: {len(staged)} · '
               'Target: dim_country, dim_year, dim_driver dan 3 fact table.')

    preview=st.session_state.get('wh_etl_preview')
    if preview and preview['signature'] != signature:
        st.session_state.pop('wh_etl_preview',None)
        st.session_state.pop('tp_confirm_load',None)
        preview=None
        st.warning('Sumber atau catatan manual berubah. Jalankan Extract & Transform ulang.')
    if st.button('Jalankan Extract & Transform',type='primary',
                 disabled=signature is None,key='tp_run_transform'):
        with st.status('ETL sedang menjalankan Extract dan Transform...', expanded=True) as status:
            try:
                began=time.perf_counter()
                frames={}
                raw_counts={}
                for idx,key in enumerate(('drivers','carbon','export'),start=1):
                    st.write(f'**Extract {idx}/3** — {uploads[key].name}')
                    frames[key]=file_to_dataframe(uploads[key].getvalue(),uploads[key].name,key)
                    raw_counts[key]=len(frames[key])
                st.write('**Transform** — filter threshold 30%, harmonisasi 38 negara, '
                         'agregasi subnasional, validasi missing/duplikat')
                overrides=manual_dataframe(staged)
                # etl.prepare_sources knows the three SOURCE grain keys. The
                # resulting Prepared object is consumed unchanged by db.load_cleaned.
                prepared=prepare_sources(frames['drivers'],frames['carbon'],frames['export'],
                                         manuals=overrides,drivers_missing_mode='strict')
                for correction in staged:
                    prepared.qa.append({
                        'dataset': correction['dataset'],'country':correction['country'],
                        'issue_type':'manual_source_override','severity':'info',
                        'description':f"{correction['year_id']} / {correction['subnational1'] or '-'} / "
                                      f"{correction.get('driver') or '-'}: "
                                      f"{correction['verification_note']} "
                                      f"(referensi: {correction['source_reference']}).",
                    })
                previews=prepared_table_previews(prepared)
                preview={'signature':signature,'prepared':prepared,'previews':previews,
                         'raw_counts':raw_counts,'manual_count':len(staged),
                         'elapsed':round(time.perf_counter()-began,2),
                         'source_names':{key:uploads[key].name for key in uploads},
                         'finished_at':utc_now()}
                st.session_state['wh_etl_preview']=preview
                st.session_state['tp_etl_last_qa']=pd.DataFrame(prepared.qa)
                status.update(label='Extract & Transform selesai — MySQL belum berubah',
                              state='complete',expanded=False)
                st.success('Transform selesai. Tinjau pratinjau sebelum menyetujui Load.')
                try:
                    append_history({'stage':'Transform','status':'Berhasil',
                                    'sources':preview['source_names'],
                                    'raw_counts':raw_counts,
                                    'transformed_counts':{k:len(df) for k,df in previews.items()},
                                    'qa_count':len(prepared.qa),
                                    'qa_examples':prepared.qa[:100],
                                    'manual_count':len(staged),
                                    'elapsed_seconds_transform':preview['elapsed']})
                except Exception as log_exc:
                    st.warning('Transform berhasil tetapi log lokal tidak dapat ditulis: '+str(log_exc))
            except Exception as exc:
                st.session_state.pop('wh_etl_preview',None)
                status.update(label='Extract/Transform gagal — MySQL belum berubah',
                              state='error',expanded=True)
                st.error(f'Gagal Transform: {exc}')
                with st.expander('Detail teknis'):
                    st.code(traceback.format_exc(), language='text')
                try:
                    append_history({'stage':'Transform','status':'Gagal',
                                    'message':str(exc),'manual_count':len(staged),
                                    'sources':{k:v.name for k,v in uploads.items() if v}})
                except Exception as log_exc:
                    st.warning('Tidak dapat menulis log lokal: '+str(log_exc))
    preview=st.session_state.get('wh_etl_preview')
    if not preview or preview['signature']!=signature:
        if signature is None:
            info_note('Buka tab <strong>Upload Excel / CSV</strong> untuk memilih semua berkas sumber.')
        return
    prepared, previews=preview['prepared'],preview['previews']
    st.markdown('#### Pratinjau hasil Transform')
    m=st.columns(4)
    m[0].metric('Negara target', len(ASIA_STUDY_COUNTRIES))
    m[1].metric('Tahun',len(YEARS))
    m[2].metric('Kategori Drivers',len(DRIVER_MAP))
    m[3].metric('Negara lengkap (Strict)',int(prepared.wide.complete_for_clustering.sum()))
    table_summary=pd.DataFrame([{'Tabel Data Warehouse':key,
                                 'Baris hasil Transform':len(data),
                                 'Kunci/grain':WAREHOUSE_TABLES[key][2]}
                                for key,data in previews.items()])
    st.dataframe(table_summary,use_container_width=True,hide_index=True)
    table_choice=st.selectbox('Lihat pratinjau tabel',list(previews),
                              format_func=lambda k:f'{k} · {len(previews[k]):,} baris',
                              key='tp_preview_select')
    st.dataframe(previews[table_choice].head(50),use_container_width=True,hide_index=True)
    st.caption('Pratinjau menggunakan nama negara/driver. '
               'Foreign key numerik akan ditentukan saat Load oleh MySQL.')
    st.markdown('#### Pemeriksaan kualitas (QA)')
    qa=pd.DataFrame(prepared.qa)
    if qa.empty:
        st.success('Tidak ada temuan QA yang tercatat.')
    else:
        summary=qa.groupby(['dataset','severity'],dropna=False).size().reset_index(name='Jumlah')
        st.dataframe(summary,hide_index=True,use_container_width=True)
        with st.expander(f'Lihat detail {len(qa):,} catatan QA'):
            st.dataframe(qa,hide_index=True,use_container_width=True)
            st.download_button('Unduh QA CSV',qa.to_csv(index=False).encode('utf-8-sig'),
                               'etl_qa.csv','text/csv',key='tp_qa_download')
    st.warning('**Perhatian:** LOAD akan mengganti seluruh isi `fact_treecover`, '
               '`fact_carbon`, dan `fact_export`, serta **menghapus semua hasil cluster lama**. '
               'Backup database XAMPP sebelum melanjutkan.')
    agree=st.checkbox('Saya sudah memeriksa pratinjau dan mencadangkan database; '
                      'saya setuju mengubah tiga tabel fakta dan menghapus hasil cluster lama.',
                      key='tp_confirm_load')
    if st.button('LOAD hasil Transform ke MySQL',disabled=not agree,
                 type='primary',key='tp_load_warehouse'):
        try:
            counts=db.load_cleaned(prepared)
        except Exception as exc:
            st.error('LOAD gagal. Periksa error MySQL: '+str(exc))
            try:
                append_history({'stage':'Load','status':'Gagal','message':str(exc),
                                'sources':preview['source_names'],
                                'manual_count':preview['manual_count']})
            except Exception as log_exc:
                st.warning('Tidak dapat mencatat riwayat lokal: '+str(log_exc))
            return
        # The DB transaction committed. A logging failure must never be mislabeled
        # as a rolled-back database transaction.
        st.session_state.pop('candidate',None)
        st.session_state['tp_etl_last_qa']=qa
        st.session_state['tp_etl_load_report']=counts
        st.session_state.pop('wh_etl_preview',None)
        st.success('LOAD berhasil! Data sudah masuk ke enam tabel dimensi/fakta MySQL.')
        st.dataframe(pd.DataFrame([{'Tabel':k,'Jumlah baris':v}
                                   for k,v in counts.items()]),
                     hide_index=True,use_container_width=True)
        try:
            append_history({'stage':'Load','status':'Berhasil',
                            'sources':preview['source_names'],
                            'raw_counts':preview['raw_counts'],
                            'fact_counts':counts,'qa_count':len(qa),
                            'qa_examples':qa.head(100).to_dict('records'),
                            'manual_count':preview['manual_count'],
                            'elapsed_seconds_transform':preview['elapsed']})
        except Exception as log_exc:
            st.warning('MySQL berhasil diperbarui, tetapi riwayat lokal gagal dicatat: '
                       +str(log_exc))


def _history_tab() -> None:
    import streamlit as st
    import db
    from etl_workspace import read_history, read_manual_records
    st.markdown('### Riwayat proses & Quality Assurance')
    st.caption('Riwayat disimpan secara lokal pada `.private/etl_history.json`. '
               'Tidak ada tabel `etl_run`, `manual_record`, atau tabel staging baru di MySQL.')
    history=read_history()
    if history:
        view=pd.DataFrame([{'Waktu (UTC)':r.get('timestamp',''),
                            'Tahap':r.get('stage',''),
                            'Status':r.get('status',''),
                            'Sumber':', '.join((r.get('sources') or {}).values()),
                            'Koreksi':r.get('manual_count',0),
                            'Temuan QA':r.get('qa_count','—'),
                            'Pesan':r.get('message','')}
                           for r in history])
        st.dataframe(view,use_container_width=True,hide_index=True)
        selected=st.selectbox('Pilih riwayat untuk melihat detail',range(len(history)),
                              format_func=lambda i:f"{history[i].get('timestamp')} · "
                                                   f"{history[i].get('stage')} · "
                                                   f"{history[i].get('status')}",
                              key='tp_history_selected')
        selected_record=history[selected]
        if selected_record.get('fact_counts'):
            st.markdown('**Jumlah baris setelah Load**')
            st.dataframe(pd.DataFrame([{'Tabel':k,'Baris':v}
                                       for k,v in selected_record['fact_counts'].items()]),
                         use_container_width=True,hide_index=True)
        examples=selected_record.get('qa_examples') or []
        if examples:
            with st.expander('Lihat contoh temuan QA tersimpan (maks. 100)'):
                st.dataframe(pd.DataFrame(examples),use_container_width=True,hide_index=True)
        st.download_button('Unduh riwayat ETL (CSV)',view.to_csv(index=False).encode('utf-8-sig'),
                           'riwayat_etl.csv','text/csv',key='tp_history_download')
    else:
        info_note('Belum ada riwayat ETL pada instalasi ini. Jalankan ETL untuk mencatat hasilnya.')
    latest_qa=st.session_state.get('tp_etl_last_qa')
    if isinstance(latest_qa,pd.DataFrame) and not latest_qa.empty:
        with st.expander('QA lengkap dari Transform terakhir (sesi ini)'):
            st.dataframe(latest_qa,use_container_width=True,hide_index=True)
            st.download_button('Unduh QA terbaru',latest_qa.to_csv(index=False).encode('utf-8-sig'),
                               'qa_terakhir.csv','text/csv',key='tp_last_qa_download')
    st.markdown('#### Kondisi Data Warehouse')
    try:
        counts=db.check_database()
        totals=pd.DataFrame([{'Tabel':key,'Jenis':WAREHOUSE_TABLES[key][0],
                              'Jumlah baris':counts.get(key,0)} for key in WAREHOUSE_TABLES])
        st.dataframe(totals,use_container_width=True,hide_index=True)
        st.caption(f'{len(read_manual_records())} koreksi sumber masih aktif dalam antrian lokal.')
        if st.checkbox('Tampilkan struktur dan sampel isi tujuh tabel',key='tp_show_inspector'):
            st.dataframe(schema_summary(),use_container_width=True,hide_index=True)
            table=st.selectbox('Tabel MySQL',list(WAREHOUSE_TABLES),key='tp_inspect_table')
            df=db.read(INSPECT_SQL[table])
            st.dataframe(df,hide_index=True,use_container_width=True)
            st.caption('Maksimum 200 baris; hanya baca, tidak mengubah data.')
        if st.checkbox('Periksa kelengkapan 216 fitur negara',key='tp_check_216'):
            _,wide,_=db.data_frames()
            if not wide.empty:
                st.metric('Negara lengkap (Strict)',int(wide.complete_for_clustering.sum()))
                st.dataframe(wide[['country_name','complete_for_clustering']],
                             use_container_width=True,hide_index=True)
    except Exception as exc:
        st.error('Tidak dapat memeriksa Data Warehouse: '+str(exc))


def render_warehouse_page(title_fn, is_admin_fn) -> None:
    import streamlit as st
    _etl_styles()
    st.markdown('<div id="tp-etl-screen"><div class="tp-etl-kicker">DATA MANAGEMENT</div>\n       <div class="tp-etl-title">Kelola Data &amp; ETL</div>\n       <div class="tp-etl-subtitle">Pengolahan tiga sumber data ke tujuh tabel Data Warehouse · 2001–2024</div></div>',unsafe_allow_html=True)
    if not is_admin_fn():
        st.warning('Hanya Admin yang dapat menjalankan ETL dan mengelola koreksi sumber.')
        return
    tabs=st.tabs(['Upload','Input manual',
                  'ETL','Riwayat'])
    with tabs[0]:
        _upload_tab()
    with tabs[1]:
        _manual_tab()
    with tabs[2]:
        _run_tab()
    with tabs[3]:
        _history_tab()
