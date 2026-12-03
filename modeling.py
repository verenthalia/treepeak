"""
log1p/z-score, kmeans, 3 skor, borda, label & profil

"""
from __future__ import annotations

from dataclasses import dataclass
import numpy as np
import pandas as pd
from scipy.spatial.distance import cdist
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score, davies_bouldin_score
from sklearn.preprocessing import StandardScaler

from config import YEARS, DRIVER_NAMES, WIDE_NAMES

YEARLY_MODE = '216 fitur tahunan'


@dataclass
class ModelResult:
    scores: pd.DataFrame
    countries: pd.DataFrame
    distances: pd.DataFrame
    profile: pd.DataFrame
    country_metrics: pd.DataFrame  # nine raw-unit totals + dominant driver per country
    elbow_k: int
    silhouette_k: int
    dbi_k: int
    borda_k: int
    chosen_k: int
    silhouette: float
    dbi: float
    borda_points: float
    inertia: float
    number_features: int
    feature_mode: str
    excluded: list[str]
    scaling_method: str
    scaled_features: pd.DataFrame  # country_id + EXACT input used by K-Means
    scaler_parameters: dict        # per-feature means & scales, for reproducibility
    removed_constant_features: list[str]


def borda_ranking(scores: pd.DataFrame) -> pd.DataFrame:
    """Give every candidate K an equal-weight Borda rank for three criteria.

    Elbow is NOT ranked by raw inertia (which decreases with increasing k).
    Its preference score is positive perpendicular deviation below the line
    joining the first and last points of the min-max normalized inertia curve.
    Endpoint candidates have zero elbow strength. This is an explicitly
    operationalized knee heuristic, not an intrinsic statistical validity index.

    Larger Silhouette and elbow_strength are better; smaller DBI is better.
    Ties use average rank; Borda points for m alternatives = m - mean_rank.
    Higher total Borda points wins. Deterministic ties favor higher silhouette,
    lower DBI, more pronounced knee and finally smaller K.
    """
    required = {'k', 'inertia', 'silhouette', 'dbi'}
    if not required.issubset(scores.columns):
        raise ValueError('Skor Borda membutuhkan k, inertia, silhouette, dan DBI.')
    out = scores.sort_values('k').copy().reset_index(drop=True)
    if len(out) < 3:
        raise ValueError('Elbow membutuhkan sedikitnya tiga kandidat K.')
    vals = out[['k', 'inertia', 'silhouette', 'dbi']].to_numpy(dtype=float)
    if not np.isfinite(vals).all():
        raise ValueError('Nilai evaluasi tidak boleh NaN atau tak hingga.')
    if out.k.duplicated().any() or not out.k.is_monotonic_increasing:
        raise ValueError('K kandidat harus unik dan berurutan.')
    ks = out.k.to_numpy(dtype=float)
    inertias = out.inertia.to_numpy(dtype=float)
    k_range = ks.max() - ks.min()
    i_range = inertias.max() - inertias.min()
    strength = np.zeros(len(out), dtype=float)
    if k_range > 0 and i_range > 0:
        x = (ks - ks.min()) / k_range
        y = (inertias - inertias.min()) / i_range
        # For an ideal decreasing inertia curve, elbows bend BELOW the chord.
        # Negative values imply no such knee and are clipped at zero.
        strength = np.maximum(0.0, (1.0 - x - y) / np.sqrt(2.0))
        strength[[0, -1]] = 0.0
    out['elbow_strength'] = strength
    out['rank_elbow'] = out.elbow_strength.rank(ascending=False, method='average')
    out['rank_silhouette'] = out.silhouette.rank(ascending=False, method='average')
    out['rank_dbi'] = out.dbi.rank(ascending=True, method='average')
    count = len(out)
    for criterion in ('elbow', 'silhouette', 'dbi'):
        out[f'points_{criterion}'] = count - out[f'rank_{criterion}']
    out['borda_points'] = out[['points_elbow', 'points_silhouette', 'points_dbi']].sum(axis=1)
    # Distinguish Borda ties using fixed declared secondary criteria.
    ordering = out.sort_values(['borda_points', 'silhouette', 'dbi', 'elbow_strength', 'k'],
                               ascending=[False, False, True, False, True]).index.tolist()
    ranks = {int(ix): pos + 1 for pos, ix in enumerate(ordering)}
    out['borda_rank'] = [ranks[i] for i in range(len(out))]
    out['borda_winner'] = out.borda_rank.eq(1)
    return out


def elbow_k_from_inertia(scores: pd.DataFrame) -> int:
    """Return knee candidate using the same ranking as Borda."""
    ranked = borda_ranking(scores)
    return int(ranked.sort_values(['elbow_strength', 'k'], ascending=[False, True]).iloc[0].k)


