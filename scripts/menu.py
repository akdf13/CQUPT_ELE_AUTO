from __future__ import annotations

import sys
from typing import Callable

from cqupt_ele import default_config_path, format_user_error, main as cli_main, resolve_query_args_for_menu


Ask = Callable[[str], str]
Dispatch = Callable[[list[str]], object]


MENU = """\
重邮一卡通电费查询

1. 查电费
2. 楼栋编号一览
3. 账号配置（账密本地保存）
4. 退出
"""


def _clean_input(value: str) -> str:
    value = value.replace("\ufeff", "").replace("ï»¿", "").strip()
    if value in {"1", "2", "3", "4"}:
        return value
    digits = "".join(ch for ch in value if ch in "1234")
    if len(value) <= 4 and len(digits) == 1:
        return digits
    return value


def run_choice(choice: str, *, ask: Ask = input, dispatch: Dispatch = cli_main) -> bool:
    choice = _clean_input(choice)
    try:
        if choice == "1":
            args = resolve_query_args_for_menu(default_config_path(), ask)
            if args is not None:
                dispatch(args)
            return True

        if choice == "2":
            dispatch(["--list-buildings"])
            return True

        if choice == "3":
            dispatch(["--save-login"])
            return True
    except (SystemExit, RuntimeError, ValueError) as exc:
        print(format_user_error(exc, context="menu"))
        return True

    if choice == "4":
        print("已退出。")
        return False

    print("无效选项，请输入 1、2、3 或 4。")
    return True


def main(*, ask: Ask = input, dispatch: Dispatch = cli_main) -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    while True:
        print(MENU)
        try:
            choice = ask("请选择功能：")
        except (EOFError, KeyboardInterrupt):
            print("已退出。")
            return
        if not run_choice(choice, ask=ask, dispatch=dispatch):
            return
        print()


if __name__ == "__main__":
    main()
