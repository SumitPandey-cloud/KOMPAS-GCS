"""Tests for deleting old flight logs and recordings (issue #60)."""

import logging
import os
import sys
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from config.settings import DEFAULT_CONFIG, ConfigManager  # noqa: E402
from utils.file_retention import remove_old_flight_logs, remove_old_recordings  # noqa: E402
from utils.telemetry_logger import TelemetryLogger  # noqa: E402
from utils.video_recorder import VideoRecorder  # noqa: E402

FLIGHTS = [f"flight_2026010{day}_120000.csv" for day in range(1, 6)]


def make_files(folder, *names):
    for name in names:
        (folder / name).write_text("x")


def names_in(folder):
    return {path.name for path in folder.iterdir()}


def test_oldest_flight_logs_are_removed_and_logged(tmp_path, caplog):
    make_files(tmp_path, *FLIGHTS, "notes.csv")
    with caplog.at_level(logging.INFO):
        remove_old_flight_logs(tmp_path, keep=3)
    assert names_in(tmp_path) == {*FLIGHTS[2:], "notes.csv"}
    assert "Removed old flight log: " + str(tmp_path / FLIGHTS[0]) in caplog.text


def test_zero_keeps_every_file(tmp_path):
    make_files(tmp_path, *FLIGHTS, "flight_recording_20260101_120000.mp4")
    remove_old_flight_logs(tmp_path, keep=0)
    remove_old_recordings(tmp_path, keep=0)
    assert len(names_in(tmp_path)) == 6


def test_only_exact_names_are_touched(tmp_path):
    others = {
        "flight_20260101_120000.csv.bak",
        "flight_20260101_120000_edited.csv",
        "my_flight_20260101_120000.csv",
        "flight_2026_01.csv",
        "kompas.log",
    }
    make_files(tmp_path, *FLIGHTS, *others)
    (tmp_path / "flight_20250101_120000.csv").mkdir()
    remove_old_flight_logs(tmp_path, keep=1)
    assert names_in(tmp_path) == {FLIGHTS[-1], "flight_20250101_120000.csv", *others}


def test_age_comes_from_the_name_not_the_modification_time(tmp_path):
    make_files(tmp_path, *FLIGHTS)
    os.utime(tmp_path / FLIGHTS[0], (4_000_000_000, 4_000_000_000))  # copied or edited later
    remove_old_flight_logs(tmp_path, keep=4)
    assert FLIGHTS[0] not in names_in(tmp_path)


def test_flights_in_the_same_second_are_ordered_by_number(tmp_path):
    base = "flight_20260101_120000"
    make_files(tmp_path, f"{base}.csv", f"{base}_2.csv", f"{base}_10.csv")
    remove_old_flight_logs(tmp_path, keep=1)
    assert names_in(tmp_path) == {f"{base}_10.csv"}


def test_the_file_just_saved_is_never_removed(tmp_path):
    """The clock of a field laptop can be wrong, so the newest flight may have the oldest name."""
    just_saved = tmp_path / "flight_20200101_000000.csv"
    make_files(tmp_path, *FLIGHTS, just_saved.name)
    remove_old_flight_logs(tmp_path, keep=2, just_saved=just_saved)
    assert names_in(tmp_path) == {just_saved.name, FLIGHTS[-1]}


def test_a_file_that_cannot_be_removed_does_not_stop_the_others(tmp_path, caplog):
    make_files(tmp_path, *FLIGHTS)
    real_unlink = type(tmp_path).unlink

    def unlink(path, *args, **kwargs):
        if path.name == FLIGHTS[0]:
            raise PermissionError("in use")
        return real_unlink(path, *args, **kwargs)

    with patch.object(type(tmp_path), "unlink", unlink):
        remove_old_flight_logs(tmp_path, keep=3)
    assert names_in(tmp_path) == {FLIGHTS[0], *FLIGHTS[2:]}
    assert "in use" in caplog.text


def test_a_missing_folder_is_not_an_error(tmp_path):
    remove_old_flight_logs(tmp_path / "missing", keep=1)


def test_old_recordings_go_with_their_metadata_and_snapshots_count_separately(tmp_path):
    days = ("20260101_120000", "20260102_120000", "20260103_120000")
    for day in days:
        make_files(tmp_path, f"flight_recording_{day}.mp4",
                   f"flight_recording_{day}_metadata.json", f"snapshot_{day}.jpg")
    make_files(tmp_path, "holiday.mp4", FLIGHTS[0])
    remove_old_recordings(tmp_path, keep=2)
    expected = {"holiday.mp4", FLIGHTS[0]}
    for day in days[1:]:
        expected |= {f"flight_recording_{day}.mp4",
                     f"flight_recording_{day}_metadata.json", f"snapshot_{day}.jpg"}
    assert names_in(tmp_path) == expected


def test_telemetry_logger_cleans_up_after_a_flight(tmp_path):
    make_files(tmp_path, *FLIGHTS, "notes.csv")
    logger = TelemetryLogger(log_dir=str(tmp_path), keep_files=3)
    logger.start_logging()
    current = logger.get_current_log_file().name
    assert len(names_in(tmp_path)) == 7  # nothing is removed during the flight
    logger.stop_logging()
    assert names_in(tmp_path) == {current, *FLIGHTS[3:], "notes.csv"}


def test_video_recorder_cleans_up_after_a_recording(tmp_path):
    old = "flight_recording_20200101_120000"
    make_files(tmp_path, f"{old}.mp4", f"{old}_metadata.json")

    def open_writer(filename, *args):
        make_files(tmp_path, os.path.basename(filename))
        return MagicMock()

    with patch("utils.video_recorder.cv2.VideoWriter", side_effect=open_writer):
        recorder = VideoRecorder(video_config={"recording_directory": str(tmp_path),
                                               "keep_recordings": 1})
        recorder.start_recording()
        assert f"{old}.mp4" in names_in(tmp_path)
        recorder.stop_recording()
    new = os.path.splitext(os.path.basename(recorder.recording_filename))[0]
    assert names_in(tmp_path) == {f"{new}.mp4", f"{new}_metadata.json"}


@pytest.mark.parametrize("keep, left", [(0, 2), (1, 1)])
def test_video_window_cleans_up_after_a_recording(tmp_path, keep, left):
    pytest.importorskip("tkinter")
    from gui.video_window import VideoWindow

    names = ["flight_recording_20200101_120000.mp4", "flight_recording_20200102_120000.mp4"]
    make_files(tmp_path, *names)
    window = VideoWindow(parent=None, config={"video": {"recording_directory": str(tmp_path),
                                                        "keep_recordings": keep}})
    window.record_btn = MagicMock()
    window.recording_var = MagicMock()
    window.is_recording = True
    window.recording_filename = str(tmp_path / names[1])
    with patch("gui.video_window.messagebox"):
        window.stop_recording()
    assert names_in(tmp_path) == set(names[-left:])


def test_default_settings():
    assert DEFAULT_CONFIG["logging"]["keep_flight_logs"] == 100
    assert DEFAULT_CONFIG["video"]["keep_recordings"] == 0


@pytest.mark.parametrize("key", ["logging.keep_flight_logs", "video.keep_recordings"])
@pytest.mark.parametrize("value, valid", [(0, True), (5, True), (-1, False), (2.5, False), (True, False)])
def test_settings_are_validated(tmp_path, key, value, valid):
    manager = ConfigManager(tmp_path / "missing.yaml")
    manager.set(key, value)
    assert any(key in error for error in manager.validate_config()) is not valid
