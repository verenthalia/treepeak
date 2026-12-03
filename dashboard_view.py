"""
visulasisai data, 4 kpi, map, tren, komposisi drivers, peringkat
"""
from __future__ import annotations

from html import escape
from pathlib import Path
import json
from functools import lru_cache
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.colors import sample_colorscale
import streamlit as st

from config import BASE_DIR, DRIVER_MAP, DRIVER_NAMES, YEARS
from ui import info_note, DARK, CLUSTER_COLORS, install_dashboard_css

ALL_REGIONS = 'Seluruh negara Asia'
INDICATORS = {
    'Kehilangan tutupan pohon': ('total_tree_loss_ha', 'ha'),
    'Emisi karbon bruto': ('gross_emissions_mg_co2e', 'Mg CO₂e'),
    'Nilai ekspor roundwood': ('export_value_1000_usd', '1000 USD'),
}
SHORT_DRIVERS = {
    'Logging': 'Logging',
    'Wildfire': 'Wildfire',
    'Hard commodities': 'Hard commodities',
    'Permanent agriculture': 'Permanent agriculture',
    'Shifting cultivation': 'Shifting cultivation',
    'Settlements & Infrastructure': 'Settlements',
    'Other natural disturbances': 'Natural disturbances',
}
PLOT_THEME = dict(
    template='plotly_white', paper_bgcolor='#FFFFFF', plot_bgcolor='#FFFFFF',
    font=dict(family='Arial, sans-serif', size=11, color='#4A6053'),
    margin=dict(l=12, r=12, t=39, b=14),
    hoverlabel=dict(bgcolor='#FFFFFF', font_color='#263C31'),
)


def _aggregated_sum(s: pd.Series) -> float:
    """Preserve an all-NULL aggregate rather than calling it zero."""
    return float(s.sum(min_count=1)) if s.notna().any() else float('nan')


def prepare_dashboard(cy: pd.DataFrame, years: tuple[int, int],
                      region: str, indicator_name: str) -> dict:
    """Prepare panels from observed country-year values, never manufacturing data.

    Pure transformation for unit tests; no Streamlit widgets or SQL connections.
    """
    if cy.empty:
        return {'empty': True}
    if indicator_name not in INDICATORS:
        raise ValueError('Indikator dashboard tidak dikenal.')
    if len(years) != 2 or years[0] > years[1]:
        raise ValueError('Rentang tahun dashboard tidak valid.')
    required = {'year_id', 'country_name', 'iso3_code',
                'gross_emissions_mg_co2e', 'export_value_1000_usd'} | {
                    f'{key}_ha' for key in DRIVER_NAMES
                }
    if missing := required.difference(cy.columns):
        raise ValueError('Kolom dashboard tidak lengkap: ' + ', '.join(sorted(missing)))
    frame = cy.loc[cy.year_id.between(*years)].copy()
    if region != ALL_REGIONS:
        frame = frame.loc[frame.country_name.eq(region)].copy()
    if frame.empty:
        return {'empty': True}

    driver_fields = [f'{code}_ha' for code in DRIVER_NAMES]
    # A row missing every driver remains NULL, not zero. Partial driver records
    # are aggregated as the observable component only and explicitly flagged.
    frame['total_tree_loss_ha'] = frame[driver_fields].sum(axis=1, min_count=1)
    metric, unit = INDICATORS[indicator_name]
    totals = {
        'tree_loss': _aggregated_sum(frame.total_tree_loss_ha),
        'carbon': _aggregated_sum(frame.gross_emissions_mg_co2e),
        'export': _aggregated_sum(frame.export_value_1000_usd),
    }
    observed = frame[['total_tree_loss_ha', 'gross_emissions_mg_co2e',
                      'export_value_1000_usd']].notna().any(axis=1)
    country_coverage = int(frame.loc[observed, 'country_name'].nunique())
    country_target = int(frame.country_name.nunique())

    trends = frame.groupby('year_id', as_index=False)[metric].agg(_aggregated_sum)
    trends = trends.rename(columns={metric: 'value'})

    ranking = frame.groupby(['country_name', 'iso3_code'], as_index=False,
                            dropna=False)[metric].agg(_aggregated_sum)
    ranking = ranking.rename(columns={metric: 'value'})
    ranking = ranking.loc[ranking.value.notna()].copy()
    ranking = ranking.sort_values('value', ascending=False)

    drivers = pd.DataFrame({
        'driver': list(DRIVER_MAP.keys()),
        'code': list(DRIVER_MAP.values()),
        'observed_ha': [
            _aggregated_sum(frame[f'{code}_ha']) for code in DRIVER_MAP.values()
        ],
    })
    drivers['short'] = drivers.driver.map(SHORT_DRIVERS)
    drivers['value_for_pie'] = drivers.observed_ha.where(drivers.observed_ha > 0, 0).fillna(0)

    incomplete_rows = 0
    if {'complete_environment', 'complete_export'}.issubset(frame.columns):
        incomplete_rows = int((frame.complete_environment.eq(0) |
                               frame.complete_export.eq(0)).sum())
    else:
        incomplete_rows = int(frame[driver_fields + [
            'gross_emissions_mg_co2e','export_value_1000_usd'
        ]].isna().any(axis=1).sum())
    return {
        'empty': False, 'frame': frame, 'metric': metric,
        'indicator_name': indicator_name, 'unit': unit, 'totals': totals,
        'trends': trends, 'ranking': ranking, 'drivers': drivers,
        'country_coverage': country_coverage,
        'country_target': country_target,
        'incomplete_rows': incomplete_rows,
    }


