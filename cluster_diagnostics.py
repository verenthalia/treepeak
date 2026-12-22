"""
silhouette knife dan pca 
"""

from __future__ import annotations
from dataclasses import dataclass
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from sklearn.decomposition import PCA
from sklearn.metrics import silhouette_samples

# Match the existing Streamlit dashboard cluster palette.
from journal_charts import COLORS as PALETTE


@dataclass
class ClusterDiagnostics:
    samples: pd.DataFrame
    mean_silhouette: float
    explained_variance: tuple[float, float]
    feature_count: int
    country_count: int
    cluster_count: int
    singleton_clusters: list[int]


def build_cluster_diagnostics(scaled_features: pd.DataFrame,
                              assignments: pd.DataFrame) -> ClusterDiagnostics:
    """Country-level silhouette & PCA using scaled features, matched by ID.

    Uses stored labels as provided. Never reassigns/retrains K-Means, which is
    important when visualizing a previously saved run.
    """
    needed_assign = {'country_id', 'cluster_label'}
    if not needed_assign.issubset(assignments.columns):
        raise ValueError('Keanggotaan harus mempunyai country_id dan cluster_label.')
    if 'country_id' not in scaled_features.columns:
        raise ValueError('Fitur hasil normalisasi harus memiliki country_id.')
    if scaled_features.country_id.duplicated().any() or assignments.country_id.duplicated().any():
        raise ValueError('country_id tidak boleh berulang dalam satu run.')
    feature_names = [col for col in scaled_features.columns if col != 'country_id']
    if len(feature_names) < 2:
        raise ValueError('Silhouette dan PCA membutuhkan minimal dua fitur aktif.')
    members = assignments[['country_id', 'cluster_label']].copy()
    members['country_name'] = (assignments['country_name'].astype(str).to_numpy()
                               if 'country_name' in assignments.columns
                               else assignments.country_id.astype(str).to_numpy())
    merged = members.merge(scaled_features[['country_id'] + feature_names], on='country_id',
                           how='left', validate='one_to_one', indicator=True)
    if merged['_merge'].ne('both').any() or len(merged) != len(scaled_features):
        raise ValueError('Negara yang diplot harus identik dengan peserta K-Means.')
    if merged.cluster_label.isna().any():
        raise ValueError('Ada label cluster kosong.')
    numeric_labels = pd.to_numeric(merged.cluster_label, errors='raise')
    if not np.isfinite(numeric_labels.astype(float)).all() or (numeric_labels % 1 != 0).any():
        raise ValueError('Nomor cluster tidak valid.')
    labels = numeric_labels.astype(int).to_numpy()
    X = merged[feature_names].to_numpy(dtype=float)
    if not np.isfinite(X).all():
        raise ValueError('Fitur K-Means harus sudah lengkap, dinormalisasi, dan bernilai finite.')
    n = len(labels)
    distinct = np.unique(labels)
    if not (2 <= len(distinct) <= n-1):
        raise ValueError('Silhouette memerlukan 2 hingga n-1 cluster untuk n negara.')
    scores = silhouette_samples(X, labels, metric='euclidean')
    projected = PCA(n_components=2, svd_solver='full').fit(X)
    two_dim = projected.transform(X)
    variance = tuple(float(x) for x in projected.explained_variance_ratio_)
    counts = pd.Series(labels).value_counts()
    samples = merged[['country_id', 'country_name', 'cluster_label']].copy()
    samples['silhouette_value'] = scores
    samples['pc1'] = two_dim[:, 0]
    samples['pc2'] = two_dim[:, 1]
    samples['cluster_size'] = [int(counts[l]) for l in labels]
    samples['singleton'] = samples.cluster_size.eq(1)
    samples = samples.sort_values(['cluster_label', 'silhouette_value', 'country_name']).reset_index(drop=True)
    return ClusterDiagnostics(
        samples=samples,
        mean_silhouette=float(scores.mean()),
        explained_variance=variance,
        feature_count=len(feature_names),
        country_count=n,
        cluster_count=len(distinct),
        singleton_clusters=sorted(int(k) for k in counts[counts.eq(1)].index.tolist()),
    )


