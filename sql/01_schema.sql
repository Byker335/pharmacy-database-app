DROP TABLE IF EXISTS pozitsiya_cheka CASCADE;
DROP TABLE IF EXISTS chek CASCADE;
DROP TABLE IF EXISTS retsept CASCADE;
DROP TABLE IF EXISTS peremeshenie CASCADE;
DROP TABLE IF EXISTS ostatok CASCADE;
DROP TABLE IF EXISTS stroka_postavki CASCADE;
DROP TABLE IF EXISTS postavka CASCADE;
DROP TABLE IF EXISTS seriya_preparata CASCADE;
DROP TABLE IF EXISTS preparat CASCADE;
DROP TABLE IF EXISTS lekarstvennaya_forma CASCADE;
DROP TABLE IF EXISTS mnn CASCADE;
DROP TABLE IF EXISTS proizvoditel CASCADE;
DROP TABLE IF EXISTS postavshchik CASCADE;
DROP TABLE IF EXISTS sotrudnik CASCADE;
DROP TABLE IF EXISTS apteka CASCADE;

CREATE TABLE apteka (
    id SERIAL PRIMARY KEY,
    name VARCHAR(150) NOT NULL UNIQUE,
    address VARCHAR(255) NOT NULL,
    phone VARCHAR(30) NOT NULL
);

