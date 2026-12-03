"""Extraction + transformation in Python; write no data to MySQL.

The GUI passes Excel/CSV bytes, then prepare_sources validates Asia/threshold 30,
normalizes regions and countries, aggregates national measures and produces QA.
The separate db.load_cleaned() function stores only transformed facts/dimensions.
Model results are saved separately through db.save_cluster_result().

validasi csv/excel, 30% threshold, agregasi, qa
"""
from __future__ import annotations
import io
from dataclasses import dataclass
import numpy as np
import pandas as pd
import pycountry
from sqlalchemy import text
from config import (EXPECTED_COLS, CARBON_PREFIX, CARBON_THRESHOLD, DRIVER_MAP,
                    DRIVER_NAMES, YEARS, YEAR_METRICS, WIDE_NAMES, COUNTRY_ALIAS, ISO3)
from config import ASIA_STUDY_COUNTRIES

class DataQualityError(ValueError):
    pass

@dataclass
class Prepared:
    tree_region: pd.DataFrame
    carbon_region: pd.DataFrame
    tree_country: pd.DataFrame
    carbon_country: pd.DataFrame
    export_country: pd.DataFrame
    country_year: pd.DataFrame
    wide: pd.DataFrame
    qa: list
    target_country: list
    fao_codes: dict
    fao_alias: dict
    feature_quality: pd.DataFrame
    country_quality: pd.DataFrame
    country_mapping: pd.DataFrame
    drivers_missing_mode: str
    assumed_zero_count: int


def file_to_dataframe(raw: bytes, filename: str, dataset: str):
    if dataset not in EXPECTED_COLS:
        raise DataQualityError('Tipe data tidak dikenali.')
    fn = filename.lower()
    if fn.endswith('.csv'):
        try:
            df = pd.read_csv(io.BytesIO(raw), encoding='utf-8-sig', low_memory=False)
        except UnicodeDecodeError:
            df = pd.read_csv(io.BytesIO(raw), encoding='latin1', low_memory=False)
    elif fn.endswith(('.xlsx','.xls')):
        df = pd.read_excel(io.BytesIO(raw),sheet_name=0)
    else:
        raise DataQualityError('Hanya menerima .csv, .xlsx, atau .xls.')
    df.columns = [str(c).lstrip('\ufeff').strip() for c in df.columns]
    if df.columns.duplicated().any():
        raise DataQualityError('File mempunyai nama kolom berulang.')
    missing = set(EXPECTED_COLS[dataset])-set(df.columns)
    extra = set(df.columns)-set(EXPECTED_COLS[dataset])
    if missing or extra:
        raise DataQualityError(f'Kolom {dataset} tidak sesuai. Hilang: {sorted(missing)}. Tambahan: {sorted(extra)}.')
    if df.empty:
        raise DataQualityError('File kosong.')
    return df[EXPECTED_COLS[dataset]].copy()


def _parse_num(series: pd.Series, label: str, *, allow_na=False):
    v = pd.to_numeric(series,errors='coerce')
    bad = v.isna() if not allow_na else (v.isna()&series.notna()&series.astype(str).str.strip().ne(''))
    if bad.any():
        raise DataQualityError(f'Nilai numerik tidak valid pada {label}: {int(bad.sum())} baris.')
    if np.isinf(v).any():
        raise DataQualityError(f'Nilai tak hingga pada {label}.')
    return v


def _norm(df, col, target):
    df[col] = df[col].astype(str).str.strip().replace(COUNTRY_ALIAS)
    return df[df[col].isin(target)].copy()


def _handle_duplicate(df,key,compare_cols,source,qa):
    df = df.drop_duplicates().copy()  # safe: only byte-for-byte equal rows
    repeated = df.duplicated(key,keep=False)
    if repeated.any():
        names=sorted(df.loc[repeated,'country'].unique())
        for country in names:
            conflict=df.loc[repeated & df.country.eq(country),key]
            sample=' | '.join(' / '.join(str(v) for v in tup)
                               for tup in conflict.drop_duplicates().head(3).itertuples(index=False,name=None))
            qa.append(dict(dataset=source,country=country,issue_type='ambiguous_region_key',severity='error',
                           description=f'{len(conflict)} baris berkonflik pada kunci wilayah; contoh: {sample}. '
                           'Negara ditahan dari agregasi sumber terkait sampai identitas wilayah dipastikan.'))
        df=df[~df.country.isin(names)].copy()
    return df



