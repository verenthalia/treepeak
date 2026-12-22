"""
halaman aplikasi, login, hak aksesn, menu, tombol proses dan simpan k-means
"""
from __future__ import annotations
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
import streamlit as st
from config import (DRIVER_MAP,DRIVER_NAMES,WIDE_NAMES,YEARS,
                    ASIA_STUDY_COUNTRIES, COUNTRY_ALIAS,ALLOW_SIGNUP)
from ui import info_note, install_css,DARK
from journal_charts import COLORS as CLUSTER_COLORS, display_rows, display_result
from auth import login, register_web, admin_signup_enabled
st.set_page_config(page_title='Clustering Gabungan',page_icon=None,layout='wide')

def money(v):
    if v is None or pd.isna(v):return '—'
    v=float(v)
    if abs(v)>=1e9:return f'{v/1e9:,.2f} B'
    if abs(v)>=1e6:return f'{v/1e6:,.2f} M'
    if abs(v)>=1e3:return f'{v/1e3:,.1f} K'
    return f'{v:,.2f}'

def title(h, sub='', kicker=''):
    """Uniform page hero; one markup block avoids extra Streamlit vertical gaps."""
    from html import escape
    eyebrow = (f'<div class="tp-page-kicker">{escape(kicker)}</div>' if kicker else '')
    subtitle = (f'<div class="page-subtitle">{escape(sub)}</div>' if sub else '')
    st.markdown(eyebrow + f'<div class="page-heading">{escape(h)}</div>' + subtitle,
                unsafe_allow_html=True)

def user():return st.session_state.get('user')
def is_admin():return bool(user() and user().get('role')=='admin')

def allowed_pages():
    if not user():
        return []
    return ['Dashboard', 'Hasil Cluster', 'Kelola Data', 'Tentang'] if is_admin() else ['Dashboard', 'Hasil Cluster', 'Tentang']

def auth_page():
    install_css(is_login=True)
    intro, form_column = st.columns([1.12, 1], gap="large", vertical_alignment="top")
    with intro:
        st.markdown(
            '<div class="auth-intro"><h1>Tree Peak</h1>'
            '<p>Jelajahi tree cover, carbon emissions, dan export industrial roundwood '
            'melalui peta, tren tahunan, dan hasil pengelompokan negara.</p></div>',
            unsafe_allow_html=True,
        )
    with form_column, st.container(key="auth_card"):
        mode = "Login"
        if ALLOW_SIGNUP:
            mode = st.radio("Akses akun", ["Login", "Sign Up"], horizontal=True,
                            label_visibility="collapsed", key="auth_mode")
        if mode == "Sign Up":
            st.markdown('<h2 style="text-align:center">Daftar Akun</h2>', unsafe_allow_html=True)
            role = st.selectbox('Daftar sebagai', ('viewer', 'admin'),
                                format_func=lambda r: 'Admin' if r == 'admin' else 'User',
                                key='signup_role')
            if role == 'admin' and not admin_signup_enabled():
                st.caption('Pendaftaran Admin belum diaktifkan. Hubungi pengelola aplikasi.')
            with st.form('signup', clear_on_submit=True):
                un=st.text_input('Username');em=st.text_input('Email')
                pw=st.text_input('Password minimal 10 karakter',type='password')
                pw2=st.text_input('Ulangi password',type='password')
                code = ''
                if role == 'admin':
                    code = st.text_input('Kode pendaftaran Admin', type='password',
                                         help='Kode undangan rahasia dari pengelola aplikasi.')
                if st.form_submit_button('Sign Up', type='primary', use_container_width=True,
                                         disabled=role == 'admin' and not admin_signup_enabled()):
                    if pw!=pw2:st.error('Password tidak cocok.')
                    else:
                        try:
                            register_web(un, em, pw, role=role, invitation_code=code)
                            label = 'Admin' if role == 'admin' else 'User'
                            st.success(f'Akun {label} berhasil dibuat. Pilih Login untuk masuk.')
                        except ValueError as exc:
                            st.error(str(exc))
                        except Exception:
                            st.error('Pendaftaran gagal. Hubungi pengelola aplikasi.')
            return
        with st.form('login'):
            st.header('Selamat Datang!')
            un=st.text_input('Username',placeholder='Masukkan username Anda')
            pw=st.text_input('Password',type='password',placeholder='Masukkan password Anda')
            if st.form_submit_button('Sign In',type='primary',use_container_width=True):
                import time
                if time.monotonic()<st.session_state.get('locked_until',0):st.error('Terlalu banyak percobaan login.')
                else:
                    signed=login(un,pw)
                    if signed:st.session_state.user=signed;st.session_state.fail=0;st.rerun()
                    else:
                        count=st.session_state.get('fail',0)+1
                        if count>=5:st.session_state.locked_until=time.monotonic()+60;count=0
                        st.session_state.fail=count;st.error('Username atau password salah.')

def sidebar():
    '''Compact sidebar; never changes role-based access or page routing.'''
    from html import escape
    with st.sidebar:
        st.markdown('''<div class="tp-side-brand">
          Business Intelligence</div>''',
          unsafe_allow_html=True)
        st.markdown('<div class="tp-side-label">Navigasi</div>', unsafe_allow_html=True)
        opts = allowed_pages()
        selected=st.radio(' ', opts, index=0,
                          label_visibility='collapsed')
        st.divider()
        account=user()
        username=escape(str(account.get('username','Pengguna')))
        role='Admin' if is_admin() else 'User'
        st.markdown(f'<div class="tp-side-account">{username} · {role}</div>',
                    unsafe_allow_html=True)
        if st.button('Keluar / Log Out',use_container_width=True):
            st.session_state.pop('user',None);st.session_state.pop('candidate',None);st.rerun()
    return selected


