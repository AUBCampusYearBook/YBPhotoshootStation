"""Demo restart, exit, and folder ownership regressions."""

from pathlib import Path

from PySide6.QtCore import QSettings
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMessageBox
import pytest

from yearbook.camera import CaptureEnvelope
from yearbook.gui import MainWindow, app_data
from yearbook.service import StationService, checksum, safe_path
from yearbook.workspace_preferences import event_workspace, remember_event_workspace, startup_workspace
from test_camera_gui import camera_window, connect
from test_canon import FakeCanon, FakeTime, jpeg


@pytest.fixture(autouse=True)
def preferences(tmp_path, monkeypatch):
    path = str(tmp_path / "preferences.ini")
    factory = lambda: QSettings(path, QSettings.Format.IniFormat)
    monkeypatch.setattr("yearbook.gui.QSettings", factory)
    return factory()


def register(qtbot, window):
    def cleanup(widget):
        qtbot.waitUntil(lambda: not widget.busy, timeout=30000)
        if widget.camera_connected:
            widget.disconnect_camera()
            qtbot.waitUntil(lambda: not widget.busy and not widget.camera_connected, timeout=30000)
        active = widget.service.active_session()
        if active:
            widget.service.finish_session(active["session_key"])
    qtbot.addWidget(window, before_close_func=cleanup)
    return window


@pytest.mark.parametrize("entry", ["open_camera_demo", "open_demo", "open_camera_test"])
def test_all_demo_entry_points_use_one_folder_and_keep_event_preference(qtbot, tmp_path, preferences, entry):
    original = register(qtbot, MainWindow(tmp_path / "event"))
    original.show()
    getattr(original, entry)()
    demo = register(qtbot, original.next_window)
    assert demo.root == (app_data() / "camera-demo").resolve()
    assert demo._config["is_camera_demo"] and not demo._config["is_demo"]
    assert len(demo.service.students()) == 5
    assert Path(preferences.value("workspace")) == original.root
    assert startup_workspace(preferences, app_data() / "workspace") == original.root
    assert demo.camera_demo_button.text() == "Leave demo"


@pytest.mark.parametrize("unfinished", [False, True])
def test_reopened_demo_can_leave_without_an_in_memory_return_path(qtbot, tmp_path, preferences, monkeypatch, photo, unfinished):
    original = register(qtbot, MainWindow(tmp_path / "original"))
    original.show()
    original.open_camera_demo()
    demo = register(qtbot, original.next_window)
    demo_root = demo.root
    if unfinished:
        key = demo.service.start_session(demo.service.lookup("testcam1")["student_key"], identity_confirmed=True)
        asset = demo.service.ingest(CaptureEnvelope(key, photo))
        demo.refresh()
        monkeypatch.setattr(QMessageBox, "question", lambda *a, **kw: QMessageBox.StandardButton.Yes)
    demo.close()
    # Opening another window recreates the state after terminating the process.
    reopened = register(qtbot, MainWindow(demo_root))
    reopened.show()
    reopened.open_camera_demo()
    restored = register(qtbot, reopened.next_window)
    assert restored.root == original.root and restored.isVisible()
    assert not reopened.isVisible()
    assert not restored._config["is_camera_demo"]
    if unfinished:
        assert reopened.service.sessions()[0]["state"] == "needs-review"
        assert checksum(safe_path(demo_root, asset["relative_path"])) == asset["sha256"]


@pytest.mark.parametrize("kind", ["camera", "sample"])
def test_legacy_saved_demo_preference_returns_to_event_and_retains_demo_photos(tmp_path, preferences, kind, photo):
    real = StationService(tmp_path / "real")
    remember_event_workspace(preferences, real.root)
    demo = StationService(tmp_path / "old-demo")
    demo.seed_camera_demo() if kind == "camera" else demo.seed_demo()
    person = demo.students()[0]
    session = demo.start_session(person["student_key"], identity_confirmed=True)
    asset = demo.ingest(CaptureEnvelope(session, photo))
    demo.finish_session(session)
    preferences.setValue("workspace", str(demo.root))
    assert startup_workspace(preferences, tmp_path / "default") == real.root
    assert checksum(safe_path(demo.root, asset["relative_path"])) == asset["sha256"]


def test_invalid_or_self_referencing_demo_return_path_uses_a_real_event(tmp_path, preferences):
    demo = StationService(tmp_path / "demo")
    demo.seed_camera_demo()
    for key in ("workspace", "last_event_workspace", "camera_demo_return_workspace"):
        preferences.setValue(key, str(demo.root))
    target = event_workspace(preferences, tmp_path / "new-event", exclude=demo.root)
    assert target == tmp_path / "new-event"
    assert not target.exists()  # Resolving preferences must not create workspaces.


def test_legacy_camera_test_event_is_not_mistaken_for_the_demo(tmp_path, preferences):
    real = StationService(tmp_path / "camera-test")
    real.seed_camera_test()
    remember_event_workspace(preferences, real.root)
    assert startup_workspace(preferences, tmp_path / "default") == real.root


def test_cannot_switch_folders_with_a_live_student(qtbot, tmp_path, synthetic_roster, monkeypatch, preferences):
    original = register(qtbot, MainWindow(tmp_path / "event"))
    original.service.configure("Synthetic event", "ST01")
    original.service.import_roster(synthetic_roster)
    original.service.start_session(original.service.lookup("test1")["student_key"], identity_confirmed=True)
    original.refresh()
    remember_event_workspace(preferences, original.root)
    errors = []
    monkeypatch.setattr(original, "error", errors.append)
    original.switch_workspace(tmp_path / "other")
    assert original.next_window is None and not (tmp_path / "other").exists()
    assert errors and "Finish the current student" in errors[0]
    assert Path(preferences.value("workspace")) == original.root


