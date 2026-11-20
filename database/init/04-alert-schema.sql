\connect alert_db

CREATE TABLE alerts (
    id                SERIAL PRIMARY KEY,
    plot_id           INT NOT NULL,
    sensor_id         INT NOT NULL,
    threshold_id      INT NOT NULL,
    measurement_id    BIGINT NOT NULL UNIQUE,
    measurement_value DOUBLE PRECISION NOT NULL,
    severity          VARCHAR(10) NOT NULL CHECK (severity IN ('WARNING', 'CRITICAL')),
    message           TEXT NOT NULL,
    status            VARCHAR(10) NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'RESOLVED')),
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at       TIMESTAMPTZ
);

CREATE INDEX idx_alerts_status ON alerts (status);
CREATE INDEX idx_alerts_created ON alerts (created_at DESC);