def about_page():
    st.markdown("""<style>
        .st-key-tentang [data-testid="stMarkdownContainer"] p {
            text-align: justify;
        }
        .st-key-tentang [data-testid="stColumn"] p {
            text-align: left;
        }
    </style>""", unsafe_allow_html=True)
    with st.container(key='tentang'):
        title('Tentang Tree Peak')
        st.write(
            'Tree Peak adalah aplikasi Business Intelligence untuk membandingkan pola '
            'kehilangan tutupan pohon, emisi karbon bruto, dan nilai ekspor kayu bulat '
            'industri antarnegara di Asia. Peta menunjukkan persebaran negara, sedangkan '
            'grafik tren memperlihatkan bagaimana indikator tersebut berubah dari tahun ke tahun.'
        )
        st.divider()
        st.subheader('User Manual Book')
        st.write('Panduan penggunaan Tree Peak untuk Admin dan User, mencakup '
                 'Dashboard, Hasil Cluster, serta Kelola Data & ETL.')
        manual_path = Path(__file__).resolve().parent / 'Tree_Peak_User_Manual.pdf'
        try:
            manual_pdf = manual_path.read_bytes()
        except OSError:
            st.caption('File panduan belum tersedia. Hubungi admin aplikasi.')
        else:
            st.download_button(
                'Unduh User Manual Book (PDF)',
                data=manual_pdf,
                file_name='Tree_Peak_User_Manual.pdf',
                mime='application/pdf',
                key='download_treepeak_manual',
                type='primary',
            )
        results_panel = st.container()
        identity, sources = st.columns([3, 2], gap='medium')
        with identity:
            st.subheader('Identitas skripsi')
            st.markdown('**Perancangan Dashboard untuk Segmentasi Wilayah Berdasarkan Penyebab '
                        'Kehilangan Tutupan Pohon dan Emisi Karbon Menggunakan K-Means Clustering**')
            st.write('Veren Thalia Agustin · NIM 825230092')
            st.write('Program Studi Sistem Informasi, Fakultas Teknologi Informasi, '
                     'Universitas Tarumanagara · 2026')
            st.write('Skripsi ini disusun di bawah bimbingan Wasino, Dr. S.Kom., M.Kom. '
                     'sebagai Pembimbing I dan Teny Handhayani, S.Kom., M.Kom., Ph.D. '
                     'sebagai Pembimbing Pendamping.')
        with sources:
            st.subheader('Sumber data')
            st.markdown('Data kehilangan tutupan pohon menurut tujuh kategori penyebab (hektar) '
                        'dan emisi karbon bruto (Mg CO₂e) berasal dari '
                        '[Global Forest Watch](https://www.globalforestwatch.org/). '
                        'Data nilai ekspor kayu bulat industri (*industrial roundwood*) dalam '
                        'ribuan dolar AS berasal dari [FAOSTAT](https://www.fao.org/faostat/en/#data/FO).')
        st.subheader('Capaian skripsi')
        st.write('Penelitian ini menghasilkan dashboard yang menyatukan ketiga sumber data '
                 'pada tingkat negara dan tahun. Sembilan indikator tahunan selama 2001–2024 '
                 'membentuk 216 fitur awal untuk pengelompokan. Melalui dashboard, pembaca '
                 'dapat menelusuri negara dengan pola yang serupa dan membandingkan penyebab '
                 'kehilangan tutupan pohon, besaran emisi, serta nilai ekspor tiap kelompok.')
        with results_panel:
            st.subheader('Persebaran cluster di Asia')
            try:
                import db
                runs = db.read_cluster_runs()
                saved = None if runs.empty else display_rows(db.read_cluster_result(runs.iloc[0].model_run_id))
            except Exception:
                st.caption('Ringkasan hasil belum dapat dimuat dari basis data.')
                return
            if saved is None or saved.empty:
                st.caption('Ringkasan akan tampil setelah admin menyimpan hasil pengelompokan.')
                return
            groups = saved.groupby('cluster_label', sort=True)
            st.write(f'Hasil terakhir yang disimpan admin mencakup {len(saved)} negara dalam '
                     f'{groups.ngroups} cluster berdasarkan pola tahunan selama 2001–2024.')
            plot_membership(saved, individual=True)
            st.subheader('Profil tiap cluster')
            st.caption('Emisi dan ekspor menunjukkan rata-rata total 2001–2024 per negara.')
            import pandas as pd
            drivers = {f'{code}_total_ha': name for name, code in DRIVER_MAP.items()}
            units = {'carbon_total_mg_co2e': ('emisi karbon bruto', 'Mg CO₂e'),
                     'export_total_1000_usd': ('nilai ekspor kayu bulat industri', 'ribu USD')}
            from html import escape
            card_markup = []
            for label, group in groups:
                names = sorted(group.country_name.astype(str))
                values = group.reindex(columns=[*drivers, *units]).apply(pd.to_numeric, errors='coerce')
                means = values.mean().where(values.notna().all())
                areas = means[list(drivers)]
                summary = [f'<h4>Cluster {escape(str(label))}</h4>',
                           f'<p class="tp-profile-count">{len(group)} negara</p>']
                if areas.notna().all() and areas.max() > 0:
                    dominant = ' dan '.join(drivers[key] for key in areas.index[areas.eq(areas.max())])
                    share = f'{100 * areas.max() / areas.sum():.1f}'.replace('.', ',')
                    summary.append('<p><strong>Penyebab kehilangan terluas</strong> · '
                                   f'{escape(dominant)} ({share}% per kategori teratas)</p>')
                for key, (metric, unit) in units.items():
                    if pd.notna(means[key]):
                        amount = f'{means[key]:,.1f}'.translate(str.maketrans(',.', '.,'))
                        summary.append(f'<p><strong>{escape(metric.capitalize())}</strong> · '
                                       f'{amount} {escape(unit)}</p>')
                if means.isna().any():
                    summary.append('<p class="tp-profile-count">Sebagian indikator belum memiliki profil lengkap untuk seluruh anggota.</p>')
                card_markup.append(
                    '<article class="tp-profile-card">'
                    '<div class="tp-profile-summary">' + ''.join(summary) + '</div>'
                    '<div class="tp-profile-members"><p><strong>Negara anggota</strong></p>'
                    '<p>' + escape(', '.join(names)) + '</p></div></article>'
                )
            # Subgrid shares the summary and member row heights across each row
            # of cards, even when one metric or country list wraps onto more lines.
            st.html("""
                <style>
                .tp-profile-grid {
                    display: grid;
                    grid-template-columns: repeat(var(--tp-card-cols), minmax(0, 1fr));
                    gap: 1rem;
                    align-items: stretch;
                    width: 100%;
                }
                .tp-profile-card {
                    display: grid;
                    grid-template-rows: subgrid;
                    grid-row: span 2;
                    min-width: 0;
                    gap: 0;
                    padding: 1rem;
                    border: 1px solid rgba(70, 81, 72, .24);
                    border-radius: .6rem;
                    color: inherit;
                    background: transparent;
                }
                .tp-profile-card h4 {margin: 0 0 .45rem; padding: 0; color: #30463a;}
                .tp-profile-card p {margin: 0 0 .65rem; line-height: 1.5; text-align: left; overflow-wrap: anywhere;}
                .tp-profile-card strong {color: #30463a;}
                .tp-profile-card .tp-profile-count {font-size: .85rem; opacity: .75;}
                .tp-profile-summary {padding-bottom: .65rem;}
                .tp-profile-members {border-top: 1px solid rgba(70,81,72,.22); padding-top: .9rem;}
                .tp-profile-members p:last-child {margin-bottom: 0;}
                @media (max-width: 800px) {
                    .tp-profile-grid {grid-template-columns: minmax(0, 1fr);}
                }
                </style>
                """ + f'<div class="tp-profile-grid" style="--tp-card-cols:{min(groups.ngroups, 3)}">'
                + ''.join(card_markup) + '</div>')



