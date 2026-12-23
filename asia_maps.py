"""Country-level Asia maps with explicit geographic-coordinate axes.

The bundled Natural Earth 1:110m polygons are public-domain geography.
No external map tiles are requested, and map rendering never alters model results.
"""
from __future__ import annotations

from functools import lru_cache
from html import escape
import json
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from matplotlib.figure import Figure
from matplotlib.patches import Patch, Polygon
from matplotlib.ticker import FixedLocator, FuncFormatter

from journal_charts import COLORS

ASSET = Path(__file__).resolve().parent / 'assets' / 'asia_naturalearth_110m.geojson'
LON_RANGE = (23, 156)
LAT_RANGE = (-18, 59)
NO_DATA = '#E1E3E0'
BORDER = '#3C4641'
GRID = '#B8C1BA'
TITLE = 'Peta persebaran cluster negara di Asia'
SGP_COORD = (103.8198, 1.3521)


@lru_cache(maxsize=1)
def asia_geometry():
    with ASSET.open(encoding='utf-8') as file:
        return json.load(file)['features']


def polygon_rings(geometry):
    if geometry['type'] == 'Polygon':
        return [geometry['coordinates'][0]]
    if geometry['type'] == 'MultiPolygon':
        return [part[0] for part in geometry['coordinates']]
    return []


def polygon_coordinates(geometry):
    x, y = [], []
    for outer in polygon_rings(geometry):
        for lon, lat, *_ in outer:
            x.append(float(lon))
            y.append(float(lat))
        x.append(None)
        y.append(None)
    return x, y


def degree_label(value, longitude):
    if value == 0:
        return '0°'
    direction = ('E' if value > 0 else 'W') if longitude else ('N' if value > 0 else 'S')
    return f'{abs(value):g}°{direction}'


def coordinate_ticks(compact=False):
    return (list(range(30, 151, 30 if compact else 15)),
            list(range(-10, 51, 20 if compact else 10)))


def apply_coordinate_axes(fig, *, compact=False, height=430, titles=True):
    """Plate carrée longitude/latitude plot with truthful degree values."""
    xt, yt = coordinate_ticks(compact)
    common = dict(
        visible=True, showline=True, mirror=True, linewidth=1, linecolor=BORDER,
        tickfont=dict(size=9 if compact else 11, color='#34443B'),
        ticks='outside', ticklen=4, tickcolor=BORDER, zeroline=False,
        fixedrange=True, showgrid=False, constrain='domain',
    )
    fig.update_xaxes(**common, type='linear', range=LON_RANGE,
                     tickmode='array', tickvals=xt,
                     ticktext=[degree_label(v, True) for v in xt],
                     title_text='Bujur' if titles else None, title_standoff=5)
    fig.update_yaxes(**common, type='linear', range=LAT_RANGE,
                     tickmode='array', tickvals=yt,
                     ticktext=[degree_label(v, False) for v in yt],
                     scaleanchor='x', scaleratio=1,
                     title_text='Lintang' if titles else None, title_standoff=4)
    # The dashed graticule is above the country fills so it remains visible on land.
    # The grid is light and cannot change which country has which data.
    for lon in xt:
        fig.add_shape(type='line', x0=lon, x1=lon, y0=LAT_RANGE[0], y1=LAT_RANGE[1],
                      line=dict(color='rgba(95,112,101,0.30)', width=.7, dash='dot'), layer='above')
    for lat in yt:
        fig.add_shape(type='line', x0=LON_RANGE[0], x1=LON_RANGE[1], y0=lat, y1=lat,
                      line=dict(color='rgba(95,112,101,0.30)', width=.7, dash='dot'), layer='above')
    fig.update_layout(height=height, template='plotly_white', plot_bgcolor='#FFFFFF',
                      paper_bgcolor='#FFFFFF', hovermode='closest',
                      margin=dict(l=49 if compact else 59, r=12, t=40, b=40 if titles else 29))
    return fig


def _country_entries(members, active_cluster=None):
    """Shared authoritative color assignment for browser chart and PNG."""
    labels = sorted(int(v) for v in members.cluster_label.dropna().unique())
    palette = {cl: COLORS[i % len(COLORS)] for i, cl in enumerate(labels)}
    by_iso = {}
    for row in members[['iso3_code','country_name','cluster_label']].dropna(subset=['iso3_code']).itertuples(index=False):
        if pd.isna(row.cluster_label):
            continue
        by_iso[str(row.iso3_code).upper()] = (str(row.country_name), int(row.cluster_label))
    def entry(iso, default):
        name, cluster = by_iso.get(iso, (default, None))
        visible = cluster if active_cluster is None or cluster == active_cluster else None
        return name, cluster, visible, palette.get(visible, NO_DATA)
    for f in asia_geometry():
        iso = f['properties']['iso3']
        yield iso, f['geometry'], *entry(iso, f['properties']['name'])
    # Singapore is below the boundary file's scale; a point retains its membership.
    if 'SGP' in by_iso:
        yield 'SGP', None, *entry('SGP', 'Singapore')


