-- Run in the separate operational database (AUTH_DB_NAME), not the 7-table DW.
CREATE TABLE IF NOT EXISTS app_users (
    username VARCHAR(64) COLLATE utf8mb4_unicode_ci NOT NULL PRIMARY KEY,
    email VARCHAR(254) COLLATE utf8mb4_unicode_ci NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('admin','viewer') NOT NULL,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    admin_slot TINYINT GENERATED ALWAYS AS (CASE WHEN role='admin' THEN 1 ELSE NULL END) STORED UNIQUE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS app_payload (
    storage_key VARCHAR(100) CHARACTER SET ascii NOT NULL PRIMARY KEY,
    payload LONGTEXT NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