def _figure_base(title: str, height: int) -> go.Figure:
    fig = go.Figure()
    fig.update_layout(**PLOT_THEME, height=height,
                      title=dict(text=title, font=dict(size=13, color='#263C31'),
                                 x=0.045, xanchor='left', y=0.965, yanchor='top'))
    return fig


def _no_data(fig: go.Figure, message: str) -> go.Figure:
    fig.add_annotation(text=message, x=0.5, y=0.5, xref='paper', yref='paper',
                       showarrow=False, font=dict(size=11,color='#4A6053'))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig


@lru_cache(maxsize=1)
def _asia_geometry() -> list[dict]:
    """Bundled Natural Earth 1:110m boundaries; no external tile server needed.

    Natural Earth geography is public domain. Singapore is below 110m scale and
    is plotted separately as a point if it has data.
    """
    source = BASE_DIR / 'assets' / 'asia_naturalearth_110m.geojson'
    with source.open('r',encoding='utf-8') as handle:
        collection = json.load(handle)
    return collection['features']


def _polygon_coordinates(geometry: dict):
    kind=geometry['type']
    if kind=='Polygon':
        polygons=[geometry['coordinates']]
    elif kind=='MultiPolygon':
        polygons=geometry['coordinates']
    else:
        return [], []
    x,y=[],[]
    for polygon in polygons:
        # Render exterior boundaries. Interior islands/holes in this low-res
        # cartographic overview are not quantitative analysis objects.
        outer=polygon[0]
        for lon,lat,*_ in outer:
            x.append(float(lon));y.append(float(lat))
        x.append(None);y.append(None)
    return x,y


def _fill_for_value(value: float, max_value: float) -> str:
    """Logarithmic *display color only*, never affects underlying totals/model."""
    if pd.isna(value):return '#E5E4E0'
    if not np.isfinite(max_value) or max_value <= 0:return '#B8C6BB'
    frac=float(np.log1p(max(0,value)) / np.log1p(max_value))
    return sample_colorscale([[0,'#E1E7DE'],[.25,'#B8C6BB'],
                              [.55,'#7D9585'],[1,'#30463A']], min(1.,max(0.,frac)))[0]


