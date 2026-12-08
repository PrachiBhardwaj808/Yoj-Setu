-- ============================================================================
-- Migration: 003_tier1_scheme_trust_and_profile_nullability.sql
-- Status: PREPARED FOR APPROVAL (DO NOT EXECUTE WITHOUT EXPLICIT APPROVAL)
-- Description:
--   1. Add scheme data trust and provenance metadata columns to `schemes`.
--   2. Drop fabricated NOT NULL / DEFAULT values on `citizen_profiles` so
--      missing citizen attributes can be stored as NULL (UNKNOWN) natively.
-- Safe, idempotent, and preserves all existing user and scheme records.
-- ============================================================================

-- 1. Scheme Data Trust Metadata
ALTER TABLE schemes
    ADD COLUMN IF NOT EXISTS verification_status VARCHAR(50) NOT NULL DEFAULT 'unverified',
    ADD COLUMN IF NOT EXISTS is_demo_data BOOLEAN NOT NULL DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS last_checked_date TIMESTAMPTZ NULL,
    ADD COLUMN IF NOT EXISTS rule_version VARCHAR(50) NOT NULL DEFAULT '1.0-demo',
    ADD COLUMN IF NOT EXISTS trust_note TEXT NULL;

CREATE INDEX IF NOT EXISTS idx_schemes_verification_status
    ON schemes (verification_status);

-- 2. Remove fabricated defaults on citizen_profiles so missing info stays NULL
ALTER TABLE citizen_profiles
    ALTER COLUMN rural_urban DROP NOT NULL,
    ALTER COLUMN rural_urban DROP DEFAULT,
    ALTER COLUMN annual_income DROP NOT NULL,
    ALTER COLUMN annual_income DROP DEFAULT,
    ALTER COLUMN social_category DROP NOT NULL,
    ALTER COLUMN social_category DROP DEFAULT,
    ALTER COLUMN family_size DROP NOT NULL,
    ALTER COLUMN family_size DROP DEFAULT,
    ALTER COLUMN children_count DROP NOT NULL,
    ALTER COLUMN children_count DROP DEFAULT,
    ALTER COLUMN disability_status DROP NOT NULL,
    ALTER COLUMN disability_status DROP DEFAULT,
    ALTER COLUMN bpl_status DROP NOT NULL,
    ALTER COLUMN bpl_status DROP DEFAULT,
    ALTER COLUMN minority_status DROP NOT NULL,
    ALTER COLUMN minority_status DROP DEFAULT;