def feature_frame(wide: pd.DataFrame, mode: str = YEARLY_MODE) -> pd.DataFrame:
    """216 input columns: 7 drivers + carbon + export for each year 2001-2024.

    Subnational data must already have been aggregated by ETL to country/year
    (and country/year/driver for tree cover). Each row is one country.
    """
    if mode != YEARLY_MODE:
        raise ValueError('Penelitian ini menggunakan hanya 216 fitur tahunan (2001–2024).')
    if len(WIDE_NAMES) != 216:
        raise RuntimeError('Daftar fitur tidak lagi berjumlah 216; periksa config.py.')
    return wide[WIDE_NAMES].copy()


def prepare_scaled_features(wide: pd.DataFrame, feature_mode: str = YEARLY_MODE,
                            scaling_method: str = 'Z-score'):
    """Recreate the exact 216-feature K-Means matrix for new or saved runs.

    Returns (eligible source rows, scaled frame, scaler metadata, removed
    constant columns, excluded country names). Never writes this to MySQL.
    """
    if scaling_method not in ('Z-score', 'log1p + Z-score'):
        raise ValueError('Metode preprocessing tidak dikenal.')
    X = feature_frame(wide, feature_mode)
    eligible = X.notna().all(axis=1)
    excluded = wide.loc[~eligible, 'country_name'].astype(str).tolist()
    X = X.loc[eligible].copy()
    participating = wide.loc[eligible].copy()
    if len(X) < 5:
        raise ValueError(
            f'Hanya {len(X)} negara dengan data Drivers, Carbon, dan Export lengkap. '
            'Minimal 5 negara diperlukan untuk mengevaluasi sedikitnya tiga nilai K '
            '(2, 3, dan 4) dengan Elbow, Silhouette, DBI, serta Borda Count. '
            'Periksa kelengkapan pada Kelola Data; tidak dilakukan imputasi otomatis.')

    # Drop features with identical values; never make up missing observations.
    variable = X.nunique(dropna=False).gt(1)
    removed = X.columns[~variable].tolist()
    X = X.loc[:, variable]
    if X.shape[1] < 2:
        raise ValueError('Kurang dari dua fitur gabungan yang bervariasi.')
    raw = X.to_numpy(dtype=float)
    if not np.isfinite(raw).all():
        raise ValueError('Nilai fitur mengandung NaN/Inf sesudah pemeriksaan.')
    if scaling_method == 'log1p + Z-score':
        if np.any(raw < 0):
            raise ValueError('Log1p memerlukan seluruh nilai input nonnegatif.')
        raw = np.log1p(raw)
    scaler = StandardScaler()
    z = scaler.fit_transform(raw)
    # Keep the exact standardized model matrix in a country-keyed dataframe.
    scaled = pd.DataFrame(z, columns=X.columns)
    scaled.insert(0, 'country_id', participating.country_id.astype(int).to_numpy())
    scaler_params = {
        'feature_names': list(X.columns),
        'mean': [float(v) for v in scaler.mean_],
        'scale': [float(v) for v in scaler.scale_],
        'removed_constant_features': removed,
        'log1p_applied': scaling_method == 'log1p + Z-score',
    }

    return participating, scaled, scaler_params, removed, excluded


