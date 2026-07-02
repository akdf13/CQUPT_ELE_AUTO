from __future__ import annotations

import argparse
import base64
import csv
import getpass
import json
import hashlib
import os
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Mapping
from urllib.parse import quote_plus

import requests
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad


KEY = b"lyy4pGK2Iw0XtQPq"
MCKEY = "gQCob9ZNJ7k0WUjr"
DEFAULT_BASE_URL = "http://202.202.43.47:8080/ZNCard-Access/appEntrance!gateWay.action"
DEFAULT_NEWID_URL = "http://202.202.43.47:8080/ZNCard-Access/appEntrance!newid.action"
APP_NAME = "cqupt-ele"
Ask = Callable[[str], str]


def _is_object(value: Any) -> bool:
    return isinstance(value, dict)


def tans_params(params: dict[str, Any]) -> str:
    parts: list[str] = []
    for key in params.keys():
        value = params[key]
        key_enc = quote_plus(str(key)) + "="
        if value is None or value == "" or value == "undefined":
            continue
        if _is_object(value):
            for subkey in value.keys():
                subval = value[subkey]
                if subval is None or subval == "" or subval == "undefined":
                    continue
                nested_key = f"{key}[{subkey}]"
                nested_val = str(subval).lower() if isinstance(subval, bool) else str(subval)
                parts.append(f"{quote_plus(nested_key)}={quote_plus(nested_val)}&")
        else:
            val = str(value).lower() if isinstance(value, bool) else str(value)
            parts.append(f"{key_enc}{quote_plus(val)}&")
    return "".join(parts)


def generate_mac(param_string: str) -> str:
    raw = f"{param_string}&MCKEY={MCKEY}"
    segments = raw.split("&")
    segments.sort()
    merged = "".join(segments)
    return hashlib.md5(merged.encode("utf-8")).hexdigest().upper()


def _aes_ecb_encrypt(plaintext: str, key: bytes) -> str:
    cipher = AES.new(key, AES.MODE_ECB)
    encrypted = cipher.encrypt(pad(plaintext.encode("utf-8"), 16))
    return base64.b64encode(encrypted).decode("ascii")


def encrypt(text: str) -> str:
    return _aes_ecb_encrypt(text, KEY)


def decrypt(ciphertext: str) -> str:
    cipher = AES.new(KEY, AES.MODE_ECB)
    plain = cipher.decrypt(base64.b64decode(ciphertext))
    text = unpad(plain, 16).decode("utf-8", errors="replace")
    if "ç" in text or "æ" in text or "å" in text:
        try:
            return text.encode("latin1").decode("utf-8")
        except Exception:
            return text
    return text


def encrypt_sub16(text: str) -> str:
    cipher_text = encrypt(text)
    if len(cipher_text) > 16:
        return cipher_text[:16]
    return cipher_text.ljust(16, "F")


def encrypt_pkey(text: str, key_str: str) -> str:
    return _aes_ecb_encrypt(text, key_str.encode("utf-8"))


def request_api(
    base_url: str,
    data: dict[str, Any],
    *,
    mode: str = "",
    key_seed: str = "",
    usid: str = "",
) -> dict[str, Any]:
    payload = dict(data)
    way = payload.pop("WAY", mode)
    payload.pop("hideLoading", None)
    data_field = payload.pop("DATA", "")
    token = payload.get("TOKEN", "")

    mac_source = tans_params(payload)
    if mac_source.endswith("&"):
        mac_source = mac_source[:-1]
    payload["MAC"] = generate_mac(mac_source)
    if data_field:
        payload["DATA"] = data_field
    payload.pop("TOKEN", None)

    if way == "common":
        post_data = payload
    elif way == "key":
        post_data = {"INFO": encrypt(tans_params(payload)), "USID": usid}
    elif way == "uuid":
        post_data = {"INFO": encrypt_pkey(tans_params(payload), encrypt_sub16(key_seed))}
    else:
        post_data = {"INFO": encrypt_pkey(tans_params(payload), encrypt_sub16(token)), "USID": usid}

    resp = requests.post(base_url, data=post_data, timeout=7)
    resp.raise_for_status()
    arr = resp.json()
    if not arr or arr[0].get("IS_SUCCESS") != "T":
        raise RuntimeError(arr[0].get("MSG", "request failed"))
    return json.loads(decrypt(arr[0]["DATA"]))


