-- Member 2 workflow migration helpers (PostgreSQL)

CREATE TABLE IF NOT EXISTS rooms (
    id SERIAL PRIMARY KEY,
    name VARCHAR(120) NOT NULL UNIQUE,
    location VARCHAR(255),
    capacity INTEGER,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

ALTER TABLE thesis_defenses
    ADD COLUMN IF NOT EXISTS room_id INTEGER REFERENCES rooms(id) ON DELETE SET NULL ON UPDATE CASCADE,
    ADD COLUMN IF NOT EXISTS cancellation_reason TEXT;

CREATE TABLE IF NOT EXISTS professor_availabilities (
    id SERIAL PRIMARY KEY,
    professor_id INTEGER NOT NULL REFERENCES professors(user_id) ON DELETE CASCADE ON UPDATE CASCADE,
    day_of_week VARCHAR(32) NOT NULL,
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    is_available BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS defense_decision_history (
    id SERIAL PRIMARY KEY,
    thesis_defense_id INTEGER NOT NULL REFERENCES thesis_defenses(id) ON DELETE CASCADE ON UPDATE CASCADE,
    actor_id INTEGER REFERENCES users(id) ON DELETE SET NULL ON UPDATE CASCADE,
    previous_status VARCHAR(150),
    new_status VARCHAR(150),
    action VARCHAR(80) NOT NULL,
    notes TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_professor_availabilities_professor_id ON professor_availabilities(professor_id);
CREATE INDEX IF NOT EXISTS idx_decision_history_defense_id ON defense_decision_history(thesis_defense_id);
