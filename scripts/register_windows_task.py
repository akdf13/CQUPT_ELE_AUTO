from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

from cqupt_ele import default_config_path, default_history_paths, default_state_dir


DEFAULT_TASK_NAME = "CQUPT_Ele_Query_Daily"
DEFAULT_TASK_TIME = "23:50"


def project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def validate_daily_time(value: str) -> str:
    parts = value.strip().split(":")
    if len(parts) != 2:
        raise argparse.ArgumentTypeError("时间格式应为 HH:MM，例如 23:50")
    try:
        hour = int(parts[0])
        minute = int(parts[1])
    except ValueError as exc:
        raise argparse.ArgumentTypeError("时间格式应为 HH:MM，例如 23:50") from exc
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise argparse.ArgumentTypeError("时间必须在 00:00 到 23:59 之间")
    return f"{hour:02d}:{minute:02d}"


def _batch_quote(value: str | Path) -> str:
    text = str(value).replace("%", "%%").replace('"', "")
    return f'"{text}"'


def build_runner_script(
    *,
    project_dir: Path,
    uv_path: str,
    config_path: Path,
    history_csv: Path,
    history_json: Path,
    log_path: Path,
) -> str:
    command = [
        _batch_quote(uv_path),
        "--no-progress",
        "--directory",
        _batch_quote(project_dir),
        "run",
        "--no-dev",
        "cqupt-ele",
        "--config",
        _batch_quote(config_path),
        "--history-csv",
        _batch_quote(history_csv),
        "--history-json",
        _batch_quote(history_json),
    ]
    return "\n".join(
        [
            "@echo off",
            "chcp 65001 >nul",
            "setlocal",
            f'echo [%date% %time%] 开始查询 >> {_batch_quote(log_path)}',
            f'{" ".join(command)} >> {_batch_quote(log_path)} 2>>&1',
            'set "exit_code=%errorlevel%"',
            f'if "%exit_code%"=="0" (',
            f'  echo [%date% %time%] 查询完成 >> {_batch_quote(log_path)}',
            ") else (",
            f'  echo [%date% %time%] 查询失败，退出码 %exit_code% >> {_batch_quote(log_path)}',
            ")",
            "exit /b %exit_code%",
            "",
        ]
    )


def build_create_command(*, task_name: str, task_time: str, runner_path: Path) -> list[str]:
    return [
        "schtasks",
        "/Create",
        "/TN",
        task_name,
        "/SC",
        "DAILY",
        "/ST",
        task_time,
        "/TR",
        f'"{runner_path}"',
        "/F",
    ]


def build_delete_command(task_name: str) -> list[str]:
    return ["schtasks", "/Delete", "/TN", task_name, "/F"]


def write_runner(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _print_list(name: str, values: list[str]) -> None:
    print(name)
    print(" ".join(_batch_quote(value) if " " in value else value for value in values))


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    history_defaults = default_history_paths()
    state_dir = default_state_dir()
    parser = argparse.ArgumentParser(description="注册每天自动查询电费的 Windows 定时任务")
    parser.add_argument("--time", type=validate_daily_time, default=DEFAULT_TASK_TIME, help="每天执行时间，格式 HH:MM")
    parser.add_argument("--task-name", default=DEFAULT_TASK_NAME, help="Windows 定时任务名称")
    parser.add_argument("--project-dir", type=Path, default=project_root(), help="本项目目录")
    parser.add_argument("--config", type=Path, default=default_config_path(), help="本地账号配置文件路径")
    parser.add_argument("--history-csv", type=Path, default=history_defaults.csv, help="CSV 历史文件路径")
    parser.add_argument("--history-json", type=Path, default=history_defaults.json, help="JSON 历史文件路径")
    parser.add_argument("--runner", type=Path, default=state_dir / "run_daily_query.cmd", help="生成的任务运行脚本路径")
    parser.add_argument("--log", type=Path, default=state_dir / "daily-task.log", help="定时任务日志路径")
    parser.add_argument("--uv", default=shutil.which("uv") or "uv", help="uv 可执行文件路径")
    parser.add_argument("--run-now", action="store_true", help="注册后立刻运行一次任务")
    parser.add_argument("--delete", action="store_true", help="删除同名定时任务")
    parser.add_argument("--dry-run", action="store_true", help="只打印将要执行的操作，不写文件、不注册任务")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    args = parse_args(argv)
    if os.name != "nt":
        raise SystemExit("这个脚本只用于 Windows 定时任务。")

    if args.delete:
        command = build_delete_command(args.task_name)
        if args.dry_run:
            _print_list("将删除定时任务：", command)
            return
        subprocess.run(command, check=True)
        print(f"已删除定时任务：{args.task_name}")
        return

    runner_content = build_runner_script(
        project_dir=args.project_dir,
        uv_path=args.uv,
        config_path=args.config,
        history_csv=args.history_csv,
        history_json=args.history_json,
        log_path=args.log,
    )
    create_command = build_create_command(task_name=args.task_name, task_time=args.time, runner_path=args.runner)

    if args.dry_run:
        print("将写入运行脚本：")
        print(args.runner)
        print()
        print(runner_content)
        _print_list("将注册定时任务：", create_command)
        return

    write_runner(args.runner, runner_content)
    subprocess.run(create_command, check=True)
    if args.run_now:
        subprocess.run(["schtasks", "/Run", "/TN", args.task_name], check=True)

    print(f"已注册定时任务：{args.task_name}")
    print(f"每天执行时间：{args.time}")
    print(f"运行脚本：{args.runner}")
    print(f"CSV 历史：{args.history_csv}")
    print(f"JSON 历史：{args.history_json}")
    print(f"任务日志：{args.log}")


if __name__ == "__main__":
    main()