def get_data():
    cy,wide,exp=db.data_frames()
    if cy.empty:
        info_note('Belum ada data. Admin perlu mengunggah 3 file mentah melalui Kelola Data dan menjalankan Transform & Load.')
    return cy,wide,exp

def dashboard():
    """Dashboard ringkas satu layar; halaman analisis lain tetap seperti semula."""
    cy, wide, exp = get_data()
    render_dashboard(cy, money)


def cluster_trend_profiles(trends):
    values = trends.pivot(index=['indicator_code', 'year'], columns='cluster_label', values='value')
    common = values.dropna()
    means = common.groupby(level='indicator_code').mean()
    ranks = means.rank(axis=1, ascending=False, method='min')
    names = trends.drop_duplicates('indicator_code').set_index('indicator_code')['indicator']
    driver_codes = names.index.difference(['carbon', 'export'])
    # Compare causes on the same years, since all seven use hectares.
    driver_values = common.loc[common.index.get_level_values('indicator_code').isin(driver_codes)]
    counts = driver_values.groupby(level='year').size()
    driver_values = driver_values.loc[driver_values.index.get_level_values('year').isin(
        counts[counts == len(driver_codes)].index)]
    drivers = driver_values.groupby(level='indicator_code').mean()
    rows = []
    for label, size in trends.groupby('cluster_label')['n_countries'].first().items():
        cause = 'Data belum cukup'
        if not drivers.empty:
            column = drivers[label]
            cause = ', '.join(names[code] for code in column.index[column == column.max()])
        row = {'Klaster': f'Klaster {label}', 'Jumlah negara': int(size),
               'Penyebab dengan kehilangan terluas': cause}
        for code, heading in [('carbon', 'Emisi karbon'), ('export', 'Nilai ekspor kayu bulat')]:
            row[heading] = (f'Peringkat {int(ranks.at[code, label])} dari {len(values.columns)}'
                            if code in ranks.index else 'Data belum cukup')
        rows.append(row)
    return pd.DataFrame(rows)


def show_cluster_trend_section(wide_matrix, assignments, *, section_key: str,
                               source_note: str = ''):
    """Render nine per-cluster annual line plots, paper-style, in the dashboard."""
    st.subheader('Tren tahunan per klaster (2001–2024)')
    st.caption('Setiap titik menunjukkan median nilai indikator antarnegara dalam satu klaster '
               'pada tahun tersebut. Keanggotaan tetap selama periode pengamatan. '
               'Angka n menunjukkan jumlah negara anggota. ' + source_note)
    try:
        trend_data = build_cluster_trends(wide_matrix, assignments, statistic='median')
        if (trend_data.n_valid < trend_data.n_countries).any():
            st.warning('Sebagian titik tren hanya merangkum negara yang memiliki data pada tahun tersebut.')
        size_by_cluster = assignments.groupby('cluster_label').size()
        one_member = size_by_cluster[size_by_cluster.eq(1)].index.tolist()
        if one_member:
            st.warning('Cluster beranggotakan satu negara: ' +
                       ', '.join(f'Cluster {c}' for c in one_member) +
                       '. Kurva tersebut mewakili negara itu sendiri, ' +
                       'bukan rerata beberapa negara.')
        show_journal_image('Tren_Tahunan', trend_data, section_key)
        if st.checkbox('Telusuri nilai median per tahun', key=f'trend_hover_{section_key}'):
            from cluster_trends import interactive_trends
            st.plotly_chart(interactive_trends(trend_data), width='stretch',
                            key=f'cluster_trend_{section_key}')
        st.markdown('**Ringkasan tren tiap klaster**')
        st.caption('Peringkat dihitung dari rata-rata median tahunan pada tahun yang datanya '
                   'tersedia di semua klaster. Peringkat 1 menunjukkan nilai tertinggi.')
        st.dataframe(cluster_trend_profiles(trend_data), use_container_width=True, hide_index=True)
        st.download_button('Unduh median tahunan per klaster (CSV)',
                           trend_data.to_csv(index=False).encode('utf-8-sig'),
                           f'tren_cluster_{section_key}.csv',
                           'text/csv', key=f'download_trend_{section_key}')
    except Exception as exc:
        st.error('Grafik tren cluster tidak dapat ditampilkan: ' + str(exc))


@st.cache_data(show_spinner=False, max_entries=16, ttl=900)
def journal_image(kind, data):
    import journal_charts as charts
    from cluster_trends import plot_cluster_trends
    builders = {'Tren_Tahunan': plot_cluster_trends, 'PCA': charts.scatter, 'Silhouette': charts.silhouette}
    return charts.png(builders[kind], data)