def map_figure(prepared: dict, height: int = 205) -> go.Figure:
    metric_name = prepared['indicator_name']
    fig = _figure_base('Peta negara Asia · '+metric_name, height)
    ranking = prepared['ranking'].dropna(subset=['iso3_code']).copy()
    by_iso = {str(row.iso3_code): row for row in ranking.itertuples(index=False)}
    valid_values = ranking.value.dropna()
    max_value = float(valid_values.max()) if len(valid_values) else float('nan')
    geometry = _asia_geometry()
    for item in geometry:
        props = item['properties']
        iso = props['iso3']
        values = by_iso.get(iso)
        value = float(values.value) if values is not None else float('nan')
        name = str(values.country_name) if values is not None else props['name']
        x,y = _polygon_coordinates(item['geometry'])
        if not x:continue
        fmt = f'{value:,.2f} {prepared["unit"]}' if np.isfinite(value) else 'Data tidak tersedia'
        fig.add_trace(go.Scatter(
            x=x,y=y,mode='lines',fill='toself',
            fillcolor=_fill_for_value(value,max_value),
            line=dict(color='#FFFFFF',width=.75),
            hoveron='fills',hovertext=f'<b>{escape(name)}</b><br>{escape(fmt)}',
            hoverinfo='text',showlegend=False,
        ))
    # Singapore is omitted from the 1:110m Natural Earth country polygons.
    if 'SGP' in by_iso:
        v = by_iso['SGP']
        fig.add_trace(go.Scatter(
            x=[103.8198],y=[1.3521],mode='markers',
            marker=dict(size=5,color=_fill_for_value(float(v.value),max_value),
                        line=dict(color='#FFFFFF',width=1)),
            hovertext=f'<b>Singapore</b><br>{float(v.value):,.2f} {escape(prepared["unit"])}',
            hoverinfo='text',showlegend=False,
        ))
    fig.update_xaxes(visible=False,range=[23,156],fixedrange=True,
                     showgrid=False,zeroline=False)
    fig.update_yaxes(visible=False,range=[-18,59],fixedrange=True,
                     showgrid=False,zeroline=False)
    fig.update_layout(margin=dict(l=3,r=3,t=35,b=3),
                      showlegend=False,hovermode='closest')
    return fig


def trend_figure(prepared: dict, height: int = 205) -> go.Figure:
    data = prepared['trends']
    fig = _figure_base('Tren tahunan · ' + prepared['indicator_name'],height)
    if data.value.notna().sum() == 0:
        return _no_data(fig,'Belum ada nilai indikator yang tersedia')
    fig.add_trace(go.Scatter(
        x=data.year_id, y=data.value, mode='lines+markers',
        line=dict(color=DARK,width=2.6), marker=dict(size=4.2,color='#506E5D'),
        fill='tozeroy', fillcolor='rgba(89,118,104,0.16)',
        hovertemplate='<b>%{x}</b><br>%{y:,.2f} '+escape(prepared['unit'])+'<extra></extra>',
        showlegend=False,
    ))
    fig.update_xaxes(title=None, dtick=4, showgrid=False, tickfont=dict(size=9),
                     zeroline=False)
    fig.update_yaxes(title=None, showgrid=True, gridcolor='#E6E7E1',
                     zeroline=False, tickformat='.2s', tickfont=dict(size=9))
    fig.update_layout(hovermode='x unified', margin=dict(l=45,r=15,t=36,b=26))
    return fig


