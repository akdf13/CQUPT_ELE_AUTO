import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import register_windows_task as task


def test_validate_daily_time_normalizes_hour_and_minute():
    assert task.validate_daily_time("7:5") == "07:05"


def test_validate_daily_time_rejects_invalid_time():
    with pytest.raises(Exception):
        task.validate_daily_time("24:00")


def test_build_runner_script_calls_history_export_command():
    content = task.build_runner_script(
        project_dir=Path("D:/Codex/CTF Auto/challenges/CQUPT/CQUPT_Ele_Query"),
        uv_path="uv",
        config_path=Path("C:/Users/Lenovo/AppData/Roaming/cqupt-ele/login.json"),
        history_csv=Path("C:/Users/Lenovo/AppData/Local/cqupt-ele/history.csv"),
        history_json=Path("C:/Users/Lenovo/AppData/Local/cqupt-ele/history.json"),
        log_path=Path("C:/Users/Lenovo/AppData/Local/cqupt-ele/daily-task.log"),
    )

    assert "uv" in content
    assert "--directory" in content
    assert "cqupt-ele" in content
    assert "--history-csv" in content
    assert "--history-json" in content
    assert "daily-task.log" in content


def test_build_create_command_uses_daily_schedule():
    command = task.build_create_command(
        task_name="CQUPT_Ele_Query_Daily",
        task_time="23:50",
        runner_path=Path("C:/Users/Lenovo/AppData/Local/cqupt-ele/run_daily_query.cmd"),
    )

    assert command == [
        "schtasks",
        "/Create",
        "/TN",
        "CQUPT_Ele_Query_Daily",
        "/SC",
        "DAILY",
        "/ST",
        "23:50",
        "/TR",
        '"C:\\Users\\Lenovo\\AppData\\Local\\cqupt-ele\\run_daily_query.cmd"',
        "/F",
    ]
