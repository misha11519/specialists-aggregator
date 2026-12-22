CREATE TABLE users (
    id COUNTER CONSTRAINT PK_users PRIMARY KEY,
    email TEXT(254) NOT NULL,
    password_hash TEXT(255) NOT NULL,
    full_name TEXT(100) NOT NULL,
    phone TEXT(40),
    city TEXT(100) NOT NULL DEFAULT '',
    role TEXT(20) NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL DEFAULT Now(),
    updated_at DATETIME NOT NULL DEFAULT Now(),
    CONSTRAINT UQ_users_email UNIQUE (email)
);

CREATE TABLE categories (
    id COUNTER CONSTRAINT PK_categories PRIMARY KEY,
    parent_id LONG,
    name TEXT(120) NOT NULL,
    slug TEXT(80) NOT NULL,
    description MEMO DEFAULT '',
    sort_order INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1,
    CONSTRAINT UQ_categories_name UNIQUE (name),
    CONSTRAINT UQ_categories_slug UNIQUE (slug),
    CONSTRAINT FK_categories_parent FOREIGN KEY (parent_id) REFERENCES categories (id) ON DELETE SET NULL
);

CREATE TABLE specialist_profiles (
    user_id LONG CONSTRAINT PK_specialist_profiles PRIMARY KEY,
    headline TEXT(180) NOT NULL DEFAULT '',
    about MEMO DEFAULT '',
    experience_years INTEGER NOT NULL DEFAULT 0,
    response_time TEXT(80) NOT NULL DEFAULT 'В течение дня',
    created_at DATETIME NOT NULL DEFAULT Now(),
    updated_at DATETIME NOT NULL DEFAULT Now(),
    CONSTRAINT FK_specialist_profiles_users FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE services (
    id COUNTER CONSTRAINT PK_services PRIMARY KEY,
    specialist_id LONG NOT NULL,
    category_id LONG NOT NULL,
    title TEXT(140) NOT NULL,
    description MEMO DEFAULT '',
    price_from LONG NOT NULL,
    price_unit TEXT(30) NOT NULL DEFAULT 'за услугу',
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL DEFAULT Now(),
    CONSTRAINT FK_services_specialist FOREIGN KEY (specialist_id) REFERENCES specialist_profiles (user_id) ON DELETE CASCADE,
    CONSTRAINT FK_services_category FOREIGN KEY (category_id) REFERENCES categories (id)
);

CREATE TABLE tasks (
    id COUNTER CONSTRAINT PK_tasks PRIMARY KEY,
    customer_id LONG NOT NULL,
    category_id LONG NOT NULL,
    source_service_id LONG,
    title TEXT(160) NOT NULL,
    description MEMO NOT NULL,
    city TEXT(100) NOT NULL DEFAULT '',
    budget_min LONG,
    budget_max LONG,
    deadline TEXT(10),
    status TEXT(30) NOT NULL DEFAULT 'open',
    created_at DATETIME NOT NULL DEFAULT Now(),
    updated_at DATETIME NOT NULL DEFAULT Now(),
    CONSTRAINT UQ_tasks_id_customer UNIQUE (id, customer_id),
    CONSTRAINT FK_tasks_customer FOREIGN KEY (customer_id) REFERENCES users (id),
    CONSTRAINT FK_tasks_category FOREIGN KEY (category_id) REFERENCES categories (id),
    CONSTRAINT FK_tasks_source_service FOREIGN KEY (source_service_id) REFERENCES services (id) ON DELETE SET NULL
);

CREATE TABLE proposals (
    id COUNTER CONSTRAINT PK_proposals PRIMARY KEY,
    task_id LONG NOT NULL,
    specialist_id LONG NOT NULL,
    cover_letter MEMO NOT NULL,
    price LONG NOT NULL,
    estimated_days INTEGER NOT NULL,
    status TEXT(30) NOT NULL DEFAULT 'pending',
    created_at DATETIME NOT NULL DEFAULT Now(),
    updated_at DATETIME NOT NULL DEFAULT Now(),
    CONSTRAINT UQ_proposals_task_specialist UNIQUE (task_id, specialist_id),
    CONSTRAINT UQ_proposals_composite UNIQUE (id, task_id, specialist_id),
    CONSTRAINT FK_proposals_task FOREIGN KEY (task_id) REFERENCES tasks (id) ON DELETE CASCADE,
    CONSTRAINT FK_proposals_specialist FOREIGN KEY (specialist_id) REFERENCES specialist_profiles (user_id) ON DELETE CASCADE
);

CREATE TABLE orders (
    id COUNTER CONSTRAINT PK_orders PRIMARY KEY,
    task_id LONG NOT NULL,
    proposal_id LONG NOT NULL,
    customer_id LONG NOT NULL,
    specialist_id LONG NOT NULL,
    agreed_price LONG NOT NULL,
    status TEXT(30) NOT NULL DEFAULT 'active',
    started_at DATETIME NOT NULL DEFAULT Now(),
    completed_at DATETIME,
    CONSTRAINT UQ_orders_task UNIQUE (task_id),
    CONSTRAINT UQ_orders_proposal UNIQUE (proposal_id),
    CONSTRAINT FK_orders_task_customer FOREIGN KEY (task_id, customer_id) REFERENCES tasks (id, customer_id),
    CONSTRAINT FK_orders_proposal_assignment FOREIGN KEY (proposal_id, task_id, specialist_id) REFERENCES proposals (id, task_id, specialist_id),
    CONSTRAINT FK_orders_customer FOREIGN KEY (customer_id) REFERENCES users (id),
    CONSTRAINT FK_orders_specialist FOREIGN KEY (specialist_id) REFERENCES specialist_profiles (user_id)
);

CREATE TABLE messages (
    id COUNTER CONSTRAINT PK_messages PRIMARY KEY,
    order_id LONG NOT NULL,
    sender_id LONG NOT NULL,
    body MEMO NOT NULL,
    read_at DATETIME,
    created_at DATETIME NOT NULL DEFAULT Now(),
    CONSTRAINT FK_messages_order FOREIGN KEY (order_id) REFERENCES orders (id) ON DELETE CASCADE,
    CONSTRAINT FK_messages_sender FOREIGN KEY (sender_id) REFERENCES users (id)
);

CREATE TABLE reviews (
    id COUNTER CONSTRAINT PK_reviews PRIMARY KEY,
    order_id LONG NOT NULL,
    reviewer_id LONG NOT NULL,
    reviewee_id LONG NOT NULL,
    rating INTEGER NOT NULL,
    comment MEMO NOT NULL DEFAULT '',
    created_at DATETIME NOT NULL DEFAULT Now(),
    CONSTRAINT UQ_reviews_order_reviewer UNIQUE (order_id, reviewer_id),
    CONSTRAINT FK_reviews_order FOREIGN KEY (order_id) REFERENCES orders (id),
    CONSTRAINT FK_reviews_reviewer FOREIGN KEY (reviewer_id) REFERENCES users (id),
    CONSTRAINT FK_reviews_reviewee FOREIGN KEY (reviewee_id) REFERENCES users (id)
);

CREATE TABLE favorites (
    user_id LONG NOT NULL,
    specialist_id LONG NOT NULL,
    created_at DATETIME NOT NULL DEFAULT Now(),
    CONSTRAINT PK_favorites PRIMARY KEY (user_id, specialist_id),
    CONSTRAINT FK_favorites_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
    CONSTRAINT FK_favorites_specialist FOREIGN KEY (specialist_id) REFERENCES specialist_profiles (user_id) ON DELETE CASCADE
);

CREATE TABLE notifications (
    id COUNTER CONSTRAINT PK_notifications PRIMARY KEY,
    user_id LONG NOT NULL,
    title TEXT(160) NOT NULL,
    body MEMO NOT NULL DEFAULT '',
    url TEXT(255),
    is_read INTEGER NOT NULL DEFAULT 0,
    created_at DATETIME NOT NULL DEFAULT Now(),
    CONSTRAINT FK_notifications_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE reports (
    id COUNTER CONSTRAINT PK_reports PRIMARY KEY,
    reporter_id LONG NOT NULL,
    target_user_id LONG,
    task_id LONG,
    reason MEMO NOT NULL,
    status TEXT(30) NOT NULL DEFAULT 'new',
    admin_comment MEMO NOT NULL DEFAULT '',
    created_at DATETIME NOT NULL DEFAULT Now(),
    updated_at DATETIME NOT NULL DEFAULT Now(),
    CONSTRAINT FK_reports_reporter FOREIGN KEY (reporter_id) REFERENCES users (id),
    CONSTRAINT FK_reports_target FOREIGN KEY (target_user_id) REFERENCES users (id) ON DELETE SET NULL,
    CONSTRAINT FK_reports_task FOREIGN KEY (task_id) REFERENCES tasks (id) ON DELETE SET NULL
);

CREATE TABLE admin_actions (
    id COUNTER CONSTRAINT PK_admin_actions PRIMARY KEY,
    admin_id LONG NOT NULL,
    [action] TEXT(80) NOT NULL,
    target_type TEXT(50) NOT NULL,
    target_id LONG NOT NULL,
    details MEMO NOT NULL DEFAULT '',
    created_at DATETIME NOT NULL DEFAULT Now(),
    CONSTRAINT FK_admin_actions_admin FOREIGN KEY (admin_id) REFERENCES users (id)
);

CREATE INDEX IX_tasks_status_created ON tasks (status, created_at);
CREATE INDEX IX_tasks_category_city ON tasks (category_id, city);
CREATE INDEX IX_tasks_customer ON tasks (customer_id, created_at);
CREATE INDEX IX_tasks_source_service ON tasks (source_service_id);
CREATE INDEX IX_proposals_task_status ON proposals (task_id, status, created_at);
CREATE INDEX IX_proposals_specialist ON proposals (specialist_id, created_at);
CREATE INDEX IX_orders_customer ON orders (customer_id, status);
CREATE INDEX IX_orders_specialist ON orders (specialist_id, status);
CREATE INDEX IX_messages_order_created ON messages (order_id, created_at);
CREATE INDEX IX_reviews_reviewee ON reviews (reviewee_id, created_at);
CREATE INDEX IX_notifications_user_read ON notifications (user_id, is_read, created_at);
CREATE INDEX IX_reports_status ON reports (status, created_at);
