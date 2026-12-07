-- ============================================================================
-- Migration: 002_rls_security.sql
-- Description: Enable Row Level Security (RLS) on Supabase tables so public
--              PostgREST anon keys cannot expose private citizen/OTP data,
--              while the FastAPI backend (connecting as table owner / postgres
--              role via DATABASE_URL) enforces JWT + user_id isolation.
-- ============================================================================

ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE otp_verifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE schemes ENABLE ROW LEVEL SECURITY;
ALTER TABLE scheme_rules ENABLE ROW LEVEL SECURITY;
ALTER TABLE scheme_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE citizen_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE applications ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_documents ENABLE ROW LEVEL SECURITY;

-- Public read access ONLY for non-sensitive scheme catalog tables when
-- Supabase PostgREST roles ('anon', 'authenticated') are present.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
        DROP POLICY IF EXISTS "Public read schemes" ON schemes;
        CREATE POLICY "Public read schemes"
            ON schemes FOR SELECT
            TO anon, authenticated
            USING (status = 'Active');

        DROP POLICY IF EXISTS "Public read scheme_rules" ON scheme_rules;
        CREATE POLICY "Public read scheme_rules"
            ON scheme_rules FOR SELECT
            TO anon, authenticated
            USING (true);

        DROP POLICY IF EXISTS "Public read scheme_documents" ON scheme_documents;
        CREATE POLICY "Public read scheme_documents"
            ON scheme_documents FOR SELECT
            TO anon, authenticated
            USING (true);
    END IF;
END $$;
