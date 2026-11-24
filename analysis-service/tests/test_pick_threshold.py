"""Tests de pick_threshold : seuil de la parcelle d'abord, sinon seuil global."""

from types import SimpleNamespace as T

from app.analyzer import pick_threshold

GLOBAL_TEMP = T(id=1, sensor_type="TEMPERATURE", plot_id=None)
PLOT2_TEMP = T(id=10, sensor_type="TEMPERATURE", plot_id=2)
GLOBAL_AIR = T(id=2, sensor_type="AIR_HUMIDITY", plot_id=None)


def m(sensor_type="TEMPERATURE", plot_id=1):
    return {"sensor_type": sensor_type, "plot_id": plot_id}


def test_global_threshold_is_used_when_plot_has_none():
    assert pick_threshold([GLOBAL_TEMP, GLOBAL_AIR], m("TEMPERATURE", plot_id=1)) is GLOBAL_TEMP


def test_plot_specific_threshold_wins_over_global():
    assert pick_threshold([GLOBAL_TEMP, PLOT2_TEMP], m("TEMPERATURE", plot_id=2)) is PLOT2_TEMP


def test_priority_does_not_depend_on_list_order():
    assert pick_threshold([PLOT2_TEMP, GLOBAL_TEMP], m("TEMPERATURE", plot_id=2)) is PLOT2_TEMP
    assert pick_threshold([GLOBAL_TEMP, PLOT2_TEMP], m("TEMPERATURE", plot_id=2)) is PLOT2_TEMP


def test_threshold_of_another_plot_is_ignored():
    # PLOT2_TEMP ne doit pas s'appliquer a la parcelle 1 : on retombe sur le global
    assert pick_threshold([PLOT2_TEMP, GLOBAL_TEMP], m("TEMPERATURE", plot_id=1)) is GLOBAL_TEMP


def test_threshold_of_another_sensor_type_is_ignored():
    assert pick_threshold([GLOBAL_AIR], m("TEMPERATURE")) is None


def test_no_threshold_at_all_returns_none():
    assert pick_threshold([], m()) is None


def test_only_other_plots_threshold_returns_none():
    assert pick_threshold([PLOT2_TEMP], m("TEMPERATURE", plot_id=1)) is None