def test_leave_demo_finishes_pending_photo_and_disconnects_safely(qtbot, tmp_path, synthetic_roster, monkeypatch):
    original, drivers = camera_window(qtbot, tmp_path, synthetic_roster, monkeypatch)
    original.open_camera_demo()
    demo = register(qtbot, original.next_window)
    demo.sdk_path.setText("synthetic")
    connect(qtbot, demo)
    demo.demo_capture()
    qtbot.waitUntil(lambda: not demo.busy and demo.active is not None, timeout=10000)
    session = demo.active["session_key"]
    drivers[-1].pending.append(("LAST-DEMO.JPG", jpeg(drivers[-1].clock())))
    assert demo.camera_demo_button.isEnabled()
    demo.open_camera_demo()
    qtbot.waitUntil(lambda: demo.next_window is not None and not demo.isVisible(), timeout=15000)
    restored = register(qtbot, demo.next_window)
    assert restored.root == original.root and not demo.camera_connected
    assert demo.service.active_session() is None
    asset = demo.service.assets(session)[0]
    assert checksum(safe_path(demo.root, asset["relative_path"])) == asset["sha256"]
    assert len(restored.service.sessions()) == 0


def test_failed_demo_finish_never_switches_or_discards_the_student(qtbot, tmp_path, synthetic_roster, monkeypatch):
    from yearbook.camera import CameraError
    original, drivers = camera_window(qtbot, tmp_path, synthetic_roster, monkeypatch)
    original.open_camera_demo()
    demo = register(qtbot, original.next_window)
    demo.sdk_path.setText("synthetic")
    connect(qtbot, demo)
    demo.demo_capture()
    qtbot.waitUntil(lambda: not demo.busy and demo.active is not None, timeout=10000)
    session = demo.active["session_key"]
    errors = []
    monkeypatch.setattr(demo, "error", errors.append)
    def fail(*args):
        raise CameraError("Synthetic unfinished transfer")
    with monkeypatch.context() as patch:
        patch.setattr(demo.camera_worker.connector, "drain_session", fail)
        demo.open_camera_demo()
        qtbot.waitUntil(lambda: not demo.busy and bool(errors), timeout=10000)
    assert demo.next_window is None and not demo.leave_demo_pending
    assert demo.service.active_session()["session_key"] == session


def test_folder_buttons_and_display_use_the_active_workspace(qtbot, tmp_path, synthetic_roster, photo, monkeypatch):
    original = register(qtbot, MainWindow(tmp_path / "event"))
    original.service.configure("Synthetic event", "ST01")
    original.service.import_roster(synthetic_roster)
    key = original.service.start_session(original.service.lookup("test1")["student_key"], identity_confirmed=True)
    asset = original.service.ingest(CaptureEnvelope(key, photo))
    original.refresh()
    urls = []
    monkeypatch.setattr(QDesktopServices, "openUrl", urls.append)
    original.open_student_folder()
    expected = safe_path(original.root, asset["relative_path"])
    assert Path(urls[-1].toLocalFile()) == expected.parent.parent
    assert str(expected.parent) in original.capture_storage.text()
    assert expected.parent.parent.name == "202600001_test1"
    assert checksum(expected) == checksum(photo)


def test_camera_photos_keep_correct_folders_across_demo_real_students_and_restart(tmp_path, synthetic_roster):
    from yearbook.archives import restore_backup, validate_backup
    from yearbook.canon import CanonConnector

    demo = StationService(tmp_path / "camera-demo")
    demo.seed_camera_demo()
    real = StationService(tmp_path / "event")
    real.configure("Synthetic event", "ST01")
    real.import_roster(synthetic_roster)

    def capture(service, username, filename):
        clock = FakeTime()
        driver = FakeCanon(clock)
        connector = CanonConnector(service, "synthetic", driver=driver, monotonic=clock.now, sleep=clock.sleep)
        connector.connect()
        person = service.lookup(username)
        session = service.start_session(person["student_key"], identity_confirmed=True, capture_mode="canon")
        connector.start_session(session)
        driver.pending.append((filename, jpeg(driver.clock())))
        connector.drain_session(session)
        service.finish_session(session)
        connector.disconnect()
        assets = service.assets(session)
        assert len(assets) == 1 and not service.camera_transfers()
        asset = assets[0]
        saved = safe_path(service.root, asset["relative_path"])
        assert saved.parent.parent.name == person["student_id"] + "_" + person["username"]
        assert checksum(saved) == asset["sha256"]
        return asset

    demo_asset = capture(demo, "testcam1", "DEMO.JPG")
    first = capture(real, "test1", "REAL1.JPG")
    second = capture(real, "test2", "REAL2.JPG")
    real = StationService(real.root)
    retake = capture(real, "test1", "RETAKE.JPG")
    assert [a["picture_number"] for a in (first, second, retake)] == [1, 2, 3]
    assert demo_asset["picture_number"] == 1
    assert Path(first["relative_path"]).parent.parent == Path(retake["relative_path"]).parent.parent
    assert Path(first["relative_path"]).parent != Path(retake["relative_path"]).parent
    backup = real.export_backup(tmp_path / "event.zip")
    validate_backup(backup)
    restored = restore_backup(backup, tmp_path / "restored")
    for asset in (first, second, retake):
        assert checksum(safe_path(restored, asset["relative_path"])) == asset["sha256"]
        assert not safe_path(demo.root, asset["relative_path"]).exists()
    assert not safe_path(real.root, demo_asset["relative_path"]).exists()
