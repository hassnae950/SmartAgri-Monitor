"""Tests d'integration bout-en-bout : mesure -> Collection -> Analysis -> Alert.

Hypothese : seuils par defaut (TEMPERATURE 5-40 CRITICAL, AIR_HUMIDITY 30-90 WARNING,
SOIL_MOISTURE 20-80 WARNING, bornes INCLUSES) et capteurs 1-3 = parcelle 1.
"""

import pytest

# capteur, valeur, unite, severite attendue, sens attendu dans le message
ANOMALIES = [
    (1, 77.7, "C", "CRITICAL", "trop haut"),
    (1, -10.0, "C", "CRITICAL", "trop bas"),
    (2, 95.0, "%", "WARNING", "trop haut"),
    (3, 5.0, "%", "WARNING", "trop bas"),
]

# valeurs normales ou exactement sur une borne (bornes incluses : pas d'alerte)
NORMALES = [
    (1, 22.0, "C"),
    (1, 40.0, "C"),
    (2, 30.0, "%"),
    (3, 80.0, "%"),
]


@pytest.mark.parametrize(
    "sensor_id, value, unit, severity, direction",
    ANOMALIES,
    ids=["temperature-77.7", "temperature-moins-10", "humidite-air-95", "humidite-sol-5"],
)
def test_anomaly_produces_exactly_one_alert(
    post_measurement, wait_for_alert, wait_until_analyzed, alerts_for, sensors,
    sensor_id, value, unit, severity, direction,
):
    r = post_measurement(sensor_id, value, unit)
    assert r.status_code == 201
    measurement_id = r.json()["id"]
    plot_id = sensors[sensor_id]["plot_id"]

    found = wait_for_alert(measurement_id, plot_id)[0]
    assert found["severity"] == severity
    assert found["measurement_value"] == value
    assert found["sensor_id"] == sensor_id
    assert found["plot_id"] == plot_id
    assert found["status"] == "OPEN"
    assert direction in found["message"]

    # une seule alerte, meme apres un cycle d'analyse complet (idempotence)
    wait_until_analyzed(measurement_id)
    assert len(alerts_for(measurement_id, plot_id)) == 1


@pytest.mark.parametrize(
    "sensor_id, value, unit",
    NORMALES,
    ids=["normale", "limite-haute-temperature", "limite-basse-humidite-air",
         "limite-haute-humidite-sol"],
)
def test_normal_or_boundary_value_produces_no_alert(
    post_measurement, wait_until_analyzed, alerts_for, sensors, sensor_id, value, unit,
):
    r = post_measurement(sensor_id, value, unit)
    assert r.status_code == 201
    measurement_id = r.json()["id"]

    # preuve que la mesure a ete analysee, PUIS on verifie qu'il n'y a pas d'alerte
    wait_until_analyzed(measurement_id)
    assert alerts_for(measurement_id, sensors[sensor_id]["plot_id"]) == []