def show_journal_image(kind, data, section_key):
    blob = journal_image(kind, data)
    st.image(blob, width='stretch')
    label = 'tren tahunan' if kind == 'Tren_Tahunan' else kind
    st.download_button(f'Unduh {label} (PNG)', blob, f'TreePeak_{kind}.png',
                       'image/png', key=f'journal_{kind}_{section_key}', on_click='ignore')


@st.cache_data(show_spinner=False, max_entries=8, ttl=600)
def recover_saved_charts(wide, saved):
    from journal_charts import recover_matrix
    return recover_matrix(wide, saved)


def show_saved_diagnostics(run_id, saved):
    """Prefer the archived matrix. If missing, verify the warehouse before reusing it."""
    section = 'viewer_' + run_id
    path = chart_archive(run_id)
    annual = None
    scaled = None
    from_archive = False
    if path and path.is_file():
        try:
            payload = json.loads(path.read_text())
            scaled = pd.DataFrame(**payload['scaled'])
            annual = pd.DataFrame(**payload['annual'])
            if (set(scaled.country_id) != set(saved.country_id)
                    or set(annual.country_id) != set(saved.country_id)
                    or not set(WIDE_NAMES).issubset(annual)
                    or scaled.country_id.duplicated().any()
                    or annual.country_id.duplicated().any()):
                raise ValueError('Arsip tidak cocok dengan anggota model.')
            from_archive = True
        except (OSError, KeyError, ValueError, TypeError, AttributeError):
            scaled = annual = None
    if scaled is None:
        try:
            recovered = recover_saved_charts(db.data_frames()[1], saved)
        except (ValueError, KeyError, TypeError):
            recovered = None
        if recovered is not None:
            scaled, method, annual, filled = recovered
            if filled:
                method += ', Drivers yang tidak tercatat dianggap nol'
            st.caption(f'Rekonstruksi dari data tahunan saat ini ({method}). '
                       'Total indikator dan kelompok negara cocok dengan hasil tersimpan.')
        else:
            st.info('Arsip model tidak tersedia dan matriks asal belum dapat dipastikan. '
                    'Admin dapat menghitung dan menyimpan ulang hasil untuk menampilkan PCA dan silhouette.')
    if scaled is not None:
        show_cluster_diagnostics_section(scaled, saved, section_key=section)
    return annual, ('Sumber: data tahunan saat Admin menyimpan hasil.' if from_archive else 'Sumber: data tahunan hasil rekonstruksi.')


def show_cluster_diagnostics_section(scaled_features, assignments, *, section_key: str,
                                     expected_silhouette: float | None = None):
    """Silhouette knife plot + 2D PCA projection from the SAME model features."""
    st.subheader('Scatter plot PCA dan silhouette')
    try:
        diag = build_cluster_diagnostics(scaled_features, assignments)
        if expected_silhouette is not None and np.isfinite(float(expected_silhouette)):
            if not np.isclose(diag.mean_silhouette, float(expected_silhouette), atol=1e-5, rtol=0):
                raise ValueError('Skor Silhouette hasil rekonstruksi berbeda dari model tersimpan. '
                                 'Grafik dibatalkan untuk menghindari hasil yang tidak konsisten.')
        st.caption(f'{diag.country_count} negara · {diag.cluster_count} cluster · '
                   f'{diag.feature_count} fitur aktif dari 216 · '
                   f'Silhouette rata-rata = {diag.mean_silhouette:.4f}')
        if diag.singleton_clusters:
            st.warning('Cluster dengan satu negara: ' +
                       ', '.join('Cluster ' + str(v) for v in diag.singleton_clusters) +
                       '. Nilai silhouette negara singleton ditetapkan 0 oleh scikit-learn; '
                       'hati-hati menginterpretasikan cluster kecil.')
        if is_admin():
            pca, sil = st.tabs(['Scatter plot PCA', 'Silhouette plot'])
        else:
            # Both graphs are immediately visible to viewers, with no tab selection.
            pca, sil = st.columns([1.1, 1], gap='medium')
        with pca:
            with st.container(width=850):
                show_journal_image('PCA', diag, section_key)
        with sil:
            with st.container(width=740):
                show_journal_image('Silhouette', diag, section_key)
        if st.checkbox('Jelajahi grafik interaktif per negara', key='explore_'+section_key):
            display_names = st.checkbox('Tampilkan nama negara di scatter plot',
                                        value=False, key='names_'+section_key)
            st.plotly_chart(plot_pca_scatter(diag, show_labels=display_names),
                            use_container_width=True, key='pca_'+section_key)
            st.plotly_chart(plot_silhouette_knife(diag), use_container_width=True,
                            key='sil_'+section_key)
        with st.expander('Lihat nilai Silhouette dan koordinat PCA tiap negara'):
            st.dataframe(diag.samples, use_container_width=True, hide_index=True)
            st.download_button('Unduh hasil Silhouette + PCA per negara (CSV)',
                               diag.samples.to_csv(index=False).encode('utf-8-sig'),
                               f'silhouette_pca_{section_key}.csv', 'text/csv',
                               key=f'download_diag_{section_key}')
    except Exception as exc:
        st.error('Silhouette Plot / Scatter PCA tidak dapat ditampilkan: ' + str(exc))

