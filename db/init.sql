CREATE TABLE IF NOT EXISTS users (
    id BIGSERIAL PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS notes (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    text TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_notes_user_id ON notes (user_id);

INSERT INTO users (email, display_name)
VALUES ('demo@example.com', 'Demo User')
ON CONFLICT (email) DO NOTHING;

INSERT INTO notes (user_id, text)
SELECT id, 'Seeded note: this preview environment is alive'
FROM users
WHERE email = 'demo@example.com'
  AND NOT EXISTS (SELECT 1 FROM notes);