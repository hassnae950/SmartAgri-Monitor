"""Tests du cycle d'analyse (run_once) et des SCENARIOS DE PANNE.

Ce sont les tests les plus importants du projet : ils prouvent
- aucune perte de donnees (le curseur n'avance qu'apres envoi reussi de l'alerte),
- reprise automatique apres panne (rattrapage),
- idempotence (pas d'alerte en double),
- isolation des pannes (Collection ou Alert arretes : Analysis ne plante pas).
"""

import pytest

from app import analyzer, models

from .conftest import read_cursor


# ------------------------------- detection de base -------------------------------
def test_normal_measurement_creates_no_alert_but_advances_cursor(analyzer_db, fake):
    fake.add(1, "TEMPERATURE", 23.0)
    assert analyzer.run_once(fake) == 1
    assert fake.alerts == {}
    assert read_cursor(analyzer_db) == 1
    assert analyzer.status["measurements_analyzed"] == 1


def test_anomaly_creates_exactly_one_alert_with_threshold_severity(analyzer_db, fake):
    fake.add(1, "TEMPERATURE", 55.0, sensor_id=1, plot_id=1)
    analyzer.run_once(fake)
    assert list(fake.alerts) == [1]
    alert = fake.alerts[1]
    assert alert["severity"] == "CRITICAL"   # seuil TEMPERATURE = CRITICAL
    assert alert["threshold_id"] == 1
    assert alert["measurement_value"] == 55.0
    assert analyzer.status["alerts_sent"] == 1


def test_humidity_anomaly_is_a_warning(analyzer_db, fake):
    fake.add(1, "AIR_HUMIDITY", 8.85)
    analyzer.run_once(fake)
    assert fake.alerts[1]["severity"] == "WARNING"


@pytest.mark.parametrize("value", [5.0, 40.0])
def test_values_exactly_on_the_bounds_are_normal(analyzer_db, fake, value):
    fake.add(1, "TEMPERATURE", value)
    analyzer.run_once(fake)
    assert fake.alerts == {}


@pytest.mark.parametrize("value", [4.99, 40.01])
def test_values_just_outside_the_bounds_are_anomalies(analyzer_db, fake, value):
    fake.add(1, "TEMPERATURE", value)
    analyzer.run_once(fake)
    assert list(fake.alerts) == [1]


def test_no_threshold_means_no_alert(analyzer_db, fake):
    with analyzer_db() as db:
        db.query(models.Threshold).delete()
        db.commit()
    fake.add(1, "TEMPERATURE", 999.0)
    analyzer.run_once(fake)
    assert fake.alerts == {}
    assert read_cursor(analyzer_db) == 1  # mesure quand meme "traitee"


def test_plot_threshold_overrides_global_in_detection(analyzer_db, fake):
    with analyzer_db() as db:
        db.add(models.Threshold(id=10, sensor_type="TEMPERATURE", min_value=10.0,
                                max_value=20.0, severity="WARNING", plot_id=1))
        db.commit()
    fake.add(1, "TEMPERATURE", 25.0, plot_id=1)  # anormal pour la parcelle 1 (10-20)
    fake.add(2, "TEMPERATURE", 25.0, plot_id=2)  # normal : seuil global 5-40
    analyzer.run_once(fake)
    assert list(fake.alerts) == [1]
    assert fake.alerts[1]["threshold_id"] == 10
    assert fake.alerts[1]["severity"] == "WARNING"


def test_empty_collection_returns_zero_and_keeps_cursor(analyzer_db, fake):
    assert analyzer.run_once(fake) == 0
    assert read_cursor(analyzer_db) == 0  # l'etat est cree a la premiere execution
    assert analyzer.status["collection_up"] is True


# ----------------------------- curseur et redemarrage -----------------------------
def test_state_row_is_created_on_first_run(analyzer_db, fake):
    assert read_cursor(analyzer_db) is None
    analyzer.run_once(fake)
    assert read_cursor(analyzer_db) == 0


def test_analysis_resumes_from_saved_cursor_after_restart(analyzer_db, fake):
    """Apres un redemarrage, on reprend la ou on s'etait arrete : rien n'est relu ni perdu."""
    with analyzer_db() as db:
        db.add(models.AnalysisState(id=1, last_measurement_id=10))
        db.commit()
    for mid in (8, 9, 10, 11, 12):
        fake.add(mid, "TEMPERATURE", 23.0)
    assert analyzer.run_once(fake) == 2
    assert fake.get_params[0]["since_id"] == 10
    assert read_cursor(analyzer_db) == 12


