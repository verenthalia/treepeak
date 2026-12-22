"""Grafik Gambar 5, 6, 8 dan 9. Data dihitung dari hasil model, bukan gambar PDF."""
from dataclasses import replace
from io import BytesIO
from threading import RLock

import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
from sklearn.preprocessing import StandardScaler

from config import YEARS, WIDE_NAMES

COLORS = ['#007A74', '#CA6542', '#5552A5', '#AE6A00', '#2379AF',
          '#A43268', '#649236', '#6F5042', '#48505D']
INDICATORS = [
    ('hard_commodities', 'Hard commodities', 'ha'),
    ('logging', 'Logging', 'ha'),
    ('permanent_agriculture', 'Permanent agriculture', 'ha'),
    ('other_natural_disturbances', 'Other natural disturbances', 'ha'),
    ('wildfire', 'Wildfire', 'ha'),
    ('settlements_infrastructure', 'Settlements & Infrastructure', 'ha'),
    ('shifting_cultivation', 'Shifting cultivation', 'ha'),
    ('carbon', 'Emisi bruto', 'Mg CO₂e'),
    ('export', 'Ekspor kayu bulat industri', 'ribu USD'),
]
TOTALS = [('carbon_total_mg_co2e' if code == 'carbon' else
           'export_total_1000_usd' if code == 'export' else code + '_total_ha')
          for code, _, _ in INDICATORS]
_LOCK = RLock()


def journal_mapping(metrics):
    """Match the three groups only when their sizes and Table 4 medians agree."""
    if not set(TOTALS).issubset(metrics.columns):
        return {}
    groups = metrics.groupby('cluster_label')
    if sorted(groups.size().tolist()) != [9, 13, 15]:
        return {}
    medians = metrics[TOTALS].apply(pd.to_numeric, errors='coerce').groupby(
        metrics.cluster_label).median() / len(YEARS)
    # Table 4: ha, Mg CO2e (converted from millions), thousand USD.
    reference = np.array([[4231.5,2090.1,78643.6,1305.4,366.5,1184.1,20376.9,115840000,35105.9],
                          [1.9,20.6,15.4,2.5,16.5,3.3,0,28000,87.3],
                          [70.7,519.1,578,74.7,136.6,204.7,1.8,3507000,654.2]])
    old = [int(groups.size().loc[lambda x:x.eq(n)].index[0]) for n in (9,15,13)]
    if not np.allclose(medians.loc[old].to_numpy(dtype=float), reference, rtol=0,
                       atol=[.051]*7 + [501,.051]):
        return {}
    return dict(zip(old, (1,2,3)))


def display_rows(frame, mapping=None):
    mapping = journal_mapping(frame) if mapping is None else mapping
    if not mapping:
        return frame
    out = frame.copy()
    out['cluster_label'] = out.cluster_label.map(mapping)
    return out.sort_values('cluster_label', kind='stable').reset_index(drop=True)


def display_result(result):
    mapping = journal_mapping(result.country_metrics)
    if not mapping:
        return result
    distances = result.distances.rename(columns={f'Cluster {k}': f'Cluster {v}'
                                                 for k,v in mapping.items()})
    return replace(result, countries=display_rows(result.countries,mapping),
                   country_metrics=display_rows(result.country_metrics,mapping),
                   profile=display_rows(result.profile,mapping),
                   distances=distances[result.distances.columns])


def profile_data(metrics):
    """One annual mean per country per indicator, then log1p + population Z."""
    if metrics.country_id.duplicated().any():
        raise ValueError('Ada negara ganda dalam profil.')
    raw = metrics.set_index('country_id')[TOTALS].apply(pd.to_numeric, errors='coerce') / len(YEARS)
    if not np.isfinite(raw.to_numpy(dtype=float)).all() or (raw < 0).any().any():
        raise ValueError('Profil memerlukan sembilan total lengkap dan nonnegatif per negara.')
    raw.columns = [label for _,label,_ in INDICATORS]
    groups = metrics.set_index('country_id').cluster_label
    z = pd.DataFrame(StandardScaler().fit_transform(np.log1p(raw)),index=raw.index,columns=raw.columns)
    return raw, groups, z.groupby(groups,sort=True).mean()


def recover_matrix(wide, saved):
    """Reconstruct only a unique compatible preprocessing when the local archive is absent."""
    from modeling import prepare_scaled_features
    from sklearn.cluster import KMeans
    from sklearn.metrics import adjusted_rand_score
    if not set(TOTALS).issubset(saved) or not set(WIDE_NAMES).issubset(wide):
        return None
    if not set(saved.country_id).issubset(wide.country_id) or wide.country_id.duplicated().any():
        return None
    frame = wide[wide.country_id.isin(saved.country_id)].copy()
    if frame[WIDE_NAMES].isna().any().any() or len(frame)<5:
        return None
    by_id = saved.set_index('country_id').loc[frame.country_id]
    totals = np.column_stack([frame[[f'{code}_{y}' for y in YEARS]].sum(axis=1)
                              for code,_,_ in INDICATORS])
    if not np.allclose(totals, by_id[TOTALS].to_numpy(dtype=float),rtol=1e-9,atol=1e-5):
        return None
    k = saved.cluster_label.nunique()
    if not 2 <= k < len(frame):
        return None
    matches = []
    for scale in ('log1p + Z-score','Z-score'):
        _,scaled,*_ = prepare_scaled_features(frame,scaling_method=scale)
        predicted = KMeans(n_clusters=k,n_init=30,random_state=42).fit_predict(
            scaled.drop(columns='country_id').to_numpy(dtype=float))
        if adjusted_rand_score(by_id.cluster_label,predicted) == 1:
            matches.append((scaled,scale))
    return matches[0] if len(matches)==1 else None