def analyze(wide: pd.DataFrame, feature_mode: str = YEARLY_MODE,
            max_k: int = 9, force_k: int | None = None,
            scaling_method: str = 'Z-score') -> ModelResult:
    """Cluster countries on treecover drivers, carbon AND export together."""
    participating, scaled, scaler_params, removed, excluded = prepare_scaled_features(
        wide, feature_mode=feature_mode, scaling_method=scaling_method)
    z = scaled.drop(columns=['country_id']).to_numpy(dtype=float)
    X = scaled.drop(columns=['country_id'])
    evaluations = []
    models = {}
    for k in range(2, min(int(max_k), len(X) - 1) + 1):
        km = KMeans(n_clusters=k, random_state=42, n_init=30)
        labels = km.fit_predict(z)
        sizes = np.bincount(labels, minlength=k)
        if len(np.unique(labels)) != k:
            continue
        evaluations.append({
            'k': int(k), 'inertia': float(km.inertia_),
            'silhouette': float(silhouette_score(z, labels)),
            'dbi': float(davies_bouldin_score(z, labels)),
            'min_cluster_size': int(sizes.min()),
            'max_cluster_size': int(sizes.max()),
            'singleton_clusters': int((sizes == 1).sum()),
        })
        models[k] = km
    if not evaluations:
        raise ValueError('Tidak ada kandidat K yang layak.')
    scores = borda_ranking(pd.DataFrame(evaluations))
    elbow_k = int(scores.sort_values(['elbow_strength', 'k'],
                                    ascending=[False, True]).iloc[0].k)
    silhouette_k = int(scores.sort_values(['silhouette', 'k'],
                                         ascending=[False, True]).iloc[0].k)
    dbi_k = int(scores.sort_values(['dbi', 'k'],
                                  ascending=[True, True]).iloc[0].k)
    borda_k = int(scores.loc[scores.borda_winner, 'k'].iloc[0])
    # Normally K is chosen exclusively by Borda. Explicit override is retained
    # only for offline sensitivity analysis/tests, not exposed in Streamlit.
    chosen_k = int(borda_k if force_k is None else force_k)
    if chosen_k not in models:
        raise ValueError('Nilai K berada di luar rentang yang tersedia.')
    selected = scores.loc[scores.k.eq(chosen_k)].iloc[0]
    model = models[chosen_k]
    old_labels = model.labels_

    # Cluster numbers are ordered by mean total loss; this is a display convention.
    totals = {
        d: participating[[f'{d}_{y}' for y in YEARS]].sum(axis=1, min_count=len(YEARS)).to_numpy(dtype=float)
        for d in DRIVER_NAMES
    }
    tree_loss = np.sum(np.stack(list(totals.values())), axis=0)
    ordered = sorted(np.unique(old_labels), key=lambda i: -float(tree_loss[old_labels == i].mean()))
    labels = np.asarray([ordered.index(old) + 1 for old in old_labels], dtype=int)
    centroids = model.cluster_centers_[ordered]
    distances = cdist(z, centroids, metric='euclidean')
    own_distance = distances[np.arange(len(z)), labels - 1]
    country_ids = participating.country_id.astype(int).to_numpy()
    country_names = participating.country_name.astype(str).to_numpy()
    countries = pd.DataFrame({
        'country_id': country_ids,
        'country_name': country_names,
        'cluster_label': labels,
        'distance_to_centroid': own_distance,
    }).sort_values(['cluster_label', 'distance_to_centroid']).reset_index(drop=True)
    distance_df = pd.DataFrame(distances, columns=[f'Cluster {i}' for i in range(1, chosen_k + 1)])
    distance_df.insert(0, 'country_name', country_names)
    distance_df.insert(0, 'country_id', country_ids)

    attributes = pd.DataFrame({
        'country_id': country_ids, 'country_name': country_names,
        'cluster_label': labels,
        'total_tree_loss_ha': tree_loss,
        'gross_emissions_mg_co2e': participating[
            [f'carbon_{y}' for y in YEARS]].sum(axis=1, min_count=len(YEARS)).to_numpy(dtype=float),
        'export_total_1000_usd': participating[
            [f'export_{y}' for y in YEARS]].sum(axis=1, min_count=len(YEARS)).to_numpy(dtype=float),
    })
    for driver, values in totals.items():
        attributes[f'{driver}_ha'] = values
    # Snapshot in original units for explaining WHY a country belongs to the
    # K-Means cluster. These are NOT a 9-feature substitute for 216 yearly inputs.
    country_metrics = attributes[['country_id', 'country_name', 'cluster_label']].copy()
    for driver in DRIVER_NAMES:
        country_metrics[f'{driver}_total_ha'] = attributes[f'{driver}_ha'].to_numpy(dtype=float)
    country_metrics['carbon_total_mg_co2e'] = attributes['gross_emissions_mg_co2e'].to_numpy(dtype=float)
    country_metrics['export_total_1000_usd'] = attributes['export_total_1000_usd'].to_numpy(dtype=float)

    # Only claim a dominant driver when one has a STRICTLY unique positive max.
    # All-zero rows and tied maxima have no single dominant driver.
    driver_matrix = country_metrics[[f'{d}_total_ha' for d in DRIVER_NAMES]].to_numpy(dtype=float)
    max_vals = driver_matrix.max(axis=1)
    max_counts = np.isclose(driver_matrix, max_vals[:, None], rtol=1e-12, atol=1e-10).sum(axis=1)
    dominant = [DRIVER_NAMES[int(np.argmax(row))] if v > 0 and n == 1 else None
                for row, v, n in zip(driver_matrix, max_vals, max_counts)]
    country_metrics['dominant_driver'] = dominant
    profile_rows = []
    for cluster, part in attributes.groupby('cluster_label'):
        for metric in ['total_tree_loss_ha', 'gross_emissions_mg_co2e',
                       'export_total_1000_usd'] + [f'{d}_ha' for d in DRIVER_NAMES]:
            profile_rows.append({
                'cluster_label': int(cluster), 'metric': metric,
                'metric_mean': float(part[metric].mean()),
                'country_count': len(part),
            })
    return ModelResult(
        scores=scores, countries=countries, distances=distance_df,
        profile=pd.DataFrame(profile_rows), country_metrics=country_metrics,
        elbow_k=elbow_k,
        silhouette_k=silhouette_k, dbi_k=dbi_k, borda_k=borda_k,
        chosen_k=chosen_k, silhouette=float(selected.silhouette),
        dbi=float(selected.dbi), borda_points=float(selected.borda_points),
        inertia=float(selected.inertia), number_features=int(X.shape[1]),
        feature_mode=feature_mode, excluded=excluded,
        scaling_method=scaling_method, scaled_features=scaled,
        scaler_parameters=scaler_params, removed_constant_features=removed,
    )
