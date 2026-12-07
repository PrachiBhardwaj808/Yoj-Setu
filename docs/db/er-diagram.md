# Yoj-Setu — Entity-Relationship (ER) Diagram (Supabase PostgreSQL)

See [`docs/DATABASE_SCHEMA.md`](../DATABASE_SCHEMA.md) for complete column constraints, indexes, triggers, and RLS documentation.

```mermaid
erDiagram
    users ||--o{ otp_verifications : "authenticates / requests OTP"
    users ||--o| citizen_profiles : "has"
    users ||--o{ applications : "tracks"
    users ||--o{ user_documents : "manages"

    schemes ||--o{ scheme_rules : "defines"
    schemes ||--o{ scheme_documents : "requires"
    schemes ||--o{ applications : "referenced by"

    users {
        int id PK "IDENTITY"
        varchar full_name "NOT NULL"
        varchar email "UNIQUE"
        varchar phone "UNIQUE, NOT NULL"
        varchar password_hash "NOT NULL"
        boolean is_phone_verified "DEFAULT TRUE"
        boolean is_email_verified "DEFAULT FALSE"
        varchar role "DEFAULT 'citizen'"
        boolean is_active "DEFAULT TRUE"
        boolean onboarding_complete "DEFAULT FALSE"
        timestamptz created_at "DEFAULT NOW()"
        timestamptz updated_at "TRIGGER"
    }

    otp_verifications {
        int id PK "IDENTITY"
        int user_id FK "REFERENCES users(id) ON DELETE CASCADE"
        varchar phone "NOT NULL"
        varchar otp_hash "NOT NULL"
        varchar purpose "DEFAULT 'REGISTER'"
        timestamptz expires_at "NOT NULL"
        int attempts "DEFAULT 0"
        boolean verified "DEFAULT FALSE"
        timestamptz created_at "DEFAULT NOW()"
    }

    citizen_profiles {
        int id PK "IDENTITY"
        int user_id FK "UNIQUE, REFERENCES users(id) ON DELETE CASCADE"
        varchar full_name
        varchar date_of_birth
        int age
        varchar gender
        varchar state
        varchar district
        varchar rural_urban "DEFAULT 'Rural'"
        numeric annual_income "DEFAULT 0.00"
        varchar occupation
        varchar social_category "DEFAULT 'General'"
        jsonb raw_details
        timestamptz created_at "DEFAULT NOW()"
        timestamptz updated_at "TRIGGER"
    }

    schemes {
        int id PK "IDENTITY"
        varchar external_scheme_id "UNIQUE, NOT NULL"
        varchar name "NOT NULL"
        text description
        text benefits
        varchar category
        varchar government_level "DEFAULT 'Central'"
        varchar state "DEFAULT 'All India'"
        varchar status "DEFAULT 'Active'"
        timestamptz last_updated "DEFAULT NOW()"
        timestamptz created_at "DEFAULT NOW()"
    }

    scheme_rules {
        int id PK "IDENTITY"
        int scheme_id FK "REFERENCES schemes(id) ON DELETE CASCADE"
        varchar field_name "NOT NULL"
        varchar operator "NOT NULL"
        varchar field_value "NOT NULL"
        boolean is_mandatory "DEFAULT TRUE"
        text raw_condition_text
    }

    scheme_documents {
        int id PK "IDENTITY"
        int scheme_id FK "REFERENCES schemes(id) ON DELETE CASCADE"
        varchar document_name "NOT NULL"
        boolean is_mandatory "DEFAULT TRUE"
        text description
    }

    applications {
        int id PK "IDENTITY"
        varchar application_id "UNIQUE, NOT NULL"
        int user_id FK "REFERENCES users(id) ON DELETE CASCADE"
        int scheme_id FK "REFERENCES schemes(id) ON DELETE SET NULL"
        varchar external_scheme_id "NOT NULL"
        varchar status "DEFAULT 'planning'"
        timestamptz applied_date
        jsonb metadata
        timestamptz created_at "DEFAULT NOW()"
        timestamptz updated_at "TRIGGER"
    }

    user_documents {
        int id PK "IDENTITY"
        varchar document_id "UNIQUE, NOT NULL"
        int user_id FK "REFERENCES users(id) ON DELETE CASCADE"
        varchar document_type "NOT NULL"
        varchar document_name "NOT NULL"
        varchar verification_status "DEFAULT 'pending'"
        jsonb metadata
        timestamptz uploaded_at "DEFAULT NOW()"
        timestamptz created_at "DEFAULT NOW()"
        timestamptz updated_at "TRIGGER"
    }
```