# Experimental, China-only rule requested for Carbon gross emissions.
# This is NOT a Global Forest Watch minimum-area standard.
_CHINA_CARBON_EXTENT_MIN_HA = 9.0
_CHINA_CARBON_REPEATED_REGIONS = frozenset({'Xinjiang Uygur', 'Xizang'})


def _resolve_china_carbon_repeated_regions(carbon_df: pd.DataFrame, qa: list) -> pd.DataFrame:
    """Resolve known China Carbon name collisions for *annual gross emissions only*.

    Preconditions:
      * caller has selected threshold=30 and normalised country/region names;
      * for each repeated Xinjiang Uygur or Xizang group, exactly one source
        row must have tree-cover extent >9 ha;
      * EVERY other row has extent <=9 ha and source gross emissions = 0
        for every year 2001-2025 (including no missing values).

    Only matching, verified-zero rows are omitted from the analytical facts.
    Source files are not written to MySQL. An unresolved group passes through so
    the existing duplicate validator will continue to block risky aggregation.
    """
    c = carbon_df.copy()
    extent_col = 'umd_tree_cover_extent_2000__ha'
    emission_cols = [f'{CARBON_PREFIX}{year}__Mg_CO2e' for year in range(2001, 2026)]
    removed_indices = []

    for region in sorted(_CHINA_CARBON_REPEATED_REGIONS):
        mask = c['country'].eq('China') & c['subnational1'].eq(region)
        rows = c.loc[mask]
        if len(rows) <= 1:
            continue  # Nothing to resolve: do not introduce new filtering.

        extents = pd.to_numeric(rows[extent_col], errors='coerce')
        keep = rows.loc[extents.gt(_CHINA_CARBON_EXTENT_MIN_HA)]
        discard = rows.loc[extents.le(_CHINA_CARBON_EXTENT_MIN_HA)]
        valid_extent = extents.notna().all() and (extents >= 0).all()
        if not valid_extent or len(keep) != 1 or len(discard) != len(rows) - 1:
            qa.append(dict(
                dataset='carbon', country='China', issue_type='china_carbon_rule_not_applied',
                severity='warning',
                description=f'{region}: lebih dari satu/nihil record >9 ha atau extent tidak valid; '
                            'pemeriksaan duplikat standar tetap berlaku.'
            ))
            continue

        # Dropping a record is only numerically safe for this metric if every
        # annual gross-emission value is explicitly zero, not null.
        rejected_emissions = discard[emission_cols].apply(pd.to_numeric, errors='coerce')
        if rejected_emissions.isna().any().any() or not rejected_emissions.eq(0).all().all():
            qa.append(dict(
                dataset='carbon', country='China', issue_type='china_carbon_rule_not_applied',
                severity='warning',
                description=f'{region}: baris <=9 ha mempunyai emisi nonnol atau NULL; '
                            'data tidak dibuang dan konflik tetap ditahan.'
            ))
            continue

        removed_indices.extend(discard.index.to_list())
        qa.append(dict(
            dataset='carbon', country='China', issue_type='china_carbon_zero_rows_excluded',
            severity='warning',
            description=(f'{region}: {len(discard)} baris threshold 30 dengan extent <=9 ha '
                         'dikecualikan dari agregasi gross emissions 2001–2025; semua '
                         'emisinya 0. Satu baris extent >9 ha dipertahankan. '
                         'Berkas mentah tidak disimpan di MySQL. Batas 9 ha merupakan '
                         'aturan eksperimen, bukan standar resmi GFW.')
        ))

    return c.drop(index=removed_indices).copy()


def _manual_override(df, manual, key, mapping):
    if manual.empty:
        return df
    corrections = manual.rename(columns=mapping).copy()
    corrections = corrections[key+[list(mapping.values())[-1]]]
    metric = list(mapping.values())[-1]
    # Preserve source values for all other combinations. New manual records may add new combinations.
    old = pd.MultiIndex.from_frame(df[key].astype(str))
    new = pd.MultiIndex.from_frame(corrections[key].astype(str))
    return pd.concat([df.loc[~old.isin(new)], corrections],ignore_index=True)