def plot_membership(members, *, individual=False):
    import plotly.express as px
    if individual:
        import plotly.graph_objects as go
        disp = members.sort_values('cluster_label').copy()
        disp['Cluster'] = 'Cluster ' + disp.cluster_label.astype(str)
        labels = disp.cluster_label.dropna().unique().tolist()
        if not labels:
            return
        # Same sorted-label palette as the combined membership map.
        grey = '#E1E3E0'
        width = min(3, len(labels))
        for index, label in enumerate(labels):
            if index % width == 0:
                columns = st.columns(width, gap='small')
            color = CLUSTER_COLORS[index % len(CLUSTER_COLORS)]
            with columns[index % width]:
                active = disp.cluster_label.eq(label)
                st.markdown(f'#### Cluster {label}')
                st.caption(f'{int(active.sum())} negara anggota')
                fig = go.Figure(go.Choropleth(
                    locations=disp.iso3_code,
                    locationmode='ISO-3',
                    z=active.astype(int), zmin=0, zmax=1,
                    colorscale=[[0, grey], [.4999, grey], [.5, color], [1, color]],
                    showscale=False,
                    marker_line_color='#FFFFFF', marker_line_width=.65,
                    customdata=disp[['country_name', 'Cluster']].to_numpy(),
                    hovertemplate='%{customdata[0]}<br>%{customdata[1]}<extra></extra>',
                ))
                fig.update_geos(scope='asia', showcountries=True,
                                countrycolor='#FFFFFF',
                                showland=True, landcolor=grey,
                                showcoastlines=False, bgcolor='rgba(0,0,0,0)',
                                fitbounds=False)
                fig.update_layout(height=275, margin=dict(l=0, r=0, t=0, b=0),
                                  paper_bgcolor='rgba(0,0,0,0)',
                                  showlegend=False)
                st.plotly_chart(fig, use_container_width=True,
                                config={'displayModeBar': False},
                                key=f'about_cluster_map_{index}')
        st.caption('Warna menunjukkan negara anggota cluster pada masing-masing peta; abu-abu menunjukkan wilayah lainnya.')
        return
    a, b = st.columns([1.5, 1])
    with a:
        disp = members.sort_values('cluster_label').copy()
        disp['Cluster'] = 'Cluster ' + disp.cluster_label.astype(str)
        fig = px.choropleth(disp, locations='iso3_code', color='Cluster',
                            hover_name='country_name', scope='asia',
                            color_discrete_sequence=CLUSTER_COLORS)
        fig.update_geos(showcountries=True, countrycolor='#FFFFFF', showland=True,
                        landcolor='#E8E9E2')
        fig.update_layout(height=370, margin=dict(l=0, r=0, t=0, b=0))
        st.plotly_chart(fig, use_container_width=True)
    with b:
        count = members.groupby('cluster_label', as_index=False).size()
        count['Cluster'] = 'Cluster ' + count.cluster_label.astype(str)
        fig = px.pie(count, names='Cluster', values='size', hole=.55,
                     color_discrete_sequence=CLUSTER_COLORS)
        fig.update_layout(height=330)
        st.plotly_chart(fig, use_container_width=True)


def show_candidate_scores(scores, chosen_k):
    figs = st.columns(3)
    for container, col, title_text in zip(figs,
             ('inertia', 'silhouette', 'dbi'),
             ('Elbow: Inertia / WCSS', 'Silhouette (maksimum)', 'Davies–Bouldin Index (minimum)')):
        with container:
            fig = px.line(scores, x='k', y=col, markers=True, color_discrete_sequence=[CLUSTER_COLORS[0]], title=title_text)
            fig.add_vline(x=chosen_k, line_dash='dash', line_color=DARK)
            fig.update_layout(template='plotly_white', font=dict(family='Arial, sans-serif', size=12), height=290,
                              xaxis=dict(dtick=1))
            st.plotly_chart(fig, use_container_width=True)
    st.subheader('Peringkat Borda Count — penentuan K final')
    ranking_columns = ['k', 'inertia', 'elbow_strength', 'silhouette', 'dbi',
                       'rank_elbow', 'rank_silhouette', 'rank_dbi',
                       'points_elbow', 'points_silhouette', 'points_dbi',
                       'borda_points', 'borda_rank', 'singleton_clusters', 'borda_winner']
    ranking_view = scores[ranking_columns].sort_values('borda_rank')
    st.dataframe(ranking_view, use_container_width=True, hide_index=True)
    st.download_button('Unduh tabel peringkat Borda (CSV)',
                       ranking_view.to_csv(index=False).encode('utf-8-sig'),
                       'evaluasi_borda.csv', 'text/csv')
    fig = px.bar(ranking_view.sort_values('k'), x='k', y='borda_points',
                 color_discrete_sequence=[CLUSTER_COLORS[0]], title='Total poin Borda setiap kandidat K', text='borda_points')
    fig.update_layout(template='plotly_white', font=dict(family='Arial, sans-serif', size=12), height=300, xaxis=dict(dtick=1))
    st.plotly_chart(fig, use_container_width=True)


def chart_archive(run_id):
    # Run IDs originate in MySQL. Keep all paths inside the application directory.
    if len(run_id) != 32 or any(c not in '0123456789abcdefABCDEF' for c in run_id):
        return None
    return Path(__file__).resolve().parent / '.private' / 'cluster_charts' / (run_id + '.json')


def save_chart_inputs(run_id, result, wide):
    target = chart_archive(run_id)
    target.parent.mkdir(parents=True, exist_ok=True)
    annual = wide.loc[wide.country_id.isin(result.countries.country_id), ['country_id', *WIDE_NAMES]]
    frames = {'scores': result.scores, 'scaled': result.scaled_features, 'annual': annual}
    payload = {name: json.loads(frame.to_json(orient='split', double_precision=15))
               for name, frame in frames.items()}
    with NamedTemporaryFile(mode='w', dir=target.parent, delete=False) as tmp:
        json.dump(payload, tmp)
    Path(tmp.name).replace(target)


def show_viewer_charts(run_id, saved):
    annual, source = show_saved_diagnostics(run_id, saved)
    st.subheader('Peta dan komposisi cluster')
    plot_membership(saved)
    if annual is not None:
        show_cluster_trend_section(annual, saved, section_key='viewer_' + run_id,
                                   source_note=source)
        return
    wide = db.data_frames()[1]
    if not wide.empty and set(saved.country_id).issubset(wide.country_id):
        show_selected_trend(wide, None, (run_id, saved))
    else:
        st.caption('Data tahunan untuk anggota cluster belum lengkap di warehouse.')