def plot_silhouette_knife(diagnostic: ClusterDiagnostics) -> go.Figure:
    """Classical filled silhouette bars, one blade/bar per participating country."""
    fig = go.Figure()
    rows = diagnostic.samples
    sizes = rows.groupby('cluster_label').size().to_dict()
    current_y = 0
    ticks, tick_names = [], []
    for idx, cluster in enumerate(sorted(rows.cluster_label.unique())):
        part = rows.loc[rows.cluster_label.eq(cluster)].sort_values('silhouette_value')
        y = np.arange(current_y, current_y + len(part))
        vals = part.silhouette_value.to_numpy(dtype=float)
        fig.add_trace(go.Bar(
            x=vals, y=y, orientation='h', width=0.90,
            name=f'Klaster {cluster} (n={sizes[cluster]})',
            marker=dict(color=PALETTE[idx % len(PALETTE)], line=dict(width=0)),
            customdata=np.column_stack([
                part.country_name.astype(str).to_numpy(),
                part.cluster_label.to_numpy(dtype=int),
            ]),
            hovertemplate=('<b>%{customdata[0]}</b><br>Cluster %{customdata[1]}'
                           '<br>Silhouette: %{x:.4f}<extra></extra>'),
        ))
        ticks.extend(y.tolist())
        tick_names.extend(part.country_name.astype(str).tolist())
        current_y += len(part) + 2  # visible separation between clusters
    fig.add_vline(x=diagnostic.mean_silhouette, line_dash='dash',
                  line_color='black', line_width=2,
                  annotation_text=f'Rerata = {diagnostic.mean_silhouette:.3f}',
                  annotation_position='top left',
                  annotation_font_color='#263C31')
    fig.add_vline(x=0, line_color='#98AA9B', line_width=1)
    x_min = min(-0.20, float(rows.silhouette_value.min()) - 0.06)
    fig.update_layout(
        title='Silhouette plot',
        xaxis=dict(title='Koefisien silhouette per negara', range=[max(-1, x_min), 1.02],
                   zeroline=False, gridcolor='#E4EAE4'),
        yaxis=dict(title='Negara diurutkan dalam klaster', tickmode='array', tickvals=ticks,
                   ticktext=tick_names if len(rows) <= 40 else [''] * len(rows),
                   autorange=True, showgrid=False),
        template='plotly_white',
        font=dict(family='Arial, sans-serif', size=12),
        barmode='overlay',
        height=max(430, 36 * len(rows) + 170),
        margin=dict(t=78, b=55, l=115, r=25),
        legend=dict(orientation='h', x=0, y=-0.14, yanchor='top'),
    )
    return fig


def plot_pca_scatter(diagnostic: ClusterDiagnostics, show_labels: bool = True) -> go.Figure:
    """PCA 2D scatter of original 216D model-space; label is never recomputed."""
    fig = go.Figure()
    rows = diagnostic.samples
    for idx, cluster in enumerate(sorted(rows.cluster_label.unique())):
        part = rows.loc[rows.cluster_label.eq(cluster)]
        color = PALETTE[idx % len(PALETTE)]
        fig.add_trace(go.Scatter(
            x=part.pc1, y=part.pc2,
            mode='markers+text' if show_labels else 'markers',
            text=part.country_name if show_labels else None,
            textposition='top center', textfont=dict(size=10),
            name=f'Klaster {cluster}',
            marker=dict(size=12, color=color, opacity=0.90,
                        line=dict(width=1.4, color='white')),
            customdata=np.column_stack([
                part.country_name.astype(str).to_numpy(),
                part.silhouette_value.round(5).to_numpy(dtype=float),
            ]),
            hovertemplate=('<b>%{customdata[0]}</b><br>Cluster '+str(cluster)
                           +'<br>PC1: %{x:.2f}<br>PC2: %{y:.2f}'
                           '<br>Silhouette: %{customdata[1]:.4f}<extra></extra>'),
        ))
        # A group center in PCA coordinates is the PCA projection of that
        # K-Means centroid (PCA is linear). No fake centroid in raw units.
        fig.add_trace(go.Scatter(
            x=[float(part.pc1.mean())], y=[float(part.pc2.mean())],
            mode='markers', name=f'Pusat Cluster {cluster}',
            marker=dict(symbol='x', size=15, color=color, line=dict(width=2)),
            showlegend=False,
            hovertemplate=f'Pusat Cluster {cluster} pada PCA 2D<extra></extra>',
        ))
    v1, v2 = diagnostic.explained_variance
    fig.update_layout(
        title='Proyeksi PCA dari fitur yang digunakan K-Means',
        xaxis_title=f'PC1 ({v1 * 100:.1f}%)',
        yaxis_title=f'PC2 ({v2 * 100:.1f}%)',
        template='plotly_white', font=dict(family='Arial, sans-serif', size=12), height=560,
        margin=dict(t=75, b=50, l=55, r=25),
        legend=dict(orientation='h', x=0, y=-0.16, yanchor='top'),
        hovermode='closest',
    )
    fig.update_xaxes(zeroline=True, zerolinecolor='#CAD6CC', gridcolor='#E4EAE4')
    fig.update_yaxes(zeroline=True, zerolinecolor='#CAD6CC', gridcolor='#E4EAE4')
    return fig