def test_batch_size_limits_one_cycle(analyzer_db, fake, monkeypatch):
    monkeypatch.setattr(analyzer, "BATCH_SIZE", 2)
    for mid in range(1, 6):
        fake.add(mid, "TEMPERATURE", 23.0)
    assert analyzer.run_once(fake) == 2
    assert fake.get_params[0]["limit"] == 2
    assert read_cursor(analyzer_db) == 2
    assert analyzer.run_once(fake) == 2  # le cycle suivant continue
    assert read_cursor(analyzer_db) == 4


# ---------------- SCENARIO DE PANNE 1 : Alert Service arrete (docs/resultats) ----------------
def test_alert_down_blocks_cursor_just_before_faulty_measurement_then_catches_up(analyzer_db, fake):
    for mid in (1, 2, 4, 5):
        fake.add(mid, "TEMPERATURE", 23.0)
    fake.add(3, "TEMPERATURE", 55.0)  # la mesure anormale (comme id 5257 = 55 C dans le rapport)

    fake.alert_mode = "down"  # docker compose stop alert-service
    assert analyzer.run_once(fake) == 2          # 1 et 2 traitees, arret devant la 3
    assert read_cursor(analyzer_db) == 2         # curseur BLOQUE juste avant la mesure fautive
    assert analyzer.status["alert_up"] is False
    assert analyzer.status["last_error"].startswith("Alert Service indisponible")
    assert fake.alerts == {}

    fake.add(6, "TEMPERATURE", 23.0)             # Collection continue de stocker pendant la panne
    assert analyzer.run_once(fake) == 0          # toujours en panne : rien ne bouge
    assert read_cursor(analyzer_db) == 2

    fake.alert_mode = "up"                       # docker compose start alert-service
    assert analyzer.run_once(fake) == 4          # RATTRAPAGE : 3, 4, 5, 6
    assert read_cursor(analyzer_db) == 6
    assert list(fake.alerts) == [3]              # l'alerte est creee, UNE seule fois
    assert analyzer.status["alert_up"] is True
    assert analyzer.status["last_error"] is None


def test_alert_server_error_is_treated_like_a_downtime(analyzer_db, fake):
    fake.add(1, "TEMPERATURE", 55.0)
    fake.alert_mode = "error500"
    assert analyzer.run_once(fake) == 0
    assert read_cursor(analyzer_db) == 0
    assert analyzer.status["alert_up"] is False
    assert "erreur 500" in analyzer.status["last_error"]


def test_alert_rejection_does_not_block_the_cursor(analyzer_db, fake):
    """Si Alert REFUSE definitivement (4xx), on n'insiste pas : sinon une mesure bloquerait tout."""
    fake.add(1, "TEMPERATURE", 55.0)
    fake.add(2, "TEMPERATURE", 23.0)
    fake.alert_mode = "reject"
    assert analyzer.run_once(fake) == 2
    assert read_cursor(analyzer_db) == 2
    assert analyzer.status["alerts_sent"] == 0


# -------------- SCENARIO DE PANNE 2 : Data Collection arrete --------------
def test_collection_down_changes_nothing_and_recovers(analyzer_db, fake):
    fake.add(1, "TEMPERATURE", 23.0)
    analyzer.run_once(fake)
    assert read_cursor(analyzer_db) == 1

    fake.collection_up = False                   # docker compose stop data-collection
    assert analyzer.run_once(fake) == 0
    assert read_cursor(analyzer_db) == 1
    assert analyzer.status["collection_up"] is False
    assert analyzer.status["last_error"].startswith("Collection indisponible")

    fake.collection_up = True                    # retour du service
    fake.add(2, "TEMPERATURE", 55.0)
    assert analyzer.run_once(fake) == 1
    assert read_cursor(analyzer_db) == 2
    assert list(fake.alerts) == [2]
    assert analyzer.status["collection_up"] is True
    assert analyzer.status["last_error"] is None


# ---------------------------------- idempotence ----------------------------------
def test_replaying_the_same_measurements_never_duplicates_alerts(analyzer_db, fake):
    """Cursor remis a 0 (ex. base d'Analysis reinitialisee) : Alert voit des doublons, ignores."""
    for mid in (1, 2):
        fake.add(mid, "TEMPERATURE", 55.0)
    analyzer.run_once(fake)
    assert sorted(fake.alerts) == [1, 2]

    with analyzer_db() as db:
        db.get(models.AnalysisState, 1).last_measurement_id = 0
        db.commit()
    analyzer.run_once(fake)                      # tout est renvoye a Alert
    assert sorted(fake.alerts) == [1, 2]         # toujours 2 alertes, pas 4
    assert fake.post_count == 4                  # 4 envois, dont 2 doublons