def cluster_page():
    if not user():
        st.warning('Silakan Login terlebih dahulu.')
        return
    title('Hasil Cluster Negara Asia',
          'K-Means Clustering menggunakan data Tree Cover Loss (7 drivers), Gross Carbon Emissions, dan Export Industrial Roundwood.',
          kicker='ANALISIS CLUSTER')
    st.caption('Untuk profil yang cocok dengan Tabel 4 jurnal, nomor klaster di tampilan dan CSV '
               'mengikuti jurnal. Nomor asli di MySQL tetap dipertahankan.')
    if not is_admin():
        show_saved_cluster_results(latest_only=True)
        return
    cy, wide, exp = get_data()
    if wide.empty:
        return
    current_hash = db.wide_fingerprint(wide)
    st.html("""
        <style>
        .st-key-tp_preprocessing [data-baseweb="select"] > div,
        .st-key-tp_limit_k :is([data-testid="stNumberInputContainer"],[data-baseweb="input"]) {
            background-color:#edf3ee!important;color:#30463a;border-color:#a9bcaf;
        }
        .st-key-tp_limit_k :is([data-baseweb="base-input"],input,button) {
            background-color:#edf3ee!important;color:#30463a!important;
        }
        .st-key-tp_limit_k button:hover {background-color:#d8e5da!important;}
        .st-key-tp_preprocessing [data-baseweb="select"] > div:focus-within,
        .st-key-tp_limit_k [data-testid="stNumberInputContainer"]:focus-within {
            outline:2px solid #506e5d;outline-offset:1px;
        }
        </style>
        <div role="note" class="tp-feature-note"><strong>216 fitur tahunan</strong>
        = (7 Drivers + 1 Carbon + 1 Export) × 24 tahun.</div>
    """)
    st.metric('Negara dengan 216 fitur lengkap (mode Strict)', int(wide.complete_for_clustering.sum()))
    mode = st.radio('Perlakuan Drivers tanpa record', ('strict', 'assume_zero'), horizontal=True,
                    format_func=lambda v: 'Strict' if v == 'strict'
                    else 'Drivers yang tidak tercatat dianggap nol')
    x = wide.copy()
    assumptions = 0
    if mode == 'assume_zero':
        observed = db.read('''SELECT DISTINCT c.country_name FROM fact_treecover f
                    JOIN dim_country c ON f.country_id=c.country_id''')
        allowed = set(observed.country_name)
        for driver in DRIVER_NAMES:
            cols = [f'{driver}_{year}' for year in YEARS]
            mask = x.country_name.isin(allowed)
            assumptions += int(x.loc[mask, cols].isna().sum().sum())
            x.loc[mask, cols] = x.loc[mask, cols].fillna(0)
    fmode = YEARLY_MODE
    scale = st.selectbox('Preprocessing', ('Z-score', 'log1p + Z-score'), index=1, key='tp_preprocessing')
    eligible_n = int(x[WIDE_NAMES].notna().all(axis=1).sum())
    largest_k = max(4, min(9, eligible_n - 1))
    limit_k = st.number_input(
        'Batas atas kandidat K',
        min_value=4, max_value=largest_k, value=min(7, largest_k), step=1, key='tp_limit_k')
    if st.button('Evaluasi Elbow, Silhouette, DBI + Borda Count dan jalankan K-Means', type='primary'):
        try:
            result = analyze(x, feature_mode=fmode, scaling_method=scale, max_k=int(limit_k))
            st.session_state.candidate = {
                'result': result, 'wide': x, 'mode': mode, 'fmode': fmode,
                'scale': scale, 'max_k': int(limit_k), 'assumed': assumptions, 'source_hash': current_hash}
        except Exception as exc:
            st.error(str(exc))
    candidate = st.session_state.get('candidate')
    has_current = (candidate and candidate['mode'] == mode and candidate['fmode'] == fmode
            and candidate['scale'] == scale and candidate['max_k'] == int(limit_k)
            and candidate['source_hash'] == current_hash)
    if has_current:
        result = display_result(candidate['result'])
        st.success(f'Negara eligible: {len(result.countries)} dari {len(wide)} · '
                   f'**K final Borda: {result.borda_k}** · Fitur aktif: {result.number_features}')
        if result.excluded:
            with st.expander(f'{len(result.excluded)} negara dikeluarkan karena data tidak lengkap'):
                st.write(', '.join(result.excluded))
        if result.removed_constant_features:
            st.caption(f'{len(result.removed_constant_features)} fitur konstan dibuang sebelum K-Means.')
        m1, m2, m3, m4 = st.columns(4)
        m1.metric('K menurut Elbow', result.elbow_k)
        m2.metric('K menurut Silhouette', result.silhouette_k)
        m3.metric('K menurut DBI', result.dbi_k)
        m4.metric('K final Borda', result.borda_k)
        st.caption(f'K final = {result.chosen_k} | Silhouette = {result.silhouette:.4f} (lebih besar lebih baik) '
                   f'| DBI = {result.dbi:.4f} (lebih kecil lebih baik) '
                   f'| Inertia = {result.inertia:.4f}.')
        info_note('<strong>Borda Count (bobot sama):</strong> setiap K diurutkan oleh (1) kekuatan tekukan Elbow pada kurva inertia ternormalisasi, (2) Silhouette menurun, dan (3) DBI menaik. Untuk m kandidat, poin = m − peringkat (rata-rata untuk nilai seri). Total terbesar menang. Jika total seri: Silhouette lebih tinggi → DBI lebih rendah → tekukan lebih kuat → K lebih kecil. <strong>K final ditetapkan otomatis oleh Borda Count.</strong>')
        show_candidate_scores(result.scores, result.chosen_k)
        if float(result.scores.elbow_strength.max()) <= 1e-6:
            st.warning('Kurva inertia tidak menunjukkan elbow positif yang menonjol '
                       'menurut metode chord; semua kandidat seri pada kriteria Elbow. '
                       'Penentuan Borda masih berjalan melalui Silhouette dan DBI.')
        singletons = int(result.scores.loc[result.scores.k.eq(result.chosen_k),
                                           'singleton_clusters'].iloc[0])

        show_cluster_diagnostics_section(
            result.scaled_features, result.countries,
            section_key='calculated', expected_silhouette=result.silhouette)
        plot_membership(result.countries.merge(wide[['country_id', 'iso3_code']], on='country_id', how='left'))
        trend_container = st.container()
        st.subheader('Keanggotaan negara dan karakteristik setiap negara')
        st.caption('9 total indikator (2001–2024) dalam satuan asli adalah ringkasan interpretasi. '
                   'K-Means tetap memakai 216 fitur tahunan setelah normalisasi.')
        st.dataframe(result.country_metrics, use_container_width=True, hide_index=True)
        st.download_button('Unduh karakteristik negara dan cluster (CSV)',
                           result.country_metrics.to_csv(index=False).encode('utf-8-sig'),
                           'karakteristik_negara_cluster.csv', 'text/csv')
        with st.expander('Jarak ke setiap centroid'):
            st.dataframe(result.distances, use_container_width=True, hide_index=True)
        st.subheader('Tabel profil klaster dalam satuan asli')
        st.caption('Ini ringkasan nilai dalam satuan asal; K-Means menggunakan nilai yang sudah distandardisasi.')
        st.dataframe(result.profile, use_container_width=True, hide_index=True)

        st.subheader('Matriks input K-Means setelah preprocessing')
        st.caption('Satu baris per negara; seluruh kolom fitur berisi Z-score (atau log1p + Z-score). '
                   'Matriks ini digunakan oleh K-Means di Python, dan dapat diunduh sebagai CSV; tidak disimpan di MySQL.')
        display_scaled = result.countries[['country_id', 'country_name', 'cluster_label']].merge(
            result.scaled_features, on='country_id', validate='one_to_one')
        st.dataframe(display_scaled, use_container_width=True, hide_index=True)
        st.download_button('Unduh matriks scaled + cluster (CSV)',
                           display_scaled.to_csv(index=False).encode('utf-8-sig'),
                           'scaled_cluster.csv', 'text/csv')
        if is_admin():
            if st.button('Simpan Keanggotaan Cluster ke MySQL',
                         type='primary', key='save_kmeans_run'):
                try:
                    saved_id = db.save_cluster_result(candidate['result'], mode, current_hash)
                    try:
                        save_chart_inputs(saved_id, result, candidate['wide'])
                    except (ValueError, OSError, TypeError) as exc:
                        st.warning(f'Keanggotaan tersimpan, tetapi arsip grafik gagal disimpan: {exc}')
                    st.success(f'Tersimpan: {len(result.countries)} negara, model run {saved_id}.')
                except Exception as exc:
                    st.error('Gagal menyimpan hasil clustering: ' + str(exc))
        else:
            info_note('Viewer dapat melihat hasil. Hanya Admin yang boleh menyimpan model ke MySQL.')
    else:
        st.caption('Klik tombol perhitungan untuk memperoleh hasil baru. Hasil tersimpan tersedia di bawah.')

    saved_run = show_saved_cluster_results()
    if has_current:
        with trend_container:
            show_selected_trend(wide, candidate, saved_run)
    else:
        show_selected_trend(wide, None, saved_run)