def get_newid(newid_url: str) -> str:
    resp = requests.post(newid_url, data={"TIMESTAMP": int(time.time() * 1000)}, timeout=7)
    resp.raise_for_status()
    arr = resp.json()
    if not arr or arr[0].get("IS_SUCCESS") != "T":
        raise RuntimeError(arr[0].get("MSG", "newid failed"))
    return arr[0]["DATA"]


def login(base_url: str, newid_url: str, userno: str, password: str) -> dict[str, Any]:
    uuid = get_newid(newid_url)
    payload = {
        "TIMESTAMP": int(time.time() * 1000),
        "SERVICE_TYPE": "appLoginUser",
        "WAY": "uuid",
        "LOGINTYPE": False,
        "DATA": "",
        "DEVICEID": os.environ.get("CQUPT_DEVICE_ID", "python-desktop"),
        "USERNO": userno,
        "PASSWORD": password,
    }
    return request_api(base_url, payload, mode="uuid", key_seed=uuid)


def get_buildings(base_url: str, login_data: dict[str, Any]) -> list[dict[str, Any]]:
    payload = {
        "TIMESTAMP": int(time.time() * 1000),
        "EMPID": login_data["item"]["empvo"]["empId"],
        "SERVICE_TYPE": "getElectricityBuilding",
        "TOKEN": login_data["item"]["tokenId"],
        "USERID": login_data["item"]["userid"],
        "TYPE": 1,
    }
    return request_api(base_url, payload, usid=login_data["item"]["userid"])["item"]


def query_room(base_url: str, login_data: dict[str, Any], allroomno: str) -> dict[str, Any]:
    payload = {
        "TIMESTAMP": int(time.time() * 1000),
        "EMPID": login_data["item"]["empvo"]["empId"],
        "SERVICE_TYPE": "queryRoomEleByAllroomno",
        "TOKEN": login_data["item"]["tokenId"],
        "USERID": login_data["item"]["userid"],
        "ALLROOMNO": allroomno,
    }
    return request_api(base_url, payload, usid=login_data["item"]["userid"])["item"]


def parse_number(text: str) -> float:
    import re

    m = re.search(r"(-?\d+(?:\.\d+)?)", text)
    if not m:
        raise ValueError(f"no numeric value in {text!r}")
    return float(m.group(1))


def _counter_delta(previous_value: Any, current_value: Any) -> float:
    current_float = float(current_value)
    delta = current_float - float(previous_value)
    return round(current_float if delta < 0 else delta, 2)


def snapshot_delta(previous: dict[str, Any], current: dict[str, Any]) -> float:
    return _counter_delta(previous["reading"], current["reading"])


def snapshot_fee_delta(previous: dict[str, Any], current: dict[str, Any]) -> float:
    return _counter_delta(previous["fee"], current["fee"])