def driver_figure(prepared: dict, height: int = 196) -> go.Figure:
    fig = _figure_base('Komposisi 7 penyebab kehilangan tutupan',height)
    drivers = prepared['drivers']
    total = float(drivers.value_for_pie.sum())
    if total <= 0:
        return _no_data(fig,'Belum ada nilai Drivers positif pada filter ini')
    fig.add_trace(go.Pie(
        labels=drivers['short'], values=drivers['value_for_pie'],
        hole=.68, sort=False, textinfo='none',
        marker=dict(colors=CLUSTER_COLORS[:len(drivers)], line=dict(color='white',width=1.4)),
        hovertemplate='<b>%{label}</b><br>%{value:,.2f} ha<br>%{percent}<extra></extra>',
        showlegend=True,
    ))
    fig.add_annotation(x=.257,y=.50,xref='paper',yref='paper',showarrow=False,
                       text='<b>7</b><br><span style="font-size:10px">kategori</span>',
                       font=dict(size=16,color=DARK),align='center')
    fig.update_layout(
        margin=dict(l=10,r=5,t=35,b=5),
        legend=dict(x=.57,y=.55,xanchor='left',yanchor='middle',
                    orientation='v',font=dict(size=9.5),traceorder='normal',
                    itemsizing='constant'),
        annotations=[*fig.layout.annotations],
    )
    fig.update_traces(domain=dict(x=[0,.52],y=[.05,.98]))
    return fig


def ranking_figure(prepared: dict, region: str, height: int = 196) -> go.Figure:
    if region == ALL_REGIONS:
        heading='7 negara teratas · ' + prepared['indicator_name']
        data=prepared['ranking'].head(7).sort_values('value')
        labels=data.country_name.astype(str)
        values=data.value
    else:
        heading='6 tahun tertinggi · ' + prepared['indicator_name']
        data=(prepared['trends'].dropna(subset=['value'])
              .nlargest(6,'value').sort_values('value'))
        labels=data.year_id.astype(str)
        values=data.value
    fig=_figure_base(heading,height)
    if data.empty:
        return _no_data(fig,'Tidak ada data untuk peringkat')
    fig.add_trace(go.Bar(
        y=labels, x=values, orientation='h',
        marker=dict(color='#506E5D',line=dict(width=0)),
        hovertemplate='<b>%{y}</b><br>%{x:,.2f} '+escape(prepared['unit'])+'<extra></extra>',
        showlegend=False,
    ))
    fig.update_xaxes(title=None,showgrid=True,gridcolor='#E6E7E1',
                     zeroline=False,tickformat='.2s',tickfont=dict(size=9))
    fig.update_yaxes(title=None,showgrid=False,tickfont=dict(size=10,color='#36533e'))
    fig.update_layout(margin=dict(l=115 if region==ALL_REGIONS else 55,
                                  r=12,t=34,b=22),bargap=.32)
    return fig


def _card(label: str, value: str, detail: str) -> str:
    """Text-only KPI to keep navigation and dashboard free of emoji icons."""
    return ('<div class="tp-kpi"><div class="tp-kpi-top">'
            f'{escape(label)}</div>'
            f'<div class="tp-kpi-value">{escape(value)}</div>'
            f'<div class="tp-kpi-foot">{escape(detail)}</div></div>')