def show_selected_trend(wide, current_run, saved_run):
    if current_run is None and saved_run is None:
        return
    use_current = current_run is not None
    if use_current and saved_run is not None:
        choice = st.radio('Sumber grafik tren', ['Perhitungan terbaru', 'Run tersimpan'],
                          horizontal=True, key='trend_source')
        use_current = choice == 'Perhitungan terbaru'
    if use_current:
        data, members = current_run['wide'], display_result(current_run['result']).countries
        key, note = 'current', 'Sumber: input tahunan dari perhitungan ini.'
    else:
        run_id, members = saved_run
        data, key = wide, f'saved_{run_id}'
        note = 'Keanggotaan mengikuti hasil tersimpan. Nilai tahunan berasal dari tabel fakta saat ini.'
        path = chart_archive(run_id)
        if path and path.is_file():
            try:
                annual = pd.DataFrame(**json.loads(path.read_text())['annual'])
                if set(annual.country_id) == set(members.country_id) and set(WIDE_NAMES).issubset(annual):
                    data = annual
                    note = 'Sumber: data tahunan saat Admin menyimpan hasil.'
            except (OSError, KeyError, ValueError, TypeError, AttributeError):
                pass
    show_cluster_trend_section(data, members, section_key=key, source_note=note)


def show_saved_cluster_results(*, latest_only=False):
    if not latest_only:
        st.divider()
        st.subheader('Hasil clustering yang sudah tersimpan di MySQL')
    runs = db.read_cluster_runs()
    if runs.empty:
        info_note('Belum ada hasil tersimpan di hasil_cluster_country. Admin perlu menghitung dan menyimpan model.')
        return
    if latest_only:
        selected_run = runs.iloc[0].model_run_id
    else:
        st.dataframe(runs, use_container_width=True, hide_index=True)
        run_ids = runs.model_run_id.tolist()
        selected_run = st.selectbox('Pilih model run tersimpan', run_ids,
                                    format_func=lambda v: f"{v[:10]} · {int(runs.loc[runs.model_run_id.eq(v), 'cluster_count'].iloc[0])} cluster")
    saved = display_rows(db.read_cluster_result(selected_run))
    if saved.empty:
        st.warning('Model run tidak mempunyai baris hasil.')
        return
    if latest_only:
        st.subheader('Hasil terakhir yang disimpan Admin')
        st.caption(f"Disimpan pada {runs.iloc[0].created_at}")
        count_col, k_col = st.columns(2)
        count_col.metric('Negara dalam hasil', saved.country_id.nunique())
        k_col.metric('Jumlah cluster (K)', saved.cluster_label.nunique())
        show_viewer_charts(selected_run, saved)
        groups = saved.groupby('cluster_label', sort=True)
        summary = groups.country_name.agg(['size', ', '.join]).reset_index()
        summary.columns = ['Cluster', 'Jumlah negara', 'Anggota']
        st.dataframe(summary, use_container_width=True, hide_index=True)
        st.subheader('Karakteristik tiap negara')
    else:
        with st.expander('Grafik hasil tersimpan', expanded=not bool(st.session_state.get('candidate'))):
            show_saved_diagnostics(selected_run, saved)
    from db import PROFILE_ALL_FIELDS
    st.caption('Profil tersimpan per negara: 7 driver dalam ha, carbon dalam Mg CO₂e, '
               'dan nilai export dalam 1000 USD. Run lama mungkin masih kosong pada kolom baru.')
    saved_display_cols = ['country_name', 'cluster_label'] + PROFILE_ALL_FIELDS
    st.dataframe(saved[saved_display_cols], use_container_width=True, hide_index=True)
    st.download_button('Unduh hasil cluster + karakteristik (CSV)',
                       saved[['model_run_id', 'country_id'] + saved_display_cols].to_csv(index=False).encode('utf-8-sig'),
                       f'hasil_cluster_{selected_run[:10]}.csv', 'text/csv')
    return selected_run, saved

