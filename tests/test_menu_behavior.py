import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import cqupt_ele
from cqupt_ele import format_missing_login_message, save_credentials
from menu import run_choice


def test_query_uses_saved_default_room_without_prompt(tmp_path, monkeypatch):
    config = tmp_path / "login.json"
    save_credentials(config, "1000000", "secret", building="999", room="999")
    monkeypatch.setenv("CQUPT_ELE_CONFIG", str(config))
    calls = []

    run_choice("1", ask=lambda _prompt: (_ for _ in ()).throw(AssertionError("不应询问楼栋房间")), dispatch=calls.append)

    assert calls == [[]]


def test_resolve_query_target_returns_normalized_target_from_saved_defaults(tmp_path):
    config = tmp_path / "login.json"
    save_credentials(config, "1000000", "secret", building="888", room="888")

    target = cqupt_ele.resolve_query_target(None, None, config)

    assert target.building == "888"
    assert target.room == "888"
    assert target.allroomno == "88800888"


def test_query_asks_building_and_room_when_saved_defaults_are_missing(tmp_path, monkeypatch):
    config = tmp_path / "login.json"
    save_credentials(config, "1000000", "secret")
    monkeypatch.setenv("CQUPT_ELE_CONFIG", str(config))
    answers = iter(["888", "888"])
    calls = []

    run_choice("1", ask=lambda _prompt: next(answers), dispatch=calls.append)

    assert calls == [["--building", "888", "--room", "888"]]


def test_query_accepts_full_room_number_without_manual_building(tmp_path, monkeypatch):
    config = tmp_path / "login.json"
    save_credentials(config, "1000000", "secret")
    monkeypatch.setenv("CQUPT_ELE_CONFIG", str(config))
    answers = iter(["", "99900999"])
    calls = []

    run_choice("1", ask=lambda _prompt: next(answers), dispatch=calls.append)

    assert calls == [["--room", "99900999"]]


def test_query_cancels_when_manual_building_or_room_is_empty(tmp_path, monkeypatch, capsys):
    config = tmp_path / "login.json"
    save_credentials(config, "1000000", "secret")
    monkeypatch.setenv("CQUPT_ELE_CONFIG", str(config))
    answers = iter(["", "999"])
    calls = []

    run_choice("1", ask=lambda _prompt: next(answers), dispatch=calls.append)

    assert calls == []
    assert "使用短房间号时必须提供楼栋编号" in capsys.readouterr().out


def test_menu_error_suggests_account_config_when_login_is_missing():
    text = cqupt_ele.format_user_error(SystemExit("错误：未找到本地登录信息：C:/tmp/login.json"), context="menu")

    assert "请先选择 3. 账号配置" in text
    assert "uv run" not in text


def test_cli_error_keeps_save_login_command_when_login_is_missing():
    text = cqupt_ele.format_user_error(
        RuntimeError(format_missing_login_message(Path("C:/tmp/login.json"))),
        context="cli",
    )

    assert text.startswith("错误：")
    assert "uv run cqupt-ele --save-login" in text


def test_menu_error_explains_wrong_password_action():
    text = cqupt_ele.format_user_error(SystemExit("错误：用户名或密码错误"), context="menu")

    assert "账号或密码可能不正确" in text
    assert "3. 账号配置" in text


def test_menu_error_explains_network_timeout():
    text = cqupt_ele.format_user_error(
        SystemExit("错误：HTTPSConnectionPool(host='x', port=443): Read timed out."),
        context="menu",
    )

    assert "网络超时" in text
    assert "稍后重试" in text


def test_run_uses_precomputed_room_number_without_fetching_buildings(monkeypatch):
    building_calls = []

    def fake_login(base_url, newid_url, userno, password):
        return {"item": {"userid": "uid", "empvo": {"empId": "emp"}, "tokenId": "token"}}

    def fake_query_room(base_url, login_data, allroomno):
        assert allroomno == "99900999"
        return {
            "amount": "电量328.0水量0",
            "totalValue": "电费160.92水费0",
            "blanceValue": "-140.62",
            "recordTime": "电时间2026/6/26 14:00:00水时间2026/6/26 14:00:00",
            "roomDetail": "示例楼栋999",
        }

    monkeypatch.setattr(cqupt_ele, "login", fake_login)
    monkeypatch.setattr(cqupt_ele, "query_room", fake_query_room)
    monkeypatch.setattr(cqupt_ele, "get_buildings", lambda *_args: building_calls.append(True) or [])
    monkeypatch.setattr(
        cqupt_ele,
        "build_allroomno",
        lambda *_args: (_ for _ in ()).throw(AssertionError("不应重复计算完整房间编号")),
    )

    result = cqupt_ele.run("1000000", "secret", "999", None, building="999", allroomno="99900999")

    assert building_calls == []
    assert result.room == "示例楼栋999"