def _legend_text(cluster, active_cluster):
    if cluster is not None:
        return f'Cluster {cluster}'
    return 'Tidak tersedia' if active_cluster is None else 'Wilayah lain'


def cluster_map_figure(members, *, active_cluster=None, compact=False):
    fig = go.Figure()
    seen = set()
    for iso, geometry, name, cluster, display_cluster, color in _country_entries(members, active_cluster):
        legend = _legend_text(display_cluster, active_cluster)
        actual = f'Cluster {cluster}' if cluster is not None else 'Tidak tersedia'
        details = dict(name=legend, legendgroup=legend,
                       legendrank=display_cluster if display_cluster is not None else 1000,
                       showlegend=not compact and legend not in seen,
                       hovertext=f'<b>{escape(name)}</b><br>{actual}',
                       hoverinfo='text', meta=dict(iso3=iso, cluster=cluster))
        seen.add(legend)
        if geometry is None:
            fig.add_trace(go.Scatter(x=[SGP_COORD[0]], y=[SGP_COORD[1]], mode='markers',
                marker=dict(symbol='circle', size=7 if compact else 9, color=color,
                            line=dict(color=BORDER, width=.8)), **details))
        else:
            x, y = polygon_coordinates(geometry)
            if x:
                fig.add_trace(go.Scatter(x=x, y=y, mode='lines', fill='toself',
                    fillcolor=color, line=dict(color=BORDER, width=.5 if compact else .7),
                    hoveron='fills', **details))
    apply_coordinate_axes(fig, compact=compact, height=275 if compact else 455,
                          titles=not compact)
    count = int(members.cluster_label.nunique())
    fig.update_layout(
        title=None if compact else dict(text=TITLE, x=.5, xanchor='center',
                                        font=dict(size=15, color='#263C31')),
        showlegend=not compact,
        legend=dict(x=.99,y=.99,xanchor='right',yanchor='top',
                    bgcolor='rgba(255,255,255,0.90)',bordercolor='#C9CEC9',
                    borderwidth=1,font=dict(size=10),traceorder='normal'),
        margin_t=16 if compact else 46,
    )
    if count > 4 and not compact:
        fig.update_layout(legend=dict(orientation='h',x=.5,y=-.22,xanchor='center',
                                      yanchor='top'), margin_b=115)
    if not compact:
        fig.add_annotation(x=26, y=55, text='N<br>↑', showarrow=False,
                           font=dict(size=13,color=BORDER), bgcolor='rgba(255,255,255,.75)')
    return fig


def cluster_map_png(members):
    """Publication-friendly PNG figure from exactly the same coordinates/colors."""
    fig = Figure(figsize=(10.8, 6.45), layout='constrained')
    ax = fig.subplots()
    for iso, geometry, name, cluster, displayed, color in _country_entries(members):
        if geometry is None:
            ax.scatter(*SGP_COORD, color=color, s=24, edgecolors=BORDER, linewidth=.6, zorder=4)
        else:
            for ring in polygon_rings(geometry):
                ax.add_patch(Polygon([(p[0], p[1]) for p in ring], closed=True,
                                     facecolor=color, edgecolor=BORDER, linewidth=.55, zorder=2))
    xt, yt = coordinate_ticks()
    ax.set(xlim=LON_RANGE, ylim=LAT_RANGE, xlabel='Bujur', ylabel='Lintang', title=TITLE)
    ax.set_aspect('equal', adjustable='box')
    ax.xaxis.set_major_locator(FixedLocator(xt))
    ax.yaxis.set_major_locator(FixedLocator(yt))
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, pos: degree_label(v, True)))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, pos: degree_label(v, False)))
    ax.set_axisbelow(False)
    ax.grid(True, color=GRID, linewidth=.65, linestyle='--', alpha=.8)
    ax.tick_params(labelsize=10)
    for spine in ax.spines.values():
        spine.set_color(BORDER)
    ax.annotate('N', xy=(26.5, 56), xytext=(26.5, 50.5),
                ha='center', va='top', fontsize=10,
                arrowprops=dict(arrowstyle='-|>', color=BORDER, lw=1.25), color=BORDER)
    labels = sorted(int(v) for v in members.cluster_label.dropna().unique())
    handles = [Patch(facecolor=COLORS[i % len(COLORS)], edgecolor=BORDER,
                     label=f'Cluster {cl}') for i,cl in enumerate(labels)]
    handles += [Patch(facecolor=NO_DATA, edgecolor=BORDER, label='Tidak tersedia')]
    if len(labels) > 4:
        ax.legend(handles=handles, loc='upper center', bbox_to_anchor=(.5,-.13),
                  ncols=3, frameon=True, fontsize=9)
    else:
        ax.legend(handles=handles, loc='upper right', framealpha=.95, fontsize=10)
    return fig
