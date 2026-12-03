-- Run ONLY if upgrading the old cloud_auth.sql table with admin_slot.
ALTER TABLE app_users DROP COLUMN admin_slot;
