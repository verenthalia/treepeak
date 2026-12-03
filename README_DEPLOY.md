# Tree Peak — persiapan Streamlit Community Cloud

**Status: paket sumber, belum dideploy.** Tidak berisi dump MySQL penelitian, kredensial, akun lama atau folder virtualenv. Tidak ada data penelitian yang dibuat-buat. Gunakan Python 3.12.

## 1. Database

- Backup database lokal `dw_treepeak_fact_dim_only` lewat phpMyAdmin: pilih database → Export → SQL → Structure and data untuk ketujuh tabel. Simpan backup di luar repo. Jangan mengunggah dump atau `.env` ke GitHub.
- Sediakan MySQL online yang menerima koneksi TLS dari Streamlit Cloud, dan mendukung dua database/schema. Buat warehouse dan database operasional terpisah (`treepeak_auth`, atau nama dari provider). Gunakan akun non-root dengan izin SELECT, INSERT, UPDATE, DELETE pada kedua database, serta izin tambahan yang diperlukan ETL jika provider mengharuskan. Jalankan pembuatan tabel dan restore dengan akun pengelola terpisah. Jangan membuka port XAMPP ke internet.
- Restore dump struktur + data warehouse ke database online. Jangan menjalankan `schema.sql` lama untuk menimpa dump: file lama tidak mencerminkan struktur tabel hasil terkini. `schema_cloud_empty.sql` hanya alternatif untuk database kosong, tanpa data.
- Jalankan `cloud_auth.sql` pada database operasional (bukan warehouse). Dua tabel operasional menyimpan akun dan payload grafik/ETL; warehouse tetap 7 tabel.
- Salin `.env.example` menjadi `.env` **di komputer sendiri**, isi host, port, user, password, nama database asli dari provider. Bila provider menggunakan CA khusus, isi `DB_SSL_CA` dengan path PEM lokal; pada cloud dapat memakai `DB_SSL_CA_PEM` berisi sertifikat CA (bukan private key). TLS memverifikasi sertifikat dan nama host. Provider dapat meminta allowlist IP; lihat https://docs.streamlit.io/deploy/streamlit-community-cloud/status.

## 2. Akun dan grafik

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py db-check
python manage.py create-admin
python import_chart_archives.py '/path/to/source_code_skripsi 4.zip'
```

Jalankan dari folder ini dengan `.env` yang menunjuk ke DB ONLINE. Buat satu Admin baru sebelum membuka Sign Up ke publik. Password diinput langsung di Terminal, bukan di repo. Akun lama dan riwayat ETL lama tidak dimigrasikan otomatis; viewer mendaftar ulang. Import grafik hanya memasukkan arsip yang ID-nya cocok dengan run hasil warehouse online dan belum ada pada penyimpanan cloud. Jika arsip tidak tersedia, viewer mendapat visualisasi fallback seperti kode asal. Data Warehouse dan akun baru disimpan persisten di MySQL online. File sumber yang diunggah dan pratinjau ETL masih sementara di sesi Streamlit. Hindari mengelola satu akun Admin dari beberapa sesi bersamaan.

## 3. GitHub dan Streamlit

- Buat repo GitHub (disarankan private karena manual berisi identitas mahasiswa). Upload isi folder ini, termasuk `.streamlit/config.toml` dan `.gitignore`, **bukan** `.env`, backup SQL, `.private` atau ZIP lama. `secrets.example.toml` hanya placeholder.
- Buka https://share.streamlit.io/ dan masuk dengan GitHub, otorisasi akses repo. Create app → Yup, I have an app → repo, branch `main`, main file `app.py`. Pilih subdomain yang tersedia, misalnya `treepeak-asia`.
- Advanced settings → Python 3.12 → Secrets. Salin format `secrets.example.toml`, ganti semua placeholder dengan konfigurasi provider. Jika perlu sertifikat CA khusus: `DB_SSL_CA_PEM = """-----BEGIN CERTIFICATE----- ... -----END CERTIFICATE-----"""` dengan isi CA yang tepat. Klik Save → Deploy.
- Setelah berhasil, App settings → Sharing → public (jika ingin bisa diakses siapa saja). Login aplikasi Tree Peak tetap berlaku. Pastikan kamu menyetujui identitas di halaman Tentang dan PDF dapat dilihat pengguna.
- Uji dari browser incognito: signup viewer, login, Dashboard, hasil cluster, Tentang, unduh PDF; login Admin, periksa Kelola Data. Jangan menjalankan Load ETL pada data produksi hanya untuk tes. Bandingkan jumlah baris 7 tabel dan run terakhir dengan backup lokal. Uji reboot dan login kembali.

Dokumentasi: https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy

## Batasan

Pengujian offline: kompilasi dan 7 unit test bawaan (fixture tabel hasil lama diperbarui). Tidak ada koneksi MySQL online, Streamlit runtime, maupun akun GitHub/Cloud yang dapat diuji di lingkungan persiapan. Belum ada URL aktif. Pembatasan percobaan login asli masih per sesi, bukan proteksi abuse global; untuk publik berskala besar tambahkan rate limiting terpusat, verifikasi email, backup, kebijakan privasi, dan pemantauan. Jangan membagikan password ke chat atau GitHub.
