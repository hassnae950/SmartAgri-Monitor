\connect analysis_db

CREATE TABLE thresholds (
    id          SERIAL PRIMARY KEY,
    sensor_type VARCHAR(20) NOT NULL
                CHECK (sensor_type IN ('TEMPERATURE', 'AIR_HUMIDITY', 'SOIL_MOISTURE')),
    min_value   DOUBLE PRECISION NOT NULL,
    max_value   DOUBLE PRECISION NOT NULL,
    severity    VARCHAR(10) NOT NULL CHECK (severity IN ('WARNING', 'CRITICAL')),
    plot_id     INT,
    CHECK (min_value < max_value)
);

-- Un seul enregistrement : jusqu'ou l'analyse est arrivee (rattrapage apres panne)
CREATE TABLE analysis_state (
    id                   INT PRIMARY KEY CHECK (id = 1),
    last_measurement_id  BIGINT NOT NULL DEFAULT 0,
    updated_at           TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Seuils par defaut (exemples, configurables)
INSERT INTO thresholds (sensor_type, min_value, max_value, severity) VALUES
    ('TEMPERATURE', 5, 40, 'CRITICAL'),
    ('AIR_HUMIDITY', 30, 90, 'WARNING'),
    ('SOIL_MOISTURE', 20, 80, 'WARNING');

INSERT INTO analysis_state (id, last_measurement_id) VALUES (1, 0);