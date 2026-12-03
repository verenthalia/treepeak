-- Only for an EMPTY warehouse; prefer restoring the actual 7-table SQL dump.
-- Tree Peak - 3 dimensions, 3 source facts, 1 saved clustering result (7 tables)
-- Gunakan SATU file ini untuk database baru maupun database lama dengan 6 tabel.
-- CREATE TABLE IF NOT EXISTS tidak menghapus data lama dan tidak mengubah skema tabel yang sudah ada.
-- Pastikan nama DB dan nama tabel sesuai dengan kode aplikasi sebelum menjalankan.
-- Transform & extraction happen in Python. Only cleaned, country-level observations are stored.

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

CREATE TABLE IF NOT EXISTS hasil_cluster_country (
    model_run_id CHAR(32) NOT NULL,
    country_id INT UNSIGNED NOT NULL,
    cluster_label SMALLINT UNSIGNED NOT NULL,
    silhouette_k SMALLINT UNSIGNED NULL,
    dbi_k SMALLINT UNSIGNED NULL,
    borda_k SMALLINT UNSIGNED NULL,
    k_max_evaluated SMALLINT UNSIGNED NULL,
    logging_total_ha DOUBLE NOT NULL,
    wildfire_total_ha DOUBLE NOT NULL,
    hard_commodities_total_ha DOUBLE NOT NULL,
    permanent_agriculture_total_ha DOUBLE NOT NULL,
    shifting_cultivation_total_ha DOUBLE NOT NULL,
    settlements_infrastructure_total_ha DOUBLE NOT NULL,
    other_natural_disturbances_total_ha DOUBLE NOT NULL,
    carbon_total_mg_co2e DOUBLE NOT NULL,
    export_total_1000_usd DOUBLE NOT NULL,
    dominant_driver VARCHAR(70) NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (model_run_id, country_id),
    INDEX idx_hcc_country (country_id),
    INDEX idx_hcc_created_at (created_at),
    CONSTRAINT fk_hcc_country FOREIGN KEY (country_id) REFERENCES dim_country(country_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
