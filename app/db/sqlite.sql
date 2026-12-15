PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    email           TEXT NOT NULL COLLATE NOCASE UNIQUE,
    password_hash   TEXT NOT NULL,
    full_name       TEXT NOT NULL CHECK(length(trim(full_name)) BETWEEN 2 AND 100),
    phone           TEXT,
    city            TEXT NOT NULL DEFAULT '',
    role            TEXT NOT NULL CHECK(role IN ('customer', 'specialist', 'admin')),
    is_active       INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0, 1)),
    created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS categories (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    parent_id       INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    name            TEXT NOT NULL UNIQUE,
    slug            TEXT NOT NULL UNIQUE,
    description     TEXT NOT NULL DEFAULT '',
    sort_order      INTEGER NOT NULL DEFAULT 0,
    is_active       INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0, 1))
);

CREATE TABLE IF NOT EXISTS specialist_profiles (
    user_id             INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    headline            TEXT NOT NULL DEFAULT '',
    about               TEXT NOT NULL DEFAULT '',
    experience_years    INTEGER NOT NULL DEFAULT 0 CHECK(experience_years BETWEEN 0 AND 60),
    response_time       TEXT NOT NULL DEFAULT 'В течение дня',
    created_at          TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at          TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS services (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    specialist_id   INTEGER NOT NULL REFERENCES specialist_profiles(user_id) ON DELETE CASCADE,
    category_id     INTEGER NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
    title           TEXT NOT NULL CHECK(length(trim(title)) BETWEEN 3 AND 140),
    description     TEXT NOT NULL DEFAULT '',
    price_from      INTEGER NOT NULL CHECK(price_from >= 0),
    price_unit      TEXT NOT NULL DEFAULT 'за услугу' CHECK(price_unit IN ('за услугу', 'в час', 'в день')),
    is_active       INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0, 1)),
    created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS tasks (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    category_id     INTEGER NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
    title           TEXT NOT NULL CHECK(length(trim(title)) BETWEEN 5 AND 160),
    description     TEXT NOT NULL CHECK(length(trim(description)) BETWEEN 20 AND 5000),
    city            TEXT NOT NULL,
    budget_min      INTEGER CHECK(budget_min IS NULL OR budget_min >= 0),
    budget_max      INTEGER CHECK(budget_max IS NULL OR budget_max >= 0),
    deadline        TEXT,
    status          TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open', 'in_progress', 'completed', 'cancelled')),
    created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK(budget_min IS NULL OR budget_max IS NULL OR budget_min <= budget_max),
    UNIQUE(id, customer_id)
);

CREATE TABLE IF NOT EXISTS proposals (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id         INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    specialist_id   INTEGER NOT NULL REFERENCES specialist_profiles(user_id) ON DELETE CASCADE,
    cover_letter    TEXT NOT NULL CHECK(length(trim(cover_letter)) BETWEEN 10 AND 2000),
    price           INTEGER NOT NULL CHECK(price >= 0),
    estimated_days  INTEGER NOT NULL CHECK(estimated_days BETWEEN 1 AND 365),
    status          TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'accepted', 'rejected', 'withdrawn')),
    created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(task_id, specialist_id),
    UNIQUE(id, task_id, specialist_id)
);

CREATE TABLE IF NOT EXISTS orders (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id         INTEGER NOT NULL UNIQUE,
    proposal_id     INTEGER NOT NULL UNIQUE,
    customer_id     INTEGER NOT NULL,
    specialist_id   INTEGER NOT NULL REFERENCES specialist_profiles(user_id) ON DELETE RESTRICT,
    agreed_price    INTEGER NOT NULL CHECK(agreed_price >= 0),
    status          TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active', 'completion_requested', 'completed', 'cancelled')),
    started_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at    TEXT,
    FOREIGN KEY(task_id, customer_id) REFERENCES tasks(id, customer_id) ON DELETE RESTRICT,
    FOREIGN KEY(proposal_id, task_id, specialist_id) REFERENCES proposals(id, task_id, specialist_id) ON DELETE RESTRICT,
    FOREIGN KEY(customer_id) REFERENCES users(id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS messages (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id        INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    sender_id       INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    body            TEXT NOT NULL CHECK(length(trim(body)) BETWEEN 1 AND 4000),
    read_at         TEXT,
    created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS reviews (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id        INTEGER NOT NULL REFERENCES orders(id) ON DELETE RESTRICT,
    reviewer_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    reviewee_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    rating          INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
    comment         TEXT NOT NULL DEFAULT '' CHECK(length(comment) <= 1500),
    created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK(reviewer_id <> reviewee_id),
    UNIQUE(order_id, reviewer_id)
);

CREATE TABLE IF NOT EXISTS favorites (
    user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    specialist_id   INTEGER NOT NULL REFERENCES specialist_profiles(user_id) ON DELETE CASCADE,
    created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(user_id, specialist_id),
    CHECK(user_id <> specialist_id)
);

CREATE TABLE IF NOT EXISTS notifications (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title           TEXT NOT NULL,
    body            TEXT NOT NULL DEFAULT '',
    url             TEXT,
    is_read         INTEGER NOT NULL DEFAULT 0 CHECK(is_read IN (0, 1)),
    created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS reports (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    reporter_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    target_user_id  INTEGER REFERENCES users(id) ON DELETE SET NULL,
    task_id         INTEGER REFERENCES tasks(id) ON DELETE SET NULL,
    reason          TEXT NOT NULL CHECK(length(trim(reason)) BETWEEN 10 AND 1500),
    status          TEXT NOT NULL DEFAULT 'new' CHECK(status IN ('new', 'reviewing', 'resolved', 'rejected')),
    admin_comment   TEXT NOT NULL DEFAULT '',
    created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK(target_user_id IS NOT NULL OR task_id IS NOT NULL)
);

CREATE TABLE IF NOT EXISTS admin_actions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    admin_id        INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    action          TEXT NOT NULL,
    target_type     TEXT NOT NULL,
    target_id       INTEGER NOT NULL,
    details         TEXT NOT NULL DEFAULT '',
    created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_tasks_status_created ON tasks(status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_tasks_category_city ON tasks(category_id, city);
CREATE INDEX IF NOT EXISTS idx_tasks_customer ON tasks(customer_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_proposals_task_status ON proposals(task_id, status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_proposals_specialist ON proposals(specialist_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_orders_customer ON orders(customer_id, status);
CREATE INDEX IF NOT EXISTS idx_orders_specialist ON orders(specialist_id, status);
CREATE INDEX IF NOT EXISTS idx_messages_order_created ON messages(order_id, created_at);
CREATE INDEX IF NOT EXISTS idx_reviews_reviewee ON reviews(reviewee_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_notifications_user_read ON notifications(user_id, is_read, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_reports_status ON reports(status, created_at DESC);