def scatter(diag):
    fig = Figure(figsize=(7.2,5.4),layout='constrained')
    ax = fig.subplots()
    for i,(cl,part) in enumerate(diag.samples.groupby('cluster_label',sort=True)):
        ax.scatter(part.pc1,part.pc2,s=34,color=COLORS[i%len(COLORS)],
                   edgecolors='white',linewidths=.6,label=f'Klaster {cl}')
    v1,v2=diag.explained_variance
    ax.set(title='Proyeksi PCA dari fitur yang digunakan K-Means',
           xlabel=f'PC1 ({v1:.1%})',ylabel=f'PC2 ({v2:.1%})')
    ax.legend(loc='best' if diag.cluster_count!=3 else 'upper right')
    return fig


def silhouette(diag):
    fig = Figure(figsize=(6.7,6.2),layout='constrained')
    ax = fig.subplots()
    pos=0
    for i,(cl,part) in enumerate(diag.samples.groupby('cluster_label',sort=True)):
        values=np.sort(part.silhouette_value.to_numpy())
        ax.barh(np.arange(len(part))+pos,values,height=1.0,linewidth=0,
                color=COLORS[i%len(COLORS)],label=f'Klaster {cl} (n={len(part)})')
        pos+=len(part)+2
    ax.axvline(diag.mean_silhouette,ls='--',lw=1.5,color='black',
               label=f'Rerata = {diag.mean_silhouette:.3f}')
    xmin = max(-1,min(-.11,diag.samples.silhouette_value.min()-.04))
    ax.set(title='Silhouette plot',xlabel='Koefisien silhouette per negara',
           ylabel='Negara diurutkan dalam klaster',xlim=(xmin,1),yticks=[])
    handles, labels = ax.get_legend_handles_labels()
    ordered = sorted(zip(handles,labels), key=lambda item:item[1].startswith('Rerata'))
    handles, labels = zip(*ordered)
    if diag.cluster_count>4 or diag.samples.silhouette_value.max()>.64:
        ax.legend(handles,labels,loc='upper center',bbox_to_anchor=(.5,-.12),ncol=2,fontsize=9)
    else:
        ax.legend(handles,labels,loc='upper right')
    return fig


def heatmap(data):
    _,_,z=data
    fig=Figure(figsize=(12.5,4.8+max(0,len(z)-3)*.7),layout='constrained')
    ax=fig.subplots()
    vmax=max(.01,float(np.abs(z.values).max()))
    im=ax.imshow(z.values,cmap='RdBu_r',vmin=-vmax,vmax=vmax,aspect='auto')
    ax.set_xticks(range(len(z.columns)),z.columns,rotation=28,ha='right',rotation_mode='anchor')
    ax.set_yticks(range(len(z)),[f'Klaster {n}' for n in z.index])
    ax.set_title('Profil indikator • rerata skor Z dalam klaster',pad=9)
    for (i,j),value in np.ndenumerate(z.values):
        ax.text(j,i,f'{value:.2f}',ha='center',va='center',fontsize=11,
                color='white' if abs(value)>.55*vmax else '#141414')
    fig.colorbar(im,ax=ax,pad=.025,label='Skor relatif')
    return fig


def boxplot(data):
    raw,groups,z=data
    fig=Figure(figsize=(12,8.6),layout='constrained')
    axs=fig.subplots(3,3)
    fig.suptitle(f'Sebaran rerata tahunan {YEARS[0]}-{YEARS[-1]} • satu observasi per negara',fontsize=14)
    for ax,(_,label,unit) in zip(axs.flat,INDICATORS):
        series=[raw.loc[groups.eq(cl),label].to_numpy() for cl in z.index]
        boxes=ax.boxplot(series,patch_artist=True,widths=.31,
                         medianprops={'color':'#ff7f0e'},flierprops={'markersize':5})
        for i,b in enumerate(boxes['boxes']):
            b.set_facecolor(COLORS[i%len(COLORS)])
        ax.set_xticks(range(1,len(z)+1),[str(cl) for cl in z.index])
        ax.set(title=label,xlabel='Klaster',ylabel=unit)
        ax.ticklabel_format(axis='y',style='sci',scilimits=(0,0))
    return fig


def png(builder,data):
    # No pyplot state shared between Streamlit sessions.
    with _LOCK:
        fig=builder(data)
        buf=BytesIO()
        FigureCanvasAgg(fig).print_figure(buf,format='png',dpi=220,facecolor='white')
        return buf.getvalue()