def prepare_sources(drivers: pd.DataFrame, carbon: pd.DataFrame,
                    export: pd.DataFrame, manuals: pd.DataFrame | None = None,
                    reviewed_zeros: pd.DataFrame | None = None,
                    drivers_missing_mode: str = 'strict') -> Prepared:
    if drivers_missing_mode not in ('strict', 'assume_zero'):
        raise DataQualityError('Mode Drivers tidak dikenal. Gunakan strict atau assume_zero.')
    qa=[]
    d=drivers.copy(); c=carbon.copy(); e=export.copy()
    for df, cols, typ in [(d,EXPECTED_COLS['drivers'],'drivers'),(c,EXPECTED_COLS['carbon'],'carbon'),(e,EXPECTED_COLS['export'],'export')]:
        if not set(cols).issubset(df.columns):
            raise DataQualityError(f'Kolom dataset {typ} tidak lengkap: {sorted(set(cols)-set(df.columns))}')

    # Important: the 38-country study population is independent from Export values.
    # Removing Export observations must NOT change which countries enter K-Means.
    e['Area']=e['Area'].astype(str).str.strip()
    target=sorted(ASIA_STUDY_COUNTRIES)
    source_areas={COUNTRY_ALIAS.get(a,a) for a in e['Area'].dropna().unique()}
    outside=source_areas-set(target)
    if outside:
        qa.append(dict(dataset='export',country='(outside Asia study)',
                       issue_type='export_outside_target_filtered',severity='warning',
                       description=f'{len(outside)} negara di luar populasi 38 negara diabaikan.'))
    e=e.loc[e['Area'].map(lambda a: COUNTRY_ALIAS.get(a,a) in target).fillna(False).astype(bool)].copy()
    fao_alias={COUNTRY_ALIAS.get(a,a):a for a in e['Area'].unique()}
    fao_codes={COUNTRY_ALIAS.get(x['Area'],x['Area']):str(int(x['Area Code (M49)'])).zfill(3)
               for x in e[['Area','Area Code (M49)']].drop_duplicates().to_dict('records')
               if pd.notna(x['Area Code (M49)'])}
    # Source-name lookup for audit (do not infer matches from absent rows).
    names_by_source={}
    for dataset, source, column in [('drivers',d,'country'),('carbon',c,'country'),('export',e,'Area')]:
        aliases={}
        for original in source[column].dropna().astype(str).str.strip().unique():
            normalized=COUNTRY_ALIAS.get(original,original)
            if normalized in target:
                aliases.setdefault(normalized,original)
        names_by_source[dataset]=aliases
    d=_norm(d,'country',set(target)); c=_norm(c,'country',set(target)); e=_norm(e,'Area',set(target))

    # String-to-numeric validation ONLY for values inside the target population.
    d['threshold']=_parse_num(d['threshold'],'Drivers.threshold').astype(int)
    d['year']=_parse_num(d['year'],'Drivers.year').astype(int)
    d['tc_loss_ha']=_parse_num(d['tc_loss_ha'],'Drivers.tc_loss_ha').astype(float)
    d=d[(d.threshold==30)&d.year.between(2001,2100)].copy()
    if (d.tc_loss_ha < 0).any():
        raise DataQualityError('Tree cover loss tidak boleh bernilai negatif.')
    if not set(d['driver']).issubset(DRIVER_MAP):
        raise DataQualityError('Ada nama driver yang tidak dikenali.')
    d['driver_code']=d['driver'].map(DRIVER_MAP)
    d['subnational1']=d['subnational1'].fillna('').astype(str).str.strip()
    # remove exact duplicates BEFORE detecting key-conflicts
    d=_handle_duplicate(d,['country','subnational1','threshold','driver_code','year'],['tc_loss_ha'],'drivers',qa)
    bad_drivers={x['country'] for x in qa if x['dataset']=='drivers' and x['issue_type']=='ambiguous_region_key'}
    good_driver_countries=set(d.country.unique())

    c[CARBON_THRESHOLD]=_parse_num(c[CARBON_THRESHOLD],'Carbon.threshold').astype(int)
    c=c[c[CARBON_THRESHOLD]==30].copy()
    c['subnational1']=c['subnational1'].fillna('').astype(str).str.strip()
    c=_resolve_china_carbon_repeated_regions(c,qa)
    c=_handle_duplicate(c,['country','subnational1',CARBON_THRESHOLD],[], 'carbon',qa)
    bad_carbon={x['country'] for x in qa if x['dataset']=='carbon' and x['issue_type']=='ambiguous_region_key'}
    good_carbon_countries=set(c.country.unique())
    cols=[f'{CARBON_PREFIX}{y}__Mg_CO2e' for y in range(2001,2026)]
    for col in cols:
        c[col]=_parse_num(c[col],col,allow_na=True).astype(float)
    c=c.melt(id_vars=['country','subnational1'],value_vars=cols,
             var_name='source_metric',value_name='gross_emissions_mg_co2e')
    c['year']=c['source_metric'].str.extract(r'(20\d{2})').astype(int)
    c=c.drop(columns='source_metric')
    null_carbon_keys=set(zip(c.loc[c.gross_emissions_mg_co2e.isna(),'country'], c.loc[c.gross_emissions_mg_co2e.isna(),'year']))
    if (c.gross_emissions_mg_co2e<0).any():
        raise DataQualityError('Emisi bruto tahunan tidak boleh negatif.')

    e['Year']=_parse_num(e['Year'],'FAOSTAT.Year').astype(int)
    e['Value']=_parse_num(e['Value'],'FAOSTAT.Value',allow_na=True).astype(float)
    e=e[(e['Item'].astype(str).str.strip()=='Industrial roundwood') &
        (e['Element'].astype(str).str.strip()=='Export value') &
        (e['Unit'].astype(str).str.strip()=='1000 USD') & e['Year'].between(2001,2100)].copy()
    e=e.drop_duplicates()
    edup=e.duplicated(['Area','Year'],keep=False)
    if edup.any():
        for country in sorted(e.loc[edup,'Area'].unique()):
            qa.append(dict(dataset='export',country=country,issue_type='duplicate_export_key',severity='error',
                           description='Ekspor memiliki lebih dari satu nilai per negara–tahun. Negara dikeluarkan.'))
        e=e.loc[~e.Area.isin(e.loc[edup,'Area'].unique())]
    bad_export={x['country'] for x in qa if x['dataset']=='export' and x['issue_type']=='duplicate_export_key'}
    good_export_countries=set(e.Area.unique())
    if (e.Value<0).any():
        raise DataQualityError('Export value negatif; harap periksa sumber.')
    null_export_keys=set(zip(e.loc[e.Value.isna(),'Area'],e.loc[e.Value.isna(),'Year']))
    exp=e[['Area','Year','Value','Flag','Flag Description']].rename(
        columns={'Area':'country','Year':'year','Value':'export_value_1000_usd',
                 'Flag':'source_flag','Flag Description':'flag_description'})

    manual_keys=set()
    if manuals is not None and not manuals.empty:
        # Manual data are explicit overrides and kept separately in SQL audit table.
        mm=manuals.copy()
        mm['country']=mm['country'].astype(str).str.strip().replace(COUNTRY_ALIAS)
        mm=mm[mm.country.isin(target)]
        for dataset in ('drivers','carbon','export'):
            sub=mm.loc[mm.dataset==dataset].copy()
            if sub.empty: continue
            sub['year_id']=sub['year_id'].astype(int)
            sub['metric_value']=sub.metric_value.astype(float)
            if dataset=='drivers':
                sub['driver_code']=sub.driver.map(DRIVER_MAP)
                if sub['driver_code'].isna().any():
                    raise DataQualityError('Driver manual tidak dikenali.')
                manual_keys.update(('drivers',c,int(y),d) for c,y,d in zip(sub.country,sub.year_id,sub.driver_code))
                changed=sub[['country','subnational1','threshold','driver_code','year_id','metric_value']].rename(
                    columns={'year_id':'year','metric_value':'tc_loss_ha'})
                key=['country','subnational1','threshold','driver_code','year']
                d=pd.concat([d.loc[~pd.MultiIndex.from_frame(d[key]).isin(pd.MultiIndex.from_frame(changed[key]))],changed],ignore_index=True)
            elif dataset=='carbon':
                manual_keys.update(('carbon',c,int(y),None) for c,y in zip(sub.country,sub.year_id))
                changed=sub[['country','subnational1','year_id','metric_value']].rename(
                    columns={'year_id':'year','metric_value':'gross_emissions_mg_co2e'})
                key=['country','subnational1','year']
                c=pd.concat([c.loc[~pd.MultiIndex.from_frame(c[key]).isin(pd.MultiIndex.from_frame(changed[key]))],changed],ignore_index=True)
            else:
                manual_keys.update(('export',c,int(y),None) for c,y in zip(sub.country,sub.year_id))
                changed=sub[['country','year_id','metric_value']].rename(
                    columns={'year_id':'year','metric_value':'export_value_1000_usd'})
                changed['source_flag']='M'; changed['flag_description']='Manual correction'
                key=['country','year']
                exp=pd.concat([exp.loc[~pd.MultiIndex.from_frame(exp[key]).isin(pd.MultiIndex.from_frame(changed[key]))],changed],ignore_index=True)

    # Group with unique source keys; no arbitrary null->zero fill.
    dr=d.groupby(['country','subnational1','year','driver_code'],as_index=False)['tc_loss_ha'].sum()
    cr=c.groupby(['country','subnational1','year'],as_index=False)['gross_emissions_mg_co2e'].agg(
        lambda values: values.sum() if values.notna().all() else np.nan)
    dnat=dr.groupby(['country','year','driver_code'],as_index=False)['tc_loss_ha'].sum()
    cnat=cr.groupby(['country','year'],as_index=False)['gross_emissions_mg_co2e'].agg(
        lambda values: values.sum() if values.notna().all() else np.nan)
    exp=exp.loc[exp.year.between(2001,2100)].copy()

    # Detect regional sparsity: a source row being absent is unverified, not necessarily zero.
    counts=dr.groupby('country').agg(regions=('subnational1','nunique'),records=('tc_loss_ha','size'))
    for country,row in counts.iterrows():
        years_since_2001=max(25,int(dr.year.max())-2001+1)
        theoretical=int(row['regions'])*years_since_2001*7
        if int(row['records'])<theoretical:
            qa.append(dict(dataset='drivers',country=country,issue_type='sparse_subnational_driver',severity='warning',
                           description=f'Ada kombinasi wilayah–driver–tahun tanpa record ({row["records"]:,} dari maksimum {theoretical:,}); NULL tidak diartikan nol. Verifikasi dengan penyedia data.'))

    idx=pd.MultiIndex.from_product([target,YEARS],names=['country','year'])
    frame=pd.DataFrame(index=idx).reset_index()
    for code in DRIVER_NAMES:
        group=dnat[dnat.driver_code==code][['country','year','tc_loss_ha']]
        frame=frame.merge(group.rename(columns={'tc_loss_ha':f'{code}_ha'}),on=['country','year'],how='left',validate='one_to_one')
    frame=frame.merge(cnat,on=['country','year'],how='left',validate='one_to_one')
    frame=frame.merge(exp[['country','year','export_value_1000_usd']],on=['country','year'],how='left',validate='one_to_one')
    frame['complete_for_analysis']=frame[YEAR_METRICS].notna().all(axis=1).astype(int)
    frame=frame.sort_values(['country','year']).reset_index(drop=True)

    # Optional manually reviewed zero cases (batch-specific, source-backed, never automatic).
    # Do not rewrite raw source or national facts. Adjust analytical mart only.
    reviewed_keys=set()
    applied_reviewed_keys=set()
    if reviewed_zeros is not None and not reviewed_zeros.empty:
        for r in reviewed_zeros.itertuples(index=False):
            country=COUNTRY_ALIAS.get(str(r.country_name).strip(),str(r.country_name).strip())
            code=str(r.driver_code).strip()
            yr=int(r.year_id)
            ref=str(r.source_reference or '').strip()
            note=str(r.verification_note or '').strip()
            if (country not in target or code not in DRIVER_NAMES or yr not in YEARS or
                    not ref or len(note)<15):
                raise DataQualityError('Review nol memerlukan negara target, driver, tahun 2001–2024, referensi sumber, serta catatan minimal 15 karakter.')
            key=(country,yr,code)
            if key in reviewed_keys:
                raise DataQualityError(f'Review nol ganda untuk {key}.')
            reviewed_keys.add(key)
            if country in bad_drivers or country not in good_driver_countries:
                qa.append(dict(dataset='drivers',country=country,issue_type='reviewed_zero_blocked',severity='warning',
                               description='Review nol tidak diterapkan: identitas wilayah konflik atau negara tidak tersedia pada Drivers.'))
                continue
            col=f'{code}_ha'
            mask=frame.country.eq(country)&frame.year.eq(yr)
            existing=frame.loc[mask,col].iloc[0]
            if pd.notna(existing):
                # A source value (including source 0) always takes precedence.
                qa.append(dict(dataset='drivers',country=country,issue_type='reviewed_zero_not_applied',severity='warning',
                               description=f'{code}/{yr}: sudah ada angka sumber, sehingga review nol diabaikan.'))
                continue
            frame.loc[mask,col]=0.0
            applied_reviewed_keys.add(key)

    # Experiment only: country-level *absent* driver-year observations become zero.
    # Preconditions: country exists in valid Drivers source, and its region keys
    # have NO unresolved conflict. Neither carbon nor export is ever imputed.
    # Source files and national fact values are untouched.
    # This is an assumption, NOT evidence from GFW; audit every changed feature.
    assumed_zero_keys=set()
    if drivers_missing_mode=='assume_zero':
        allowed=good_driver_countries.difference(bad_drivers)
        for code in DRIVER_NAMES:
            col=f'{code}_ha'
            missing=frame[col].isna() & frame.country.isin(allowed)
            assumed_zero_keys.update((str(c),int(y),code)
                                     for c,y in zip(frame.loc[missing,'country'],frame.loc[missing,'year']))
            frame.loc[missing,col]=0.0
        counts_assumed={}
        for country,year,code in assumed_zero_keys:
            counts_assumed[country]=counts_assumed.get(country,0)+1
        for country,count in sorted(counts_assumed.items()):
            qa.append(dict(dataset='drivers',country=country,
                           issue_type='assumed_zero_experiment',severity='warning',
                           description=f'{count} fitur Drivers yang tidak muncul diasumsikan 0 HANYA untuk simulasi. '
                                       'Belum terverifikasi sebagai nol GFW; data fakta tidak berubah.'))

    # Recompute completeness AFTER applying documented, manually reviewed zeros.
    frame['complete_for_analysis']=frame[YEAR_METRICS].notna().all(axis=1).astype(int)
    wide=pd.DataFrame({'country':target}).set_index('country')
    for code in DRIVER_NAMES:
        p=frame.pivot(index='country',columns='year',values=f'{code}_ha')
        p.columns=[f'{code}_{y}' for y in p.columns]
        wide=wide.join(p)
    for prefix,col in [('carbon','gross_emissions_mg_co2e'),('export','export_value_1000_usd')]:
        p=frame.pivot(index='country',columns='year',values=col)
        p.columns=[f'{prefix}_{y}' for y in p.columns]
        wide=wide.join(p)
    wide=wide.reindex(columns=WIDE_NAMES)
    wide['complete_for_clustering']=wide[WIDE_NAMES].notna().all(axis=1).astype(int)
    wide=wide.reset_index()

    # Build 9 * 24 status records per country. Missing status is source-specific.
    frows=[]; crow=[]; maprows=[]
    original_export_flags={(r.country,int(r.year)):(r.source_flag,r.flag_description)
                           for r in exp.itertuples(index=False)}
    for country in target:
        for dataset, good, blocked in [('drivers',good_driver_countries,bad_drivers),
                                       ('carbon',good_carbon_countries,bad_carbon),
                                       ('export',good_export_countries,bad_export)]:
            state=('ambiguous_region' if country in blocked else
                   'matched' if country in good else 'country_mapping_failed')
            maprows.append({'country':country,'dataset':dataset,
                            'source_country':names_by_source[dataset].get(country),
                            'mapping_status':state})
            if state=='country_mapping_failed':
                qa.append(dict(dataset=dataset,country=country,issue_type='country_mapping_failed',severity='warning',
                               description=f'Negara {country} tidak punya record valid dari {dataset}; cek penamaan dan cakupan sumber.'))
        rows=frame.loc[frame.country.eq(country)]
        missing_counts={'drivers':0,'carbon':0,'export':0}
        reasons=set()
        for r in rows.itertuples(index=False):
            for metric in YEAR_METRICS:
                dataset=('carbon' if metric=='gross_emissions_mg_co2e' else
                         'export' if metric=='export_value_1000_usd' else 'drivers')
                val=getattr(r,metric)
                code=metric.removesuffix('_ha') if dataset=='drivers' else None
                is_reviewed=dataset=='drivers' and (country,int(r.year),code) in applied_reviewed_keys and pd.notna(val) and float(val)==0 and country not in bad_drivers
                is_assumed=dataset=='drivers' and (country,int(r.year),code) in assumed_zero_keys
                if pd.notna(val):
                    manual_key=(dataset,country,int(r.year),code if dataset=='drivers' else None)
                    status=('reviewed_zero' if is_reviewed else
                            'assumed_zero_experiment' if is_assumed else
                            'manual_override' if manual_key in manual_keys else
                            'source_zero' if float(val)==0 else 'source_value')
                elif dataset=='drivers' and country in bad_drivers or dataset=='carbon' and country in bad_carbon or dataset=='export' and country in bad_export:
                    status='ambiguous_region' if dataset!='export' else 'duplicate_export_key'
                elif country not in {'drivers':good_driver_countries,'carbon':good_carbon_countries,'export':good_export_countries}[dataset]:
                    status='country_mapping_failed'
                elif dataset=='drivers':status='missing_driver_record'
                elif dataset=='carbon':
                    status='source_null' if (country,int(r.year)) in null_carbon_keys else 'missing_carbon_record'
                else:
                    status='source_null' if (country,int(r.year)) in null_export_keys else 'missing_export_record'
                if pd.isna(val):
                    missing_counts[dataset]+=1
                    reasons.add(status)
                flag,description=original_export_flags.get((country,int(r.year)),(None,None)) if dataset=='export' else (None,None)
                frows.append({'country':country,'year':int(r.year),'dataset':dataset,'metric':metric,
                              'metric_value':float(val) if pd.notna(val) else None,
                              'value_status':status,'source_flag':flag if pd.notna(flag) else None,
                              'source_flag_description':description if pd.notna(description) else None})
        incomplete=missing_counts['drivers']+missing_counts['carbon']+missing_counts['export']
        crow.append({'country':country,'features_expected':len(YEARS)*len(YEAR_METRICS),
                     'features_missing':incomplete,'missing_drivers':missing_counts['drivers'],
                     'missing_carbon':missing_counts['carbon'],'missing_export':missing_counts['export'],
                     'complete_for_clustering':int(incomplete==0),
                     'assumed_zero_drivers':sum(k[0]==country for k in assumed_zero_keys),
                     'exclusion_reason':'; '.join(sorted(reasons)) if reasons else None})
        if incomplete:
            for source,number in missing_counts.items():
                if number:
                    qa.append(dict(dataset=source,country=country,issue_type='missing_national_features',severity='warning',
                                   description=f'{number} fitur {source} dari 2001–2024 tidak tersedia; lihat laporan QA pada Streamlit untuk rinciannya.'))
    return Prepared(dr,cr,dnat,cnat,exp,frame,wide,qa,target,fao_codes,fao_alias,
                    pd.DataFrame(frows),pd.DataFrame(crow),pd.DataFrame(maprows),
                    drivers_missing_mode,len(assumed_zero_keys))


# LOAD hanya dilakukan oleh db.load_cleaned() ke enam tabel dim/fact.
