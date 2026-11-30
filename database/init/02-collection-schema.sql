\connect collection_db

CREATE TABLE plots (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(100) NOT NULL,
    location    VARCHAR(200),
    crop_type   VARCHAR(100),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE sensors (
    id            SERIAL PRIMARY KEY,
    plot_id       INT NOT NULL REFERENCES plots(id) ON DELETE CASCADE,
    type          VARCHAR(20) NOT NULL
                  CHECK (type IN ('TEMPERATURE', 'AIR_HUMIDITY', 'SOIL_MOISTURE')),
    is_simulated  BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE measurements (
    id         BIGSERIAL PRIMARY KEY,
    sensor_id  INT NOT NULL REFERENCES sensors(id) ON DELETE CASCADE,
    value      DOUBLE PRECISION NOT NULL,
    unit       VARCHAR(10) NOT NULL,
    timestamp  TIMESTAMPTZ NOT NULL
);

CREATE INDEX idx_measurements_sensor_time ON measurements (sensor_id, timestamp DESC);
-- Derniere mesure par capteur (GET /measurements/latest) : lecture par index, sans trier la table
CREATE INDEX idx_measurements_sensor_id_id ON measurements (sensor_id, id DESC);
CREATE INDEX idx_sensors_plot ON sensors (plot_id);

-- Donnees de test (SIMULEES)
INSERT INTO plots (name, location, crop_type) VALUES
    ('Parcelle Tomates', 'Agadir', 'Tomate'),
    ('Parcelle Agrumes', 'Taroudant', 'Agrumes'),
    ('Parcelle Oliviers', 'Chtouka Ait Baha', 'Olivier');

INSERT INTO sensors (plot_id, type, is_simulated)
SELECT p.id, t.type, TRUE
FROM plots p
CROSS JOIN (VALUES ('TEMPERATURE'), ('AIR_HUMIDITY'), ('SOIL_MOISTURE')) AS t(type);