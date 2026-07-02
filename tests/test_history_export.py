import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import cqupt_ele
from cqupt_ele import Result, append_history, default_history_paths, save_credentials


def test_default_history_paths_live_in_state_dir(tmp_path):
    paths = default_history_paths({"CQUPT_ELE_STATE_DIR": str(tmp_path)})

    assert paths.csv == tmp_path / "history.csv"
    assert paths.json == tmp_path / "history.json"


def test_format_result_labels_monthly_totals():
    result = Result(
        allroomno="99900999",
        room="示例楼栋999",
        reading=328.0,
        total=160.92,
        balance=-140.62,
        record_time="电时间2026/6/26 14:00:00水时间2026/6/26 14:00:00",
        delta=1.25,
        fee_delta=0.61,
    )

    text = cqupt_ele.format_result(result)

    assert "本月累计用电量：328.0" in text
    assert "本月累计电费：160.92" in text
    assert "\n累计用电量：" not in text
    assert "\n累计电费：" not in text


def test_append_history_writes_csv_and_json(tmp_path):
    csv_path = tmp_path / "history.csv"
    json_path = tmp_path / "history.json"
    result = Result(
        allroomno="99900999",
        room="示例楼栋999",
        reading=328.0,
        total=160.92,
        balance=-140.62,
        record_time="电时间2026/6/26 14:00:00水时间2026/6/26 14:00:00",
        delta=1.25,
        fee_delta=0.61,
    )

    append_history(result, csv_path=csv_path, json_path=json_path, queried_at="2026-06-27T23:50:00")

    with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert rows == [
        {
            "queried_at": "2026-06-27T23:50:00",
            "allroomno": "99900999",
            "room": "示例楼栋999",
            "reading": "328.0",
            "total": "160.92",
            "balance": "-140.62",
            "record_time": "2026/6/26 14:00:00",
            "delta": "1.25",
            "fee_delta": "0.61",
        }
    ]

    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["history"][0]["room"] == "示例楼栋999"
    assert data["history"][0]["record_time"] == "2026/6/26 14:00:00"


def test_main_appends_history_when_paths_are_given(tmp_path, monkeypatch):
    config = tmp_path / "login.json"
    csv_path = tmp_path / "history.csv"
    json_path = tmp_path / "history.json"
    save_credentials(config, "1000000", "secret", building="999", room="999")
    result = Result(
        allroomno="99900999",
        room="示例楼栋999",
        reading=328.0,
        total=160.92,
        balance=-140.62,
        record_time="电时间2026/6/26 14:00:00水时间2026/6/26 14:00:00",
        delta=None,
        fee_delta=None,
    )
    monkeypatch.setattr(cqupt_ele, "run", lambda *_args, **_kwargs: result)

    cqupt_ele.main(
        [
            "--config",
            str(config),
            "--history-csv",
            str(csv_path),
            "--history-json",
            str(json_path),
        ]
    )

    assert csv_path.exists()
    assert json_path.exists()
