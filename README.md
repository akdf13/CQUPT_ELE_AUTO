# CQUPT_Ele_Query

重邮一卡通寝室电费查询工具。它通过校园接口登录并查询寝室当前累计电量，再用本地快照计算两次查询之间的用电差值。

## 安装

进入本项目目录：

```powershell
cd "你的项目目录\CQUPT_Ele_Query"
uv sync
```

## 账号配置

账号不会写进项目文件。首次使用时保存到本机用户配置目录，同时可以保存默认楼栋和房间号：

```powershell
uv run cqupt-ele --save-login
```

也可以直接传入账号密码：

```powershell
uv run cqupt-ele --save-login --userno 你的学号 --password 你的密码 --building 123 --room 501
```

如果还没有保存账号，查询时会提示上面两条保存命令。

楼栋和房间可以先留空，只保存账号；命令行直接查询前需要配置默认寝室。交互式菜单里选择 `1. 查电费` 时，如果还没有默认楼栋和房间，会临时要求手动输入。

默认保存位置：

- Windows: `%APPDATA%\cqupt-ele\login.json`
- Linux/macOS: `~/.config/cqupt-ele/login.json`

可以用 `--config` 或环境变量 `CQUPT_ELE_CONFIG` 指定其他位置。

## 查询电费

先查看楼栋编号：

```powershell
uv run cqupt-ele --list-buildings
```

楼栋列表会按名称分组显示，例如：

```text
楼栋编号列表（共 48 条）
---- 示例分组 | 2 条 ----
123 | 示例楼栋A
124 | 示例楼栋B
...
```

配置过默认楼栋和房间后，直接运行：

```powershell
uv run cqupt-ele
```

也可以临时指定楼栋和房间。楼栋可以写 `123` 或 `1230`，房间号可以写 `501`：

```powershell
uv run cqupt-ele --building 123 --room 501
```

如果已经知道完整房间编号，也可以直接写：

```powershell
uv run cqupt-ele --room 12300501
```

输出是中文纯文本，例如：

```text
房间：示例楼栋A501
本月累计用电量：328.0
本月累计电费：160.92
余额：-140.62
记录时间：2026/6/26 14:00:00

本次用量（较昨天最后一次查询）：暂无昨天查询记录
本次电费（较昨天最后一次查询）：暂无昨天查询记录
```

## 交互式菜单

不想记命令时，可以直接运行：

```powershell
uv run python main.py
```

也可以使用项目入口：

```powershell
uv run cqupt-ele-menu
```

菜单里可以选择查询电费、列出楼栋编号或配置账号和默认寝室。查询时有默认寝室就直接查；没有默认寝室就临时询问楼栋和房间。手动输入时，如果房间号填完整房间编号，可以不填楼栋号。查询异常时会回到菜单，不会直接退出。

## 快照

默认会按房间保存查询历史，用于计算“较昨天最后一次查询”的差值。

“本次用量”和“本次电费”的含义是：

- 找到昨天最后一次运行本工具保存的记录；
- 用当前本月累计用电量/本月累计电费减去那条记录；
- 如果昨天没有查询记录，就显示“暂无昨天查询记录”。

默认快照位置：

- Windows: `%LOCALAPPDATA%\cqupt-ele\snapshots\<房间编号>.json`
- Linux/macOS: `~/.local/state/cqupt-ele/snapshots/<房间编号>.json`

常用参数：

```powershell
uv run cqupt-ele --building 123 --room 501 --snapshot .\my-snapshot.json
```

## 每天自动查询

Windows 下可以一键注册定时任务，让电脑每天固定时间自动查询一次，并把结果追加到本地历史文件。

默认每天 `23:50` 执行：

```powershell
.\register_daily_task.cmd
```

也可以自定义时间：

```powershell
.\register_daily_task.cmd --time 22:30
```

注册后会生成一个本地运行脚本和日志，默认位置如下：

- 运行脚本：`%LOCALAPPDATA%\cqupt-ele\run_daily_query.cmd`
- 任务日志：`%LOCALAPPDATA%\cqupt-ele\daily-task.log`
- CSV 历史：`%LOCALAPPDATA%\cqupt-ele\history.csv`
- JSON 历史：`%LOCALAPPDATA%\cqupt-ele\history.json`

如果想先看它会做什么，不真正注册：

```powershell
uv run cqupt-ele-register-task --dry-run
```

删除定时任务：

```powershell
uv run cqupt-ele-register-task --delete
```

也可以手动追加一次历史记录：

```powershell
uv run cqupt-ele --history-csv --history-json
```

## 开发检查

```powershell
uv run pytest
```

## 环境变量

- `CQUPT_ELE_CONFIG`: 指定本地账号文件路径
- `CQUPT_ELE_STATE_DIR`: 指定快照目录
- `CQUPT_BASE_URL`: 覆盖接口地址
- `CQUPT_NEWID_URL`: 覆盖 newid 接口地址
- `CQUPT_DEVICE_ID`: 覆盖登录设备 ID
