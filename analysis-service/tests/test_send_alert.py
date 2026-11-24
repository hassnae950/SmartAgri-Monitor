"""Tests de send_alert : contenu de l'alerte et interpretation de la reponse d'Alert Service."""

from types import SimpleNamespace as T

import httpx
import pytest

from app import analyzer

TH = T(id=7, sensor_type="TEMPERATURE", min_value=5.0, max_value=40.0, severity="CRITICAL", plot_id=None)


def meas(value, mid=42):
    return {"id": mid, "sensor_id": 3, "plot_id": 2, "sensor_type": "TEMPERATURE", "value": value}


class StubClient:
    """Faux client HTTP : renvoie un code fixe, ou leve une erreur reseau."""

    def __init__(self, status_code=201, error=None):
        self.status_code = status_code
        self.error = error
        self.sent = None

    def post(self, url, json=None):
        self.sent = json
        if self.error:
            raise self.error

        class R:
            pass

        r = R()
        r.status_code = self.status_code
        return r


def test_payload_contains_everything_alert_service_needs():
    client = StubClient(201)
    assert analyzer.send_alert(client, meas(55.0), TH) == "ok"
    p = client.sent
    assert p["measurement_id"] == 42
    assert p["plot_id"] == 2
    assert p["sensor_id"] == 3
    assert p["threshold_id"] == 7
    assert p["measurement_value"] == 55.0
    assert p["severity"] == "CRITICAL"


def test_message_says_too_high_above_max():
    client = StubClient(201)
    analyzer.send_alert(client, meas(55.0), TH)
    assert "trop haut" in client.sent["message"]


def test_message_says_too_low_below_min():
    client = StubClient(201)
    analyzer.send_alert(client, meas(-3.0), TH)
    assert "trop bas" in client.sent["message"]


@pytest.mark.parametrize(
    "http_status, expected",
    [
        (201, "ok"),        # alerte creee
        (200, "ok"),        # doublon deja enregistre (idempotence)
        (409, "ok"),        # doublon, autre convention
        (500, "retry"),     # Alert en erreur : on reessaiera
        (503, "retry"),
        (400, "rejected"),  # Alert refuse definitivement : on n'insiste pas
        (422, "rejected"),
    ],
)
def test_http_status_is_translated_to_outcome(http_status, expected):
    assert analyzer.send_alert(StubClient(http_status), meas(55.0), TH) == expected


@pytest.mark.parametrize("error", [httpx.ConnectError("refuse"), httpx.ReadTimeout("trop lent")])
def test_network_error_means_retry_and_marks_alert_down(error):
    assert analyzer.send_alert(StubClient(error=error), meas(55.0), TH) == "retry"
    assert analyzer.status["alert_up"] is False
    assert analyzer.status["last_error"].startswith("Alert Service indisponible")


def test_successful_send_marks_alert_up_and_clears_alert_error():
    analyzer.status["last_error"] = "Alert Service indisponible (ConnectError)"
    analyzer.send_alert(StubClient(201), meas(55.0), TH)
    assert analyzer.status["alert_up"] is True
    assert analyzer.status["last_error"] is None


def test_successful_send_keeps_unrelated_error():
    analyzer.status["last_error"] = "Collection indisponible (ConnectError)"
    analyzer.send_alert(StubClient(201), meas(55.0), TH)
    assert analyzer.status["last_error"] == "Collection indisponible (ConnectError)"