CREATE TABLE sotrudnik (
    id SERIAL PRIMARY KEY,
    apteka_id INT REFERENCES apteka(id) ON DELETE RESTRICT,
    fio VARCHAR(150) NOT NULL,
    position VARCHAR(100) NOT NULL,
    login VARCHAR(60) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(30) NOT NULL CHECK (role IN ('admin', 'manager', 'pharmacist')),
    is_blocked BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE postavshchik (
    id SERIAL PRIMARY KEY,
    name VARCHAR(150) NOT NULL,
    inn VARCHAR(12) NOT NULL UNIQUE CHECK (char_length(inn) IN (10, 12)),
    phone VARCHAR(30) NOT NULL
);

CREATE TABLE proizvoditel (
    id SERIAL PRIMARY KEY,
    name VARCHAR(150) NOT NULL UNIQUE,
    country VARCHAR(100) NOT NULL
);

CREATE TABLE mnn (
    id SERIAL PRIMARY KEY,
    name VARCHAR(150) NOT NULL UNIQUE
);

CREATE TABLE lekarstvennaya_forma (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE
);

CREATE TABLE preparat (
    id SERIAL PRIMARY KEY,
    mnn_id INT NOT NULL REFERENCES mnn(id) ON DELETE RESTRICT,
    forma_id INT NOT NULL REFERENCES lekarstvennaya_forma(id) ON DELETE RESTRICT,
    proizvoditel_id INT NOT NULL REFERENCES proizvoditel(id) ON DELETE RESTRICT,
    trade_name VARCHAR(200) NOT NULL,
    dosage VARCHAR(50) NOT NULL DEFAULT 'стандарт',
    is_prescription BOOLEAN NOT NULL DEFAULT FALSE,
    search_vector tsvector GENERATED ALWAYS AS (
        to_tsvector('russian', coalesce(trade_name, '') || ' ' || coalesce(dosage, ''))
    ) STORED,
    UNIQUE (trade_name, forma_id, proizvoditel_id, dosage)
);

CREATE TABLE seriya_preparata (
    id SERIAL PRIMARY KEY,
    preparat_id INT NOT NULL REFERENCES preparat(id) ON DELETE RESTRICT,
    series_number VARCHAR(50) NOT NULL,
    expiration_date DATE NOT NULL,
    purchase_price NUMERIC(10, 2) NOT NULL CHECK (purchase_price > 0),
    sale_price NUMERIC(10, 2) NOT NULL CHECK (sale_price >= purchase_price),
    UNIQUE (preparat_id, series_number)
);

CREATE TABLE postavka (
    id SERIAL PRIMARY KEY,
    postavshchik_id INT NOT NULL REFERENCES postavshchik(id) ON DELETE RESTRICT,
    apteka_id INT NOT NULL REFERENCES apteka(id) ON DELETE RESTRICT,
    delivery_date DATE NOT NULL DEFAULT CURRENT_DATE,
    document_number VARCHAR(60) NOT NULL UNIQUE
);

CREATE TABLE stroka_postavki (
    id SERIAL PRIMARY KEY,
    postavka_id INT NOT NULL REFERENCES postavka(id) ON DELETE CASCADE,
    seriya_id INT NOT NULL REFERENCES seriya_preparata(id) ON DELETE RESTRICT,
    quantity INT NOT NULL CHECK (quantity > 0),
    UNIQUE (postavka_id, seriya_id)
);

CREATE TABLE ostatok (
    id SERIAL PRIMARY KEY,
    apteka_id INT NOT NULL REFERENCES apteka(id) ON DELETE CASCADE,
    seriya_id INT NOT NULL REFERENCES seriya_preparata(id) ON DELETE RESTRICT,
    quantity INT NOT NULL DEFAULT 0 CHECK (quantity >= 0),
    UNIQUE (apteka_id, seriya_id)
);

CREATE TABLE retsept (
    id SERIAL PRIMARY KEY,
    recipe_number VARCHAR(50) NOT NULL UNIQUE,
    issue_date DATE NOT NULL CHECK (issue_date <= CURRENT_DATE),
    doctor_name VARCHAR(150) NOT NULL,
    patient_name VARCHAR(150) NOT NULL
);

CREATE TABLE chek (
    id SERIAL PRIMARY KEY,
    apteka_id INT NOT NULL REFERENCES apteka(id) ON DELETE RESTRICT,
    sotrudnik_id INT NOT NULL REFERENCES sotrudnik(id) ON DELETE RESTRICT,
    retsept_id INT UNIQUE REFERENCES retsept(id) ON DELETE RESTRICT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    total_sum NUMERIC(12, 2) NOT NULL DEFAULT 0 CHECK (total_sum >= 0)
);

CREATE TABLE pozitsiya_cheka (
    id SERIAL PRIMARY KEY,
    chek_id INT NOT NULL REFERENCES chek(id) ON DELETE CASCADE,
    seriya_id INT NOT NULL REFERENCES seriya_preparata(id) ON DELETE RESTRICT,
    quantity INT NOT NULL CHECK (quantity > 0),
    item_sum NUMERIC(12, 2) NOT NULL DEFAULT 0 CHECK (item_sum >= 0)
);

CREATE TABLE peremeshenie (
    id SERIAL PRIMARY KEY,
    from_apteka_id INT NOT NULL REFERENCES apteka(id) ON DELETE RESTRICT,
    to_apteka_id INT NOT NULL REFERENCES apteka(id) ON DELETE RESTRICT,
    seriya_id INT NOT NULL REFERENCES seriya_preparata(id) ON DELETE RESTRICT,
    quantity INT NOT NULL CHECK (quantity > 0),
    move_date TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (from_apteka_id <> to_apteka_id)
);

CREATE INDEX idx_sotrudnik_apteka ON sotrudnik(apteka_id);
CREATE INDEX idx_preparat_mnn ON preparat(mnn_id);
CREATE INDEX idx_preparat_forma ON preparat(forma_id);
CREATE INDEX idx_preparat_proizvoditel ON preparat(proizvoditel_id);
CREATE INDEX idx_preparat_search_gin ON preparat USING GIN(search_vector);
CREATE INDEX idx_seriya_preparat ON seriya_preparata(preparat_id);
CREATE INDEX idx_seriya_exp_date ON seriya_preparata(expiration_date);
CREATE INDEX idx_postavka_apteka_date ON postavka(apteka_id, delivery_date);
CREATE INDEX idx_ostatok_apteka_seriya ON ostatok(apteka_id, seriya_id);
CREATE INDEX idx_chek_apteka_created ON chek(apteka_id, created_at);
CREATE INDEX idx_pozitsiya_chek_id ON pozitsiya_cheka(chek_id);
CREATE INDEX idx_peremeshenie_dates ON peremeshenie(move_date);
