"""Spring roster, visit, and backup behavior using synthetic identities."""

import json
from pathlib import Path
from zipfile import ZipFile

import pytest
from openpyxl import Workbook
from PySide6.QtCore import Qt

from test_camera_gui import camera_window, connect
from test_canon import jpeg
from yearbook.archives import consolidate_backups, restore_backup, validate_backup
from yearbook.camera import CaptureEnvelope
from yearbook.gui import MainWindow
from yearbook.roster import load_roster
from yearbook.service import StationError, StationService


@pytest.fixture
def faculty_roster(tmp_path):
    book = Workbook()
    sheet = book.active
    sheet.append([
        None, None, "ID", "FIRST LATEST", "LAST LATEST", "EMAIL", None, None, None, None,
        "Shrdgmr_Program_1", None, None, None, "Shrdgmr_Coll_Code_1",
    ])
    for student_id, last, username, program, faculty in (
        ("202600011", "Same", "testsame", "Example-A", "FAS"),
        ("202600011", "Same", "testsame", "Example-B", "fas"),
        ("202600012", "Cross", "testcross", "Example-A", "FAS"),
        ("202600012", "Cross", "testcross", "Example-C", "MSFEA"),
    ):
        sheet.append([
            None, None, student_id, "Synthetic", last, f"{username}@mail.aub.edu",
            None, None, None, None, program, None, None, None, faculty,
        ])
    path = tmp_path / "spring-synthetic.xlsx"
    book.save(path)
    return load_roster(path)


def test_faculty_folders_and_backup_keep_one_student_per_id(station, faculty_roster, photo, tmp_path, monkeypatch):
    monkeypatch.setattr("yearbook.service.utc_now", lambda: "2027-03-15T09:00:00+00:00")
    station.import_roster(faculty_roster)
    same = station.lookup("testsame", current_only=True)
    cross = station.lookup("202600012", current_only=True)
    assert len([p for p in station.students() if p["eligible"]]) == 2
    assert len(same["enrollments"]) == len(cross["enrollments"]) == 2
    with pytest.raises(StationError, match="Choose which faculty"):
        station.start_session(cross["student_key"], identity_confirmed=True)
    with pytest.raises(StationError, match="degree rows"):
        station.start_session(cross["student_key"], identity_confirmed=True, faculty_code="OTHER")
    assert not station.sessions()

    untracked = station.root / "originals/202600012_testcross/2027-03-15_session-01_faculty-FAS"
    untracked.mkdir(parents=True)
    (untracked / "keep.txt").write_text("untracked file")
    expected = {}
    for student, code, visit in (
        (same, None, "01"),
        (cross, "FAS", "02_faculty-FAS"),
        (cross, "MSFEA", "03_faculty-MSFEA"),
        (cross, "FAS", "04_faculty-FAS"),
    ):
        key = station.start_session(student["student_key"], identity_confirmed=True, faculty_code=code)
        asset = station.ingest(CaptureEnvelope(key, photo))
        station.finish_session(key)
        parent = Path(asset["relative_path"]).parent
        assert parent.as_posix() == f"originals/{student['student_id']}_{student['username']}/2027-03-15_session-{visit}"
        picture = len(expected) + 1
        assert asset["picture_number"] == picture
        assert Path(asset["relative_path"]).name.endswith(f"_ST01_0001_P{picture:06d}.jpg")
        expected[key] = (student["student_key"], code or "FAS", parent.as_posix())
    assert (untracked / "keep.txt").read_text() == "untracked file"

    backup = station.export_backup(tmp_path / "spring.zip")
    manifest = validate_backup(backup)
    assert manifest["schema_version"] == 1
    restored = StationService(restore_backup(backup, tmp_path / "restored"))
    combined = tmp_path / "combined"
    consolidate_backups([backup], combined)
    index = json.loads((combined / "index.json").read_text(encoding="utf-8"))
    for sessions in (manifest["sessions"], restored.sessions(), index["sessions"].values()):
        assert {s["session_key"]: (s["student_key"], s["faculty_code"], s["photo_directory"])
                for s in sessions} == expected
    assert all((restored.root / asset["relative_path"]).read_bytes() == photo.read_bytes()
               for asset in manifest["assets"])

    tampered = tmp_path / "tampered.zip"
    manifest["sessions"][0]["faculty_code"] = "OTHER"
    with ZipFile(backup) as source, ZipFile(tampered, "w") as target:
        for name in source.namelist():
            target.writestr(name, json.dumps(manifest) if name == "manifest.json" else source.read(name))
    with pytest.raises(StationError, match="different session owners or faculties"):
        validate_backup(tampered)


