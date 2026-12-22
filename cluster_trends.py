"""
grafik tren 9 indikator per cluster
"""
from __future__ import annotations
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from config import YEARS, DRIVER_MAP

# Nama fitur di Data Warehouse (nilai tingkat negara dan tahun, satuan asli).
INDICATORS = [
    (key, name, 'ha', 1_000.0, 'ribu ha')
    for name, key in DRIVER_MAP.items()
] + [
    ('carbon', 'Gross Carbon Emissions', 'Mg CO₂e', 1_000_000.0, 'juta Mg CO₂e'),
    ('export', 'Export Roundwood', '1000 USD', 1.0, 'ribu USD'),
]
from journal_charts import COLORS as PALETTE


def build_cluster_trends(wide: pd.DataFrame, assignments: pd.DataFrame,
                         statistic: str = 'mean') -> pd.DataFrame:
    """Return 9 × 24 × K trend observations from RAW annual input values.

    Each line: arithmetic mean or median among participating countries in
    that particular cluster/year. NULL stays missing, never changed to zero.
    """
    if statistic not in ('mean', 'median'):
        raise ValueError('statistic harus mean atau median')
    fields = {'country_id', 'cluster_label'}
    if not fields.issubset(assignments.columns):
        raise ValueError('Keanggotaan cluster perlu country_id dan cluster_label.')
    if 'country_id' not in wide.columns:
        raise ValueError('Matriks wide perlu country_id.')
    if (assignments.country_id.duplicated().any()
            or wide.country_id.duplicated().any()):
        raise ValueError('Setiap negara harus unik dalam satu model run.')
    needed = [f'{name}_{y}' for name, *_ in INDICATORS for y in YEARS]
    missing_cols = sorted(set(needed) - set(wide.columns))
    if missing_cols:
        raise ValueError('Fitur tahunan tidak lengkap: ' + ', '.join(missing_cols[:5]))
    joined = assignments[['country_id', 'cluster_label']].merge(
        wide[['country_id'] + needed], on='country_id', how='left',
        validate='one_to_one', indicator=True)
    if joined['_merge'].ne('both').any():
        raise ValueError('Ada negara hasil cluster yang hilang dari matriks sumber.')
    rows = []
    for cluster, group in joined.groupby('cluster_label', sort=True):
        count = len(group)
        for key, title, unit, divisor, plot_unit in INDICATORS:
            for y in YEARS:
                col = f'{key}_{y}'
                vals = pd.to_numeric(group[col], errors='coerce')
                valid = vals.dropna()
                v = float(valid.mean() if statistic == 'mean' else valid.median()) if len(valid) else np.nan
                rows.append({
                    'cluster_label': int(cluster), 'cluster': f'Cluster {int(cluster)}',
                    'n_countries': count, 'n_valid': int(len(valid)),
                    'year': int(y), 'indicator_code': key, 'indicator': title,
                    'value': v, 'unit': unit,
                    'value_plot': v / divisor, 'plot_unit': plot_unit,
                    'statistic': statistic,
                })
    return pd.DataFrame(rows)


def plot_cluster_trends(trends: pd.DataFrame, chart_title='Tren Tahunan per Cluster (2001–2024)'):
    """3 × 3 line plot of seven Drivers plus Carbon and Export."""
    titles = [name for _, name, *_ in INDICATORS]
    fig = make_subplots(rows=3, cols=3, subplot_titles=titles,
                        vertical_spacing=0.12, horizontal_spacing=0.09)
    clusters = sorted(trends.cluster_label.unique().tolist())
    sizes = trends.groupby('cluster_label').n_countries.first().to_dict()
    for i, (key, _, unit, divisor, plot_unit) in enumerate(INDICATORS):
        r, c = divmod(i, 3)
        for j, cl in enumerate(clusters):
            sub = trends[(trends.indicator_code == key) & (trends.cluster_label == cl)].sort_values('year')
            fig.add_trace(go.Scatter(
                x=sub.year, y=sub.value_plot, mode='lines+markers',
                name=f'Cluster {cl} (n={sizes[cl]})', legendgroup=f'cluster{cl}',
                showlegend=(i == 0), line=dict(color=PALETTE[j % len(PALETTE)], width=2.4,
                    dash=("solid", "dash", "dot")[j % 3]),
                marker=dict(size=4.2, color=PALETTE[j % len(PALETTE)]), customdata=sub[['value', 'n_valid']].to_numpy(),
                hovertemplate=(f'<b>{titles[i]}</b><br>Cluster {cl} · %{{x}}'
                               f'<br>%{{customdata[0]:,.2f}} {unit}'
                               '<br>Negara tercatat: %{customdata[1]}<extra></extra>')
            ), row=r+1, col=c+1)
        fig.update_xaxes(tickmode='array', tickvals=[2001,2005,2009,2013,2017,2021,2024],
                         tickangle=-45, showgrid=True, gridcolor='#E4EAE4', row=r+1, col=c+1)
        fig.update_yaxes(title_text=plot_unit, title_font_size=10, showgrid=True,
                         gridcolor='#E4EAE4', row=r+1, col=c+1)
    fig.update_layout(
        title=dict(text=chart_title, x=0.5, xanchor='center', font=dict(size=19)),
        height=1090, template='plotly_white',
        font=dict(family='Arial, sans-serif', size=12),
        margin=dict(t=128, b=65, l=70, r=32),
        paper_bgcolor='white', plot_bgcolor='white',
        legend=dict(orientation='h', x=0.5, xanchor='center', y=1.08,
                    yanchor='bottom', font=dict(size=12)),
        hovermode='closest',
    )
    fig.update_annotations(font=dict(size=13, color='#30463A'))
    return fig