def load_snapshot(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _snapshot_history(data: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not data:
        return []
    history = data.get("history")
    if isinstance(history, list):
        return [item for item in history if isinstance(item, dict)]
    if "reading" in data and "fee" in data:
        return [data]
    return []


def _snapshot_time(item: Mapping[str, Any]) -> datetime | None:
    raw = str(item.get("queried_at") or item.get("timestamp") or "").strip()
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw)
    except ValueError:
        return None


def find_yesterday_snapshot(path: Path, allroomno: str, *, now: datetime | None = None) -> dict[str, Any] | None:
    now = now or datetime.now()
    target_date = (now - timedelta(days=1)).date()
    candidates: list[tuple[datetime, dict[str, Any]]] = []
    for item in _snapshot_history(load_snapshot(path)):
        if item.get("room") != allroomno:
            continue
        queried_at = _snapshot_time(item)
        if queried_at and queried_at.date() == target_date:
            candidates.append((queried_at, item))
    if not candidates:
        return None
    candidates.sort(key=lambda pair: pair[0])
    return candidates[-1][1]


def save_snapshot(path: Path, data: dict[str, Any], *, queried_at: datetime | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    queried_at = queried_at or datetime.now()
    entry = dict(data)
    entry["queried_at"] = queried_at.isoformat(timespec="seconds")
    history = _snapshot_history(load_snapshot(path))
    history.append(entry)
    path.write_text(json.dumps({"history": history}, ensure_ascii=False, indent=2), encoding="utf-8")


def default_config_path(env: Mapping[str, str] | None = None) -> Path:
    env = os.environ if env is None else env
    if env.get("CQUPT_ELE_CONFIG"):
        return Path(env["CQUPT_ELE_CONFIG"]).expanduser()
    if os.name == "nt":
        base = env.get("APPDATA") or env.get("LOCALAPPDATA")
        if base:
            return Path(base) / APP_NAME / "login.json"
    base = env.get("XDG_CONFIG_HOME")
    config_home = Path(base).expanduser() if base else Path.home() / ".config"
    return config_home / APP_NAME / "login.json"


def default_state_dir(env: Mapping[str, str] | None = None) -> Path:
    env = os.environ if env is None else env
    if env.get("CQUPT_ELE_STATE_DIR"):
        return Path(env["CQUPT_ELE_STATE_DIR"]).expanduser()
    if os.name == "nt":
        base = env.get("LOCALAPPDATA") or env.get("APPDATA")
        if base:
            return Path(base) / APP_NAME
    base = env.get("XDG_STATE_HOME")
    state_home = Path(base).expanduser() if base else Path.home() / ".local" / "state"
    return state_home / APP_NAME


def default_snapshot_path(allroomno: str, env: Mapping[str, str] | None = None) -> Path:
    return default_state_dir(env) / "snapshots" / f"{allroomno}.json"


def load_credentials(path: Path) -> dict[str, str] | None:
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    userno = str(data.get("userno", "")).strip()
    password = str(data.get("password", ""))
    if not userno or not password:
        raise RuntimeError(f"本地登录信息不完整：{path}")
    result = {"userno": userno, "password": password}
    building = str(data.get("building", "")).strip()
    room = str(data.get("room", "")).strip()
    if building:
        result["building"] = building
    if room:
        result["room"] = room
    return result


def save_credentials(
    path: Path,
    userno: str,
    password: str,
    *,
    building: str | None = None,
    room: str | None = None,
) -> None:
    userno = userno.strip()
    if not userno or not password:
        raise ValueError("账号和密码不能为空")
    data = {"userno": userno, "password": password}
    if building:
        data["building"] = building.strip()
    if room:
        data["room"] = room.strip()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    try:
        path.chmod(0o600)
    except OSError:
        pass


@dataclass(frozen=True)
class QueryTarget:
    building: str | None
    room: str
    allroomno: str


def format_missing_login_message(config_path: Path) -> str:
    return "\n".join(
        [
            f"未找到本地登录信息：{config_path}",
            "请先保存一卡通账号密码：",
            "  uv run cqupt-ele --save-login (--userno 学号 --password 密码)",
        ]
    )


def _strip_error_prefix(message: str) -> str:
    return message[3:].strip() if message.startswith("错误：") else message


def format_user_error(exc: BaseException, *, context: str = "cli") -> str:
    message = str(exc).strip()
    detail = _strip_error_prefix(message)
    lower = detail.lower()

    if context == "menu":
        if "未找到本地登录信息" in detail:
            return "还没有保存账号信息，请先选择 3. 账号配置（账密本地保存）。"
        if "未配置默认寝室" in detail or "未配置默认楼栋和房间号" in detail:
            return "还没有配置默认寝室，请先选择 3. 账号配置（账密本地保存），或在本次查询时手动输入。"
        if "密码" in detail or "password" in lower or "login" in lower or "登录" in detail:
            return "账号或密码可能不正确，请选择 3. 账号配置（账密本地保存）后重新保存。"
        if "timed out" in lower or "timeout" in lower or "connection" in lower or "network" in lower:
            return "网络超时或校园接口暂时不可用，请稍后重试。"
        return f"错误：{detail}" if detail else "操作失败，请稍后再试。"

    return f"错误：{detail}" if detail else "错误：操作失败，请稍后再试。"


def resolve_credentials(userno: str | None, password: str | None, config_path: Path) -> tuple[str, str]:
    if bool(userno) != bool(password):
        raise ValueError("请同时提供 --userno 和 --password，或都不提供以读取本地登录信息。")
    if userno and password:
        return userno, password
    saved = load_credentials(config_path)
    if not saved:
        raise RuntimeError(format_missing_login_message(config_path))
    return saved["userno"], saved["password"]


def resolve_query_target(building: str | None, room: str | None, config_path: Path) -> QueryTarget:
    saved = load_credentials(config_path) or {}
    resolved_building = (building or saved.get("building") or "").strip() or None
    resolved_room = (room or saved.get("room") or "").strip()
    if not resolved_room:
        raise RuntimeError(
            "未配置默认寝室。查电费前需要配置默认楼栋和房间号。请先运行：\n"
            "  uv run cqupt-ele --save-login --building 楼栋号 --room 房间号"
        )
    allroomno = build_allroomno(resolved_building, resolved_room)
    return QueryTarget(resolved_building, resolved_room, allroomno)


def resolve_query_args_for_menu(config_path: Path, ask: Ask) -> list[str] | None:
    saved = load_credentials(config_path) or {}
    saved_building = saved.get("building", "").strip()
    saved_room = saved.get("room", "").strip()
    if saved_room:
        try:
            build_allroomno(saved_building or None, saved_room)
            return []
        except ValueError:
            pass

    print("当前未配置默认楼栋和房间号，本次查询请手动输入。")
    building = ask("楼栋号（完整房间编号可留空）：").strip()
    room = ask("房间号（可填完整房间编号）：").strip()
    if not room:
        print("房间号不能为空，本次查询已取消。")
        return None
    try:
        build_allroomno(building or None, room)
    except ValueError as exc:
        print(f"{exc}，本次查询已取消。")
        return None
    args = ["--room", room]
    if building:
        args = ["--building", building, *args]
    return args


def _digits(value: str | None, label: str) -> str:
    raw = "" if value is None else str(value).strip()
    digits = "".join(ch for ch in raw if ch.isdigit())
    if not digits:
        names = {"building": "楼栋编号", "room": "房间号"}
        raise ValueError(f"{names.get(label, label)}必须包含数字")
    return digits


def _normalize_building(building: str | None) -> str:
    digits = _digits(building, "building")
    if len(digits) == 3:
        return f"{digits}0"
    return digits


def build_allroomno(building: str | None, room: str) -> str:
    room_digits = _digits(room, "room")
    if len(room_digits) >= 7:
        return room_digits
    if len(room_digits) < 3:
        raise ValueError("房间号必须是完整房间编号，或类似 501/1201 的短房间号")
    if not building:
        raise ValueError("使用短房间号时必须提供楼栋编号")

    building_no = _normalize_building(building)
    floor = room_digits[:-2].zfill(2)
    room_suffix = room_digits[-2:].zfill(2)
    return f"{building_no}{floor}{room_suffix}"


def _value_or_empty(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _first_value(data: Mapping[str, Any], keys: tuple[str, ...]) -> str:
    lowered = {str(key).lower(): value for key, value in data.items()}
    for key in keys:
        if key in data:
            value = _value_or_empty(data[key])
            if value:
                return value
        value = _value_or_empty(lowered.get(key.lower()))
        if value:
            return value
    return ""


def _format_delta(value: float | None, unit: str) -> str:
    if value is None:
        return "暂无昨天查询记录"
    return f"{value}{unit}"


def trim_water_record_time(record_time: str | None) -> str | None:
    if not record_time:
        return None
    return record_time.split("水时间", 1)[0].replace("电时间", "", 1).strip()


def _building_number(building: Mapping[str, Any]) -> str:
    return _first_value(
        building,
        (
            "buildno",
            "BUILDNO",
            "architectureId",
            "ARCHITECTUREID",
            "id",
            "ID",
        ),
    )


def _building_name(building: Mapping[str, Any]) -> str:
    return _first_value(
        building,
        (
            "name",
            "NAME",
            "buildname",
            "BUILDNAME",
            "architectureName",
            "ARCHITECTURENAME",
        ),
    )


def format_credentials_saved(path: Path) -> str:
    return f"登录信息已保存\n保存位置：{path}"


def format_result(result: "Result") -> str:
    return "\n".join(
        [
            f"房间：{result.room}",
            f"本月累计用电量：{result.reading}",
            f"本月累计电费：{result.total}",
            f"余额：{result.balance}",
            f"记录时间：{trim_water_record_time(result.record_time) or '暂无'}",
            f"",
            f"本次用量（较昨天最后一次查询）：{_format_delta(result.delta, '度')}",
            f"本次电费（较昨天最后一次查询）：{_format_delta(result.fee_delta, '元')}",
        ]
    )


def _building_group(name: str) -> str:
    for prefix in ("明理苑", "明志苑", "知行苑", "宁静苑", "兴业苑", "四海苑", "留学生", "南福苑"):
        if name.startswith(prefix):
            return prefix
    return "其他"


def format_buildings(buildings: list[dict[str, Any]]) -> str:
    rows: list[tuple[str, str]] = []
    seen: set[str] = set()
    for building in buildings:
        number = _building_number(building)
        name = _building_name(building)
        if not number and not name:
            continue
        key = f"{number}\0{name}"
        if key in seen:
            continue
        seen.add(key)
        rows.append((number, name))

    lines = [f"楼栋编号列表（共 {len(rows)} 条）"]
    if not rows:
        lines.append("未获取到楼栋信息")
        return "\n".join(lines)

    groups: dict[str, list[tuple[str, str]]] = {}
    for number, name in rows:
        groups.setdefault(_building_group(name), []).append((number, name))

    group_order = ("明理苑", "明志苑", "知行苑", "宁静苑", "兴业苑", "四海苑", "留学生", "南福苑", "其他")
    for group in group_order:
        items = groups.get(group)
        if not items:
            continue
        lines.append(f"---- {group} | {len(items)} 条 ----")
        for number, name in items:
            lines.append(f"{number} | {name}")
    return "\n".join(lines)


@dataclass
class Result:
    allroomno: str
    room: str
    reading: float
    total: float
    balance: float | None
    record_time: str | None
    delta: float | None
    fee_delta: float | None


@dataclass(frozen=True)
class HistoryPaths:
    csv: Path
    json: Path


HISTORY_FIELDS = [
    "queried_at",
    "allroomno",
    "room",
    "reading",
    "total",
    "balance",
    "record_time",
    "delta",
    "fee_delta",
]


def default_history_paths(env: Mapping[str, str] | None = None) -> HistoryPaths:
    state_dir = default_state_dir(env)
    return HistoryPaths(state_dir / "history.csv", state_dir / "history.json")


def history_entry(result: Result, queried_at: datetime | str | None = None) -> dict[str, Any]:
    if queried_at is None:
        queried_at_text = datetime.now().isoformat(timespec="seconds")
    elif isinstance(queried_at, datetime):
        queried_at_text = queried_at.isoformat(timespec="seconds")
    else:
        queried_at_text = queried_at
    return {
        "queried_at": queried_at_text,
        "allroomno": result.allroomno,
        "room": result.room,
        "reading": result.reading,
        "total": result.total,
        "balance": result.balance,
        "record_time": trim_water_record_time(result.record_time) or "",
        "delta": result.delta,
        "fee_delta": result.fee_delta,
    }


def append_history(
    result: Result,
    *,
    csv_path: Path | None = None,
    json_path: Path | None = None,
    queried_at: datetime | str | None = None,
) -> None:
    entry = history_entry(result, queried_at)
    if csv_path:
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        write_header = not csv_path.exists() or csv_path.stat().st_size == 0
        with csv_path.open("a", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=HISTORY_FIELDS)
            if write_header:
                writer.writeheader()
            writer.writerow(entry)
    if json_path:
        json_path.parent.mkdir(parents=True, exist_ok=True)
        data = load_snapshot(json_path)
        history = _snapshot_history(data)
        history.append(entry)
        json_path.write_text(json.dumps({"history": history}, ensure_ascii=False, indent=2), encoding="utf-8")


def run(
    userno: str,
    password: str,
    room: str,
    snapshot_path: Path | None = None,
    *,
    building: str | None = None,
    allroomno: str | None = None,
) -> Result:
    base_url = os.environ.get("CQUPT_BASE_URL", DEFAULT_BASE_URL)
    newid_url = os.environ.get("CQUPT_NEWID_URL", DEFAULT_NEWID_URL)
    allroomno = allroomno or build_allroomno(building, room)
    login_data = login(base_url, newid_url, userno, password)
    room_data = query_room(base_url, login_data, allroomno)
    current = {
        "reading": parse_number(room_data["amount"].split("水量")[0].replace("电量", "")),
        "room": allroomno,
        "fee": parse_number(room_data["totalValue"].replace("水费", "").split("电费")[-1]),
    }
    room_label = room_data.get("roomDetail") or room
    prev = find_yesterday_snapshot(snapshot_path, allroomno) if snapshot_path else None
    delta = snapshot_delta(prev, current) if prev else None
    fee_delta = snapshot_fee_delta(prev, current) if prev else None
    if snapshot_path:
        save_snapshot(snapshot_path, current)
    return Result(
        allroomno=allroomno,
        room=room_label,
        reading=current["reading"],
        total=current["fee"],
        balance=parse_number(room_data["blanceValue"]),
        record_time=room_data.get("recordTime"),
        delta=delta,
        fee_delta=fee_delta,
    )


def main(argv: list[str] | None = None) -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    parser = argparse.ArgumentParser(description="重邮一卡通寝室电费查询工具")
    parser.add_argument("--userno", help="一卡通账号；不填写则读取本地保存的账号")
    parser.add_argument("--password", help="一卡通密码；不填写则读取本地保存的密码")
    parser.add_argument(
        "--save-login",
        action="store_true",
        help="保存账号密码和默认寝室到本地",
    )
    parser.add_argument("--config", type=Path, default=default_config_path(), help="本地账号文件路径")
    parser.add_argument("--building", help="楼栋编号，例如 123 或 1230")
    parser.add_argument("--room", help="房间号，例如 501、1201，或完整房间编号")
    parser.add_argument("--list-buildings", action="store_true", help="登录后列出所有可查询楼栋编号")
    parser.add_argument(
        "--snapshot",
        type=Path,
        help="快照文件路径；默认按房间保存在本地状态目录",
    )
    parser.add_argument(
        "--history-csv",
        type=Path,
        nargs="?",
        const=default_history_paths().csv,
        help="将本次查询结果追加到 CSV 历史文件；不填路径则使用默认位置",
    )
    parser.add_argument(
        "--history-json",
        type=Path,
        nargs="?",
        const=default_history_paths().json,
        help="将本次查询结果追加到 JSON 历史文件；不填路径则使用默认位置",
    )
    args = parser.parse_args(argv)

    try:
        if args.save_login:
            userno = args.userno or input("账号：").strip()
            password = args.password or getpass.getpass("密码：")
            building = args.building or input("默认楼栋号（可先留空，查电费前需要配置）：").strip()
            room = args.room or input("默认房间号（可先留空，查电费前需要配置）：").strip()
            save_credentials(args.config, userno, password, building=building or None, room=room or None)
            print(format_credentials_saved(args.config))
            return
        else:
            userno, password = resolve_credentials(args.userno, args.password, args.config)

        if args.list_buildings:
            base_url = os.environ.get("CQUPT_BASE_URL", DEFAULT_BASE_URL)
            newid_url = os.environ.get("CQUPT_NEWID_URL", DEFAULT_NEWID_URL)
            login_data = login(base_url, newid_url, userno, password)
            print(format_buildings(get_buildings(base_url, login_data)))
            return

        target = resolve_query_target(args.building, args.room, args.config)

        snapshot_path = args.snapshot or default_snapshot_path(target.allroomno)

        result = run(
            userno,
            password,
            target.room,
            snapshot_path,
            building=target.building,
            allroomno=target.allroomno,
        )
        if args.history_csv or args.history_json:
            append_history(result, csv_path=args.history_csv, json_path=args.history_json)
        print(format_result(result))
    except Exception as exc:
        raise SystemExit(format_user_error(exc, context="cli")) from exc


if __name__ == "__main__":
    main()
