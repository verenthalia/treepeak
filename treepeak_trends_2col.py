"""
Grafik tren sembilan indikator per klaster dalam dua kolom.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from matplotlib.figure import Figure
from matplotlib.patches import Patch
from config import YEARS
from journal_charts import COLORS as PALETTE, INDICATORS

TITLE = 'Tren tahunan • median antarnegara dalam klaster'
TICKS = [YEARS[0], YEARS[(len(YEARS)-1)//2], YEARS[-1]]
N_COLS = 2
N_ROWS = (len(INDICATORS) + N_COLS - 1) // N_COLS


def build_cluster_trends(wide: pd.DataFrame, assignments: pd.DataFrame,
                         statistic: str = 'median') -> pd.DataFrame:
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
    if joined.empty or joined.cluster_label.isna().any():
        raise ValueError('Keanggotaan klaster belum lengkap.')
    rows = []
    for cluster, group in joined.groupby('cluster_label', sort=True):
        count = len(group)
        for key, title, unit in INDICATORS:
            for y in YEARS:
                col = f'{key}_{y}'
                vals = pd.to_numeric(group[col], errors='coerce')
                valid = vals[np.isfinite(vals)]
                v = float(valid.mean() if statistic == 'mean' else valid.median()) if len(valid) else np.nan
                rows.append({
                    'cluster_label': int(cluster), 'cluster': f'Klaster {int(cluster)}',
                    'n_countries': count, 'n_valid': int(len(valid)),
                    'year': int(y), 'indicator_code': key, 'indicator': title,
                    'value': v, 'unit': unit,
                    'value_plot': v, 'plot_unit': unit,
                    'statistic': statistic,
                })
    return pd.DataFrame(rows)


def _series(trends):
    sizes = trends.groupby('cluster_label', sort=True).n_countries.first()
    for i, (key, title, unit) in enumerate(INDICATORS):
        frame = trends.loc[trends.indicator_code.eq(key)]
        for j, (cl, size) in enumerate(sizes.items()):
            part = frame.loc[frame.cluster_label.eq(cl)].sort_values('year')
            yield i, title, unit, part, PALETTE[j % len(PALETTE)], f'Klaster {cl} (n={size})'


def _title(trends):
    return TITLE if trends.statistic.eq('median').all() else TITLE.replace('median', 'rerata')


def plot_cluster_trends(trends: pd.DataFrame):
    """Gambar 7: one annual observation per cluster, in the original units."""
    fig = Figure(figsize=(11.4, 14.6), layout='constrained')
    axes = fig.subplots(N_ROWS, N_COLS)
    handles = []
    for i, title, unit, part, color, label in _series(trends):
        ax = axes.flat[i]
        ax.plot(part.year, part.value, lw=1.9, color=color, label=label)
        if i == 0:
            handles.append(Patch(facecolor=color, label=label))
    for ax, (_, title, unit) in zip(axes.flat, INDICATORS):
        ax.set_title(title, fontsize=12, pad=6)
        ax.set_ylabel(unit, fontsize=10)
        ax.set_xticks(TICKS)
        ax.tick_params(labelsize=9.5)
        ax.ticklabel_format(axis='y', style='sci', scilimits=(-4,4), useOffset=False)
        ax.yaxis.get_offset_text().set_fontsize(9)
    fig.suptitle(_title(trends), fontsize=15)
    # The tenth cell holds the shared legend; all nine indicator panels
    # retain equal width and the same units and cluster colors.
    for ax in axes.flat[len(INDICATORS):]:
        ax.set_axis_off()
    axes.flat[-1].legend(handles=handles, loc='center', ncols=1 if len(handles)<=4 else 2,
                         fontsize=11, frameon=True, columnspacing=1.2)
    return fig


def interactive_trends(trends):
    """Optional hover detail using the same nine series and original units."""
    specs = [[{} if r * N_COLS + c < len(INDICATORS) else None
              for c in range(N_COLS)] for r in range(N_ROWS)]
    fig = make_subplots(rows=N_ROWS, cols=N_COLS, specs=specs,
                        subplot_titles=[x[1] for x in INDICATORS],
                        vertical_spacing=.06, horizontal_spacing=.14)
    for i, title, unit, part, color, label in _series(trends):
        row, col = i//N_COLS+1, i%N_COLS+1
        fig.add_trace(go.Scatter(
            x=part.year, y=part.value, mode='lines', name=label,
            legendgroup=label, showlegend=i==0, line=dict(color=color,width=2),
            customdata=part.n_valid.to_numpy(),
            hovertemplate=(f'<b>{title}</b><br>{label} · %{{x}}<br>%{{y:,.2f}} {unit}'
                           '<br>Negara tercatat: %{customdata}<extra></extra>')),
            row=row,col=col)
        fig.update_xaxes(tickmode='array',tickvals=TICKS,showgrid=False,row=row,col=col)
        fig.update_yaxes(title_text=unit,title_font_size=11,showgrid=False,
                         zeroline=False,row=row,col=col)
    fig.update_layout(title=dict(text=_title(trends),x=.5,xanchor='center'),
                      template='plotly_white',height=1460,margin=dict(t=90,b=100,l=70,r=32),
                      legend=dict(orientation='h',x=.5,xanchor='center',y=-.07,yanchor='top'))
    fig.update_annotations(font=dict(size=13))
    return fig