def render_dashboard(cy: pd.DataFrame, money_formatter) -> None:
    """Streamlit frontend. Optimized for a single desktop viewport."""
    install_dashboard_css()
    rows = st.container(key='tp_dashboard_rows')
    heading_col, export_col = rows.columns([4, 1], vertical_alignment='center')
    heading_col.html('''<style>
    .stApp:has(#tp-dashboard-anchor) [data-testid="stHorizontalBlock"]:has(#tp-dashboard-anchor) {
        align-items:center!important;
    }
    .stApp:has(#tp-dashboard-anchor) [data-testid="stDownloadButton"] {
        margin:0;display:flex;justify-content:flex-end;
    }
    .stApp:has(#tp-dashboard-anchor) [data-testid="stDownloadButton"] button {
        background:#B8C6BB;color:#263C31;border-radius:99px;white-space:nowrap;
    }
    .stApp:has(#tp-dashboard-anchor) [data-testid="stHorizontalBlock"]:has(.st-key-tp_dash_years) {
        column-gap:clamp(1rem,2vw,2rem)!important;
    }
    .stApp:has(#tp-dashboard-anchor) [data-testid="stMain"] [data-testid="stVerticalBlock"].st-key-tp_dashboard_rows,
    .stApp:has(#tp-dashboard-anchor) [data-testid="stMain"] .st-key-tp_dashboard_rows > [data-testid="stVerticalBlock"] {
        row-gap:16px!important;
    }
    #tp-dashboard-anchor .tp-dashboard-sub {margin-bottom:0;}
    .stApp:has(#tp-dashboard-anchor) .tp-kpi-grid {margin-block:0;}
    </style><div id="tp-dashboard-anchor" class="tp-dashboard-hero">
      <div><div class="tp-dashboard-eyebrow">Dashboard</div>
        <div class="tp-dashboard-heading">Forest &amp; Carbon Overview</div>
      </div>
    </div>''')

    if cy.empty:
        info_note('Belum ada data. Admin perlu menjalankan proses ETL terlebih dahulu.', area=rows)
        return

    choices = [ALL_REGIONS] + sorted(cy.country_name.dropna().astype(str).unique())
    period_col, area_col, metric_col = rows.columns([1.15, 1, 1.2], gap='medium')
    with period_col:
        years = st.slider('Rentang tahun', min_value=min(YEARS), max_value=max(YEARS),
                          value=(min(YEARS),max(YEARS)), key='tp_dash_years')
    with area_col:
        region = st.selectbox('Wilayah', choices, index=0, key='tp_dash_region')
    with metric_col:
        indicator = st.selectbox('Indikator pada peta & grafik',
                                 list(INDICATORS), index=0,key='tp_dash_indicator')

    data = prepare_dashboard(cy,years,region,indicator)
    if data['empty']:
        rows.warning('Tidak ada data untuk filter yang dipilih.')
        return
    with export_col:
        st.download_button('Unduh CSV',
                           data['frame'].to_csv(index=False).encode('utf-8-sig'),
                           'dashboard_filter.csv', 'text/csv',
                           use_container_width=False, key='tp_dash_export_csv')
    kpi = data['totals']
    money = lambda v: '—' if pd.isna(v) else money_formatter(v)
    export_usd = kpi['export'] * 1000 if pd.notna(kpi['export']) else float('nan')
    cards = [
        _card('Tree cover loss',money(kpi['tree_loss'])+' ha' if pd.notna(kpi['tree_loss']) else '—',
              'Akumulasi 7 penyebab teramati'),
        _card('Emisi karbon bruto', money(kpi['carbon'])+' Mg CO₂e' if pd.notna(kpi['carbon']) else '—',
              'Akumulasi nilai emisi bruto'),
        _card('Ekspor roundwood', 'US$ '+money(export_usd) if pd.notna(export_usd) else '—',
              'FAOSTAT · Export value'),
        _card('Negara dengan data',str(data['country_coverage']),
              f"Dari {data['country_target']} negara dalam filter"),
    ]
    rows.html('<div class="tp-kpi-grid">'+''.join(cards)+'</div>')

    top_map, top_trend = rows.columns([1.17,1],gap='small')
    with top_map:
        st.plotly_chart(map_figure(data),use_container_width=True,
                        config={'displayModeBar':False},key='tp_geo')
    with top_trend:
        st.plotly_chart(trend_figure(data),use_container_width=True,
                        config={'displayModeBar':False},key='tp_trend')
    bottom_drivers, bottom_ranking = rows.columns([1,1.17],gap='small')
    with bottom_drivers:
        st.plotly_chart(driver_figure(data),use_container_width=True,
                        config={'displayModeBar':False},key='tp_drivers')
    with bottom_ranking:
        st.plotly_chart(ranking_figure(data,region),use_container_width=True,
                        config={'displayModeBar':False},key='tp_ranking')