def manage_data():
    """Warehouse-aligned Extract/Transform/Load and fact maintenance interface."""
    if not is_admin():
        st.warning("Kelola Data hanya tersedia untuk Admin.")
        return
    from warehouse_page import render_warehouse_page
    render_warehouse_page(title, is_admin)


def guide():
    title('DATA WAREHOUSE — FACT CONSTELLATION',
          'Tujuh tabel: tiga dimensi, tiga fakta sumber, dan satu tabel hasil clustering per negara.')
    st.markdown('**Relasi foreign key:** dim_country dan dim_year dipakai bersama oleh '
                'ketiga tabel fakta. dim_driver HANYA berhubungan dengan fact_treecover. '
                'hasil_cluster_country HANYA berelasi ke dim_country.')
    st.graphviz_chart('''digraph ERD {
        graph [rankdir=TB, bgcolor="transparent", nodesep="0.4", ranksep="0.7"];
        node [shape=box, style="rounded,filled", color="#527A60", fillcolor="#EAF3ED", fontname="Arial"];
        dim_country; dim_year; dim_driver;
        fact_treecover [fillcolor="#F4F5F4"];
        fact_carbon [fillcolor="#F4F5F4"];
        fact_export [fillcolor="#F4F5F4"];
        hasil_cluster_country [fillcolor="#D1E5D6"];
        dim_country -> fact_treecover [label="1:N"];
        dim_country -> fact_carbon [label="1:N"];
        dim_country -> fact_export [label="1:N"];
        dim_country -> hasil_cluster_country [label="1:N"];
        dim_year -> fact_treecover [label="1:N"];
        dim_year -> fact_carbon [label="1:N"];
        dim_year -> fact_export [label="1:N"];
        dim_driver -> fact_treecover [label="1:N"];
    }''', use_container_width=True)
    st.markdown('**Alur analisis (bukan hubungan foreign key):**')
    st.graphviz_chart('''digraph FLOW {
        graph [rankdir=LR, bgcolor="transparent"];
        node [shape=box, style="rounded,filled", color="#527A60", fillcolor="#EAF3ED", fontname="Arial"];
        raw [label="3 sumber Excel/CSV"];
        etl [label="ETL Python: Asia, threshold 30%"];
        facts [label="3 Fact MySQL"];
        matrix [label="Matriks gabungan: 216 fitur tahunan"];
        scale [label="Complete cases + Z-score"];
        model [label="K-Means + Elbow + Silhouette + DBI + Borda"];
        output [label="hasil_cluster_country: label + profil 9 indikator"];
        raw -> etl -> facts -> matrix -> scale -> model -> output;
    }''', use_container_width=True)
    st.markdown('''**Grain `hasil_cluster_country`:** satu baris mewakili satu negara di dalam satu *run* K-Means.

    - `country_id` ialah foreign key ke `dim_country`, bukan ke tabel fakta sumber.
    - Matriks preprocessing (216 fitur tahunan, Z-score) digunakan selama perhitungan Python dan dapat diunduh sebagai CSV.
    - `hasil_cluster_country` menyimpan keanggotaan cluster, snapshot **9 indikator total asli** (7 driver, Carbon, Export), driver dominan, dan metadata evaluasi.
    - `model_run_id` memungkinkan beberapa percobaan K dan scaling disimpan secara terpisah.
    - Saat ETL baru atau input manual mengubah fakta, hasil lama dibatalkan/dihapus dalam transaksi.
    - Nilai tahunan asli tetap di tiga tabel fakta. Nilai total pada hasil cluster adalah snapshot untuk memudahkan interpretasi; berkas mentah tidak disimpan di MySQL.

    **Metode:** Export sekarang turut membentuk cluster, sehingga η terhadap Export tidak lagi dipakai sebagai validasi eksternal.''')

if not user():
    auth_page()
    st.stop()

install_css()
selected = sidebar()
if selected not in allowed_pages():
    st.warning('Halaman ini tidak tersedia untuk akun Anda.')
    st.stop()
if selected == 'Tentang':
    about_page()
    st.stop()
with st.spinner('Menghubungkan ke database…'):
    try:
        import db
        db.check_database()
    except Exception as exc:
        title('Hubungkan Database')
        st.error('Periksa status MySQL di XAMPP dan pengaturan koneksi di .env.')
        with st.expander('Detail koneksi', expanded=True):
            st.code(str(exc))
        st.stop()

try:
    import pandas as pd
    if selected == 'Dashboard':
        from dashboard_view import render_dashboard
        dashboard()
    elif selected == 'Hasil Cluster':
        import numpy as np
        import plotly.express as px
        from cluster_diagnostics import build_cluster_diagnostics, plot_silhouette_knife, plot_pca_scatter
        from cluster_trends import build_cluster_trends
        if is_admin():
            from modeling import analyze, YEARLY_MODE
        cluster_page()
    elif selected == 'Kelola Data' and is_admin():
        manage_data()
    else:
        st.warning("Halaman ini tidak tersedia untuk akun Anda.")
except Exception as exc:
    st.error(f'Gagal menampilkan halaman: {exc}')
