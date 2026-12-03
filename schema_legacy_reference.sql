-- Tree Peak - 3 dimensions, 3 source facts, 1 saved clustering result (7 tables)
-- Gunakan SATU file ini untuk database baru maupun database lama dengan 6 tabel.
-- CREATE TABLE IF NOT EXISTS tidak menghapus data lama dan tidak mengubah skema tabel yang sudah ada.
-- Pastikan nama DB dan nama tabel sesuai dengan kode aplikasi sebelum menjalankan.
-- Transform & extraction happen in Python. Only cleaned, country-level observations are stored.
CREATE DATABASE IF NOT EXISTS dw_treepeak_fact_dim_only CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE dw_treepeak_fact_dim_only;

CREATE TABLE IF NOT EXISTS dim_country (
  country_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  country_name VARCHAR(130) NOT NULL UNIQUE,
  iso3_code CHAR(3) NULL,
  m49_code CHAR(3) NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS dim_year (
  year_id SMALLINT UNSIGNED PRIMARY KEY
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS dim_driver (
  driver_id SMALLINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  driver_code VARCHAR(70) NOT NULL UNIQUE,
  driver_name VARCHAR(130) NOT NULL
) ENGINE=InnoDB;

-- Grain: ONE country + year + driver, threshold fixed 30% at ETL.
CREATE TABLE IF NOT EXISTS fact_treecover (
  country_id INT UNSIGNED NOT NULL,
  year_id SMALLINT UNSIGNED NOT NULL,
  driver_id SMALLINT UNSIGNED NOT NULL,
  loss_ha DOUBLE NOT NULL,
  PRIMARY KEY (country_id,year_id,driver_id),
  CONSTRAINT fk_tc_country FOREIGN KEY (country_id) REFERENCES dim_country(country_id),
  CONSTRAINT fk_tc_year FOREIGN KEY (year_id) REFERENCES dim_year(year_id),
  CONSTRAINT fk_tc_driver FOREIGN KEY (driver_id) REFERENCES dim_driver(driver_id)
) ENGINE=InnoDB;

-- Grain: ONE country + year, annual GFW gross emissions, threshold 30%.
CREATE TABLE IF NOT EXISTS fact_carbon (
  country_id INT UNSIGNED NOT NULL,
  year_id SMALLINT UNSIGNED NOT NULL,
  gross_emissions_mg_co2e DOUBLE NOT NULL,
  PRIMARY KEY (country_id,year_id),
  CONSTRAINT fk_fc_country FOREIGN KEY (country_id) REFERENCES dim_country(country_id),
  CONSTRAINT fk_fc_year FOREIGN KEY (year_id) REFERENCES dim_year(year_id)
) ENGINE=InnoDB;

-- Grain: ONE country + year, FAOSTAT Industrial roundwood Export value in 1000 USD.
-- NULL means missing, NOT zero. Flags stay available for interpretation.
CREATE TABLE IF NOT EXISTS fact_export (
  country_id INT UNSIGNED NOT NULL,
  year_id SMALLINT UNSIGNED NOT NULL,
  export_value_1000_usd DOUBLE NULL,
  source_flag VARCHAR(12) NULL,
  flag_description VARCHAR(220) NULL,
  PRIMARY KEY (country_id,year_id),
  CONSTRAINT fk_fe_country FOREIGN KEY (country_id) REFERENCES dim_country(country_id),
  CONSTRAINT fk_fe_year FOREIGN KEY (year_id) REFERENCES dim_year(year_id)
) ENGINE=InnoDB;

-- Tabel hasil: SATU negara pada SATU proses K-Means.
-- Hanya dim_country yang direferensikan sebagai FK.
-- Matriks preprocessing tetap di Python, bukan disimpan ke MySQL.
-- Ketika fakta sumber berubah lewat aplikasi, hasil cluster lama dibatalkan.

CREATE TABLE IF NOT EXISTS hasil_cluster_country (
    model_run_id CHAR(32) NOT NULL,
    country_id INT UNSIGNED NOT NULL,
    cluster_label SMALLINT UNSIGNED NOT NULL,
    distance_to_centroid DOUBLE NOT NULL,
    k_value SMALLINT UNSIGNED NOT NULL,
    k_max_evaluated SMALLINT UNSIGNED NULL,
    elbow_k SMALLINT UNSIGNED NOT NULL,
    silhouette_k SMALLINT UNSIGNED NULL,
    dbi_k SMALLINT UNSIGNED NULL,
    borda_k SMALLINT UNSIGNED NULL,
    borda_points DOUBLE NULL,
    silhouette_score DOUBLE NOT NULL,
    dbi_score DOUBLE NULL,
    inertia DOUBLE NOT NULL,
    feature_count SMALLINT UNSIGNED NOT NULL,
    feature_mode VARCHAR(60) NOT NULL,
    scaling_method VARCHAR(40) NOT NULL,
    drivers_missing_mode VARCHAR(20) NOT NULL,
    source_fingerprint CHAR(64) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (model_run_id, country_id),
    INDEX idx_hcc_country (country_id),
    INDEX idx_hcc_created_at (created_at),
    CONSTRAINT fk_hcc_country FOREIGN KEY (country_id)
        REFERENCES dim_country (country_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- MIGRASI AMAN DARI VERSI 7 TABEL DENGAN JSON:
-- Hanya membuang 2 kolom yang sekarang tidak lagi diperlukan.
-- Data 6 tabel sumber dan baris keanggotaan cluster lama tetap dipertahankan.
-- Query berikut boleh dijalankan ulang tanpa error jika kolom sudah tidak ada.
SET @drop_scaled = (
    SELECT IF(COUNT(*) > 0,
        'ALTER TABLE hasil_cluster_country DROP COLUMN scaled_features_json',
        'SELECT ''scaled_features_json sudah tidak ada'' AS migration_note')
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'hasil_cluster_country'
      AND COLUMN_NAME = 'scaled_features_json'
);
PREPARE migrate_scaled FROM @drop_scaled;
EXECUTE migrate_scaled;
DEALLOCATE PREPARE migrate_scaled;

SET @drop_preprocessing = (
    SELECT IF(COUNT(*) > 0,
        'ALTER TABLE hasil_cluster_country DROP COLUMN preprocessing_json',
        'SELECT ''preprocessing_json sudah tidak ada'' AS migration_note')
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'hasil_cluster_country'
      AND COLUMN_NAME = 'preprocessing_json'
);
PREPARE migrate_preprocessing FROM @drop_preprocessing;
EXECUTE migrate_preprocessing;
DEALLOCATE PREPARE migrate_preprocessing;

-- MIGRASI KETIGA EVALUASI + BORDA COUNT (idempotent, tidak menghapus data lama).
-- Kolom metadata baru NULLABLE agar hasil run sebelum revisi tetap terbaca.
-- Pada run baru, aplikasi selalu mengisi kelima kolom ini.
-- Cek keberadaan masing-masing kolom lewat information_schema, bukan hanya
-- CREATE TABLE IF NOT EXISTS (yang tidak mengubah struktur tabel lama).
SET @migrate_silhouette_k = (
    SELECT IF(COUNT(*) = 0,
       'ALTER TABLE hasil_cluster_country ADD COLUMN silhouette_k SMALLINT UNSIGNED NULL',
       'SELECT ''kolom silhouette_k sudah ada'' AS migration_note')
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'hasil_cluster_country'
      AND COLUMN_NAME = 'silhouette_k'
);
PREPARE step_silhouette_k FROM @migrate_silhouette_k;
EXECUTE step_silhouette_k;
DEALLOCATE PREPARE step_silhouette_k;

SET @migrate_dbi_k = (
    SELECT IF(COUNT(*) = 0,
       'ALTER TABLE hasil_cluster_country ADD COLUMN dbi_k SMALLINT UNSIGNED NULL',
       'SELECT ''kolom dbi_k sudah ada'' AS migration_note')
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'hasil_cluster_country'
      AND COLUMN_NAME = 'dbi_k'
);
PREPARE step_dbi_k FROM @migrate_dbi_k;
EXECUTE step_dbi_k;
DEALLOCATE PREPARE step_dbi_k;

SET @migrate_borda_k = (
    SELECT IF(COUNT(*) = 0,
       'ALTER TABLE hasil_cluster_country ADD COLUMN borda_k SMALLINT UNSIGNED NULL',
       'SELECT ''kolom borda_k sudah ada'' AS migration_note')
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'hasil_cluster_country'
      AND COLUMN_NAME = 'borda_k'
);
PREPARE step_borda_k FROM @migrate_borda_k;
EXECUTE step_borda_k;
DEALLOCATE PREPARE step_borda_k;

SET @migrate_borda_points = (
    SELECT IF(COUNT(*) = 0,
       'ALTER TABLE hasil_cluster_country ADD COLUMN borda_points DOUBLE NULL',
       'SELECT ''kolom borda_points sudah ada'' AS migration_note')
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'hasil_cluster_country'
      AND COLUMN_NAME = 'borda_points'
);
PREPARE step_borda_points FROM @migrate_borda_points;
EXECUTE step_borda_points;
DEALLOCATE PREPARE step_borda_points;

SET @migrate_dbi_score = (
    SELECT IF(COUNT(*) = 0,
       'ALTER TABLE hasil_cluster_country ADD COLUMN dbi_score DOUBLE NULL',
       'SELECT ''kolom dbi_score sudah ada'' AS migration_note')
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'hasil_cluster_country'
      AND COLUMN_NAME = 'dbi_score'
);
PREPARE step_dbi_score FROM @migrate_dbi_score;
EXECUTE step_dbi_score;
DEALLOCATE PREPARE step_dbi_score;

-- Rentang kandidat K adalah metadata penting bagi reproduksibilitas Borda.
SET @migrate_k_max_evaluated = (
    SELECT IF(COUNT(*) = 0,
       'ALTER TABLE hasil_cluster_country ADD COLUMN k_max_evaluated SMALLINT UNSIGNED NULL',
       'SELECT ''kolom k_max_evaluated sudah ada'' AS migration_note')
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'hasil_cluster_country'
      AND COLUMN_NAME = 'k_max_evaluated'
);
PREPARE step_k_max_evaluated FROM @migrate_k_max_evaluated;
EXECUTE step_k_max_evaluated;
DEALLOCATE PREPARE step_k_max_evaluated;