def test_single_faculty_has_no_extra_prompt_and_duplicate_name_requires_id(qtbot, station, faculty_roster):
    station.import_roster(faculty_roster)
    station.create_provisional("Synthetic Same")
    window = MainWindow(station.root)
    qtbot.addWidget(window)
    window.show()
    window.search.setText("Synthetic Same")
    window.lookup()
    assert window.found is None
    assert "More than one student" in window.search_feedback.text()
    window.search.setText("202600011")
    window.lookup()
    qtbot.mouseClick(window.confirm, Qt.MouseButton.LeftButton)
    assert not window.faculty_choice.isVisible()
    assert window.start_button.isEnabled()
    qtbot.mouseClick(window.start_button, Qt.MouseButton.LeftButton)
    assert window.active["faculty_code"] == "FAS"
    assert window.active["photo_directory"].endswith("_session-01")
    qtbot.mouseClick(window.finish_button, Qt.MouseButton.LeftButton)


def test_canon_ui_separates_faculties_and_retains_late_transfer_for_review(qtbot, tmp_path, faculty_roster, monkeypatch):
    window, drivers = camera_window(qtbot, tmp_path, faculty_roster, monkeypatch)
    connect(qtbot, window)

    def start(query, faculty):
        window.search.setText(query)
        window.lookup()
        assert window.found["student_id"] == "202600012"
        assert not window.faculty_choice.isVisible()
        qtbot.mouseClick(window.confirm, Qt.MouseButton.LeftButton)
        assert window.faculty_label.text() == "Which faculty are you photographing for?"
        assert window.faculty_choice.isVisible()
        assert window.faculty_choice.currentData() is None
        assert not window.start_button.isEnabled()
        window.faculty_choice.setCurrentIndex(window.faculty_choice.findData(faculty))
        assert window.start_button.isEnabled()
        qtbot.mouseClick(window.start_button, Qt.MouseButton.LeftButton)
        qtbot.waitUntil(lambda: not window.busy and bool(window.active), timeout=10000)
        assert window.active["faculty_code"] == faculty
        assert not window.faculty_choice.isVisible()
        assert "Faculty " + faculty in window.student_card.text()
        return window.active["session_key"]

    first = start("synthetic  CROSS", "FAS")
    driver = drivers[0]
    first_capture = jpeg(driver.clock())
    driver.pending.append(("FAS.JPG", first_capture))
    qtbot.waitUntil(lambda: window.photos.count() == 1, timeout=10000)
    qtbot.mouseClick(window.finish_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: not window.busy and window.active is None, timeout=10000)
    second = start("202600012", "MSFEA")
    driver.pending.append(("LATE.JPG", first_capture))
    driver.pending.append(("MSFEA.JPG", jpeg(driver.clock())))
    qtbot.waitUntil(lambda: window.photos.count() == 1 and bool(window.service.camera_transfers()), timeout=10000)
    first_assets, second_assets = window.service.assets(first), window.service.assets(second)
    assert len(first_assets) == len(second_assets) == 1
    assert "_faculty-FAS/" in first_assets[0]["relative_path"]
    assert "_faculty-MSFEA/" in second_assets[0]["relative_path"]
    assert [first_assets[0]["picture_number"], second_assets[0]["picture_number"]] == [1, 2]
    [late] = window.service.camera_transfers()
    assert late["original_name"] == "LATE.JPG"
    assert late["session_key"] == first

    directory = window.active["photo_directory"]
    window.camera_action("disconnect")
    qtbot.waitUntil(lambda: not window.busy and not window.camera_connected, timeout=10000)
    connect(qtbot, window)
    assert window.active["session_key"] == second
    assert window.active["faculty_code"] == "MSFEA"
    assert window.active["photo_directory"] == directory
    new_driver = drivers[-1]
    new_driver.pending.append(("RECONNECTED.JPG", jpeg(new_driver.clock())))
    qtbot.waitUntil(lambda: window.photos.count() == 2, timeout=10000)
    assert [a["picture_number"] for a in window.service.assets(second)] == [2, 3]


def test_reopening_unfinished_visit_keeps_captured_faculty(qtbot, station, faculty_roster, photo):
    station.import_roster(faculty_roster)
    person = station.lookup("testcross")
    key = station.start_session(person["student_key"], identity_confirmed=True, faculty_code="MSFEA")
    first = station.ingest(CaptureEnvelope(key, photo))
    window = MainWindow(station.root)
    qtbot.addWidget(window)
    window.show()
    qtbot.mouseClick(window.resume_button, Qt.MouseButton.LeftButton)
    assert window.pending_resume == key and "Faculty MSFEA" in window.student_card.text()
    qtbot.mouseClick(window.confirm, Qt.MouseButton.LeftButton)
    assert not window.faculty_choice.isVisible()
    qtbot.mouseClick(window.start_button, Qt.MouseButton.LeftButton)
    assert window.active["session_key"] == key and window.active["faculty_code"] == "MSFEA"
    second = window.service.ingest(CaptureEnvelope(key, photo))
    assert Path(first["relative_path"]).parent == Path(second["relative_path"]).parent
    assert second["picture_number"] == 2
    qtbot.mouseClick(window.finish_button, Qt.MouseButton.LeftButton)
