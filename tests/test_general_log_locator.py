from datetime import datetime

import pytest

from auto_mas_general_adapter.log_locator import LogLocator


def test_log_directory_created_after_script_start(tmp_path):
    now = datetime(2026, 11, 25)
    log = tmp_path / "logs" / "2026-11-25.log"
    locator = LogLocator(log, "%Y-%m-%d")

    assert locator.running_candidate(now) is None
    assert locator.latest(now) is None

    log.parent.mkdir()
    log.touch()
    assert locator.running_candidate(now).path == log
    assert locator.latest(now) == log


def test_sequence_filters_bad_dates_and_preserves_runtime_scope(tmp_path):
    now = datetime(2026, 11, 25, 12)
    for name in (
        "2026-11-31-99.log",
        "2026-11-24-100.log",
        "2026-11-25-2.log",
        "2026-11-25-10.log",
        "2026-11-25-15.txt",
    ):
        (tmp_path / name).touch()
    locator = LogLocator(tmp_path / "2026-10-01-1.log", "%Y-%m-%d******")
    assert locator.latest(now).name == "2026-11-25-10.log"
    assert locator.running_candidate(now).number == 15
    assert locator.running_candidate(datetime(2026, 11, 26)) is None
    assert locator.latest(datetime(2026, 11, 26)).name == "2026-11-25-10.log"


@pytest.mark.parametrize("fmt", ["Azur-%Y-%m-%d", "Azur-%Y-%m-%d.log"])
def test_sample_is_not_a_fallback(tmp_path, fmt):
    sample = tmp_path / "Azur-2026-10-01.log"
    current = tmp_path / "Azur-2026-11-25.log"
    current.touch()
    sample.touch()
    locator = LogLocator(sample, fmt)
    now = datetime(2026, 11, 25)
    assert locator.latest(now) == current
    sample.unlink()
    assert locator.running_candidate(now).path == current
    current.unlink()
    assert locator.latest(now) is None


def test_latest_prefers_non_future_candidates_for_partial_formats(tmp_path):
    cross_year = tmp_path / "year"
    cross_year.mkdir()
    for name in ("12-30.log", "12-31.log", "01-02.log"):
        (cross_year / name).touch()
    locator = LogLocator(cross_year / "12-30.log", "%m-%d")
    now = datetime(2027, 1, 2, 10)
    assert locator.latest(now) == cross_year / "01-02.log"
    (cross_year / "01-02.log").unlink()
    assert locator.latest(now) == cross_year / "12-31.log"

    cross_midnight = tmp_path / "time"
    cross_midnight.mkdir()
    for name in ("23-30-00.log", "07-50-00.log"):
        (cross_midnight / name).touch()
    time_locator = LogLocator(cross_midnight / "23-30-00.log", "%H-%M-%S")
    assert (
        time_locator.latest(datetime(2026, 12, 24, 8, 0, 0))
        == cross_midnight / "07-50-00.log"
    )
