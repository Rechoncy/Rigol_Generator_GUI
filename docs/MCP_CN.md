# 用 Codex 控制实验室设备

## 连接设备中心

Windows 安装包、便携 ZIP 和独立 EXE 都内置 Python 和 MCP。使用便携包时，完整解压并双击解压目录内的 `Lab Control Center.exe`。

仓库根目录的同名 EXE 用本机 Python 运行源码。若出现 `No module named 'mcp'`，可从正式发行包启动。需要运行源码时，在最新的 `%LOCALAPPDATA%\RigolGeneratorControl\logs\launcher-*.log` 中查看 `Selected Python`，在项目目录用该解释器执行 `-m pip install -e ".[instrument]"` 后重新打开设备中心。

1. 在实验电脑的设备中心点击「Codex 接入」和「启动本机服务」。每次启动服务时进入只读模式。需要回读或控制输出时，先在设备中心连接目标仪器。
2. 点击「复制 Codex 接入命令」，在新开的终端执行一次。完全退出并重新打开 Codex，让它读取 Windows 当前用户的令牌。
3. 在同一台电脑的 Codex 中说「列出所有 DG4162，显示名称、序列号和 USB 地址」。在设备中心用「接入权限」选择「设备管理」可整理设备登记。选择「实机控制（含设备管理）」后可连接仪器、使用设备面板和启停实验。

```powershell
codex mcp add lab-control --url http://127.0.0.1:18765/mcp --bearer-token-env-var LAB_CONTROL_MCP_TOKEN
```

服务使用本机回环地址。首次启动时令牌写入当前 Windows 用户的环境变量，配置导出包和接入命令中均不含令牌。关闭服务或退出软件后，可在设备中心再次启动服务。更换 Codex 会话后，用 `get_status` 找回当前 MCP 扫描 ID。

## 多台同型号仪器

`list_devices` 可以搜索中文名、英文名、型号、序列号和 USB/VISA 资源地址。离线记录也参与名称匹配。无法从离线记录确定 DG 子型号时，型号搜索会一并列出未识别的 DG 系列候选。检查条目的 `name`、`id`、`resource` 和 `connected`。

例如设备中心有「探测光」和「泵浦光」两台 DG4162，可以说「把泵浦光的 CH2 设为 10 kHz、200 mVpp，回读确认」。每条控制指令需要唯一的完整自定义名称、资源地址或 `id:<设备 ID>`。名称匹配支持中文、英文大小写及全角字符。名称相同时，按清单里的序列号或连接地址选定，再用设备 ID。型号和部分名称只用于搜索。若名称本身就是型号，可显式使用 `name:DG4162`。

## 添加、改名和删除仪器

在实验电脑开启「设备管理」后，可以直接对 Codex 说：

- 「把 NI MAX 中的 Dev3 添加到设备中心，自定义名称叫『实验触发卡』。」添加时提供类型、名称和准确的资源地址。DG4162 使用完整 VISA 地址，可从 NI MAX 或设备中心的搜索结果复制。新记录处于未连接状态。
- 「列出两台 DG4162 的设备 ID 和 USB 序列号，把序列号为我指定值的那台改名为『探测光』。」改名即时显示在设备卡片和已打开的设置窗口，原 ID、连接、参数和任务绑定继续有效。同名设备使用清单里的 ID。
- 「从设备中心移除刚才登记的『实验触发卡』，使用查到的设备 ID。」删除工具按稳定 ID 操作。先停止相关任务、断开仪器并关闭该仪器的设置窗口。删除保留原 ID 下的参数快照、任务及运行日志。重加同一地址会得到新 ID，旧任务需手动重新选择。

| 工具 | 参数 |
| --- | --- |
| `add_device` | `kind`、`name`、`resource`、`request_id`，可选 `connection` 用于显示连接说明 |
| `rename_device` | `device`、`new_name`、`request_id` |
| `edit_device` | `device`、`kind`、`resource`、`connection`、`request_id`。编辑离线且已关闭窗口的登记，保留原 ID |
| `delete_device` | `device_id`（`list_devices` 返回的 ID）、`request_id` |

`kind` 支持 `dg4000`、`siglent_ssg`、`vaunix_lms`、`ni_daq`、`newport_smc100` 和 `generic_scpi`。这四种操作均只写本机登记，通过 `list_devices` 可核对结果。新操作使用新的 `request_id`，同一次请求重试时沿用原 ID 和原参数。

## 查询与下发

| 工具 | 用途 |
| --- | --- |
| `get_guide` | 查看本指南，或通过主题 devices、ssg、newport、triggers、configuration 读取设备、扫描和备份说明 |
| `list_devices`、`get_capabilities` | 识别仪器、支持的通道、参数与单位 |
| `get_status` | 查看接入模式、占用、MCP 扫描与带时间戳的最近回读。cached 表示上次观察，stale 表示连接或任务已变化，unknown 表示缺少记录 |
| `read_output` | 对已连接、空闲的指定通道即时回读。输出关闭时仍可读取配置值 |
| `set_parameters`、`set_output` | 下发参数或开关输出，随后从仪器回读，返回确认状态 |
| `preview_scan`、`start_scan`、`stop_scan` | 预览扫描、启动、按 run_id 停止 |

DG 支持 CH1、CH2 的频率和幅度。峰峰值用 Vpp 或 mVpp，有效值用 Vrms 或 mVrms。使用 dBm 时驱动先核实当前有限负载，确认仪器的原生单位后再写入。鼎阳 SSG 和 Vaunix 使用通道 1、频率和绝对射频功率（dBm）。各型号的可用功能可通过 `get_capabilities` 及当前面板查询。

`set_parameters` 的参数示例：

```json
{"device":"泵浦光","channel":2,"settings":[{"parameter":"frequency","value":10,"unit":"kHz"},{"parameter":"amplitude","value":200,"unit":"mVpp"}],"request_id":"pump-ch2-001"}
```

`confirmation=confirmed` 表示仪器返回的配置与请求一致。仪器返回不同单位、不同值或通信超时时，需要先回读核对。输出端的瞬时电压、功率和调制波形仍需测量设备确认。新的写入使用新的 request_id。同一进程保存最近 256 个已完成请求，重复 ID 和相同参数会复用结果。进程重启后请先核对设备状态。

## 扫描

`preview_scan` 与 `start_scan` 共用 spec。可先用自定义名称预览，再将各轴和 NI 的 device 替换为预览中对应的 `id:<ID>` 启动。运行中的轴绑定已选 ID。以下例子使用「触发卡」的 ctr0/PFI0 上升沿，让「泵浦光」的 CH2 从 10 kHz 起每次增加 1 kHz，共 3 点。

```json
{"axes":[{"device":"泵浦光","channel":2,"parameter":"frequency","unit":"kHz","start":10,"step":1,"count":3}],"mode":"synchronous","ni":{"device":"触发卡","counter":"ctr0","terminal":"PFI0"}}
```

同步扫描中各轴点数相同。笛卡尔扫描使用 `mode="cartesian"`。软件步进在第一个 NI 边沿下发 P0，依次处理累计计数。鼎阳可使用 `ssg_mode="native_external"` 预装原生列表（2–500 点）。单台鼎阳可省略 ni，直接用仪器外触发；跨设备原生联动需将公共触发线分别接到仪器和 NI，全部布防完成后再发送触发。鼎阳真实接收数、积压及当前点显示为 null。

每次可启动一个 MCP 扫描。设备中心与 MCP 共用设备占用，停止确认后释放。远端使用 `stop_scan(run_id)`，本机「Codex 接入」中的「停止当前 MCP 扫描」在切回只读或关闭监听后仍可使用。通信失败时查看状态，用原 run_id 显式重试停止。停止扫描与关闭信号源输出是两个操作。

也可将某个轴的 `start`、`step`、`count` 三项换成 `"values":[10,12,10.5]`，以该轴的单位逐点输出。DG 扫描轴支持频率、峰峰值、相位、PSK 相位、FSK 频率。鼎阳和 Vaunix 支持频率与射频功率。

## 设备面板操作（v0.7.34 起）

| 设备或面板 | Codex 可调用的桌面功能 |
| --- | --- |
| RIGOL DG4000 | 选择通道和波形、输出负载、调制、扫频、脉冲串、触发步进、存储及 SCPI 控制台 |
| 鼎阳 SSG | 射频设置、原生 STEP/LIST 点表、触发和恢复、模拟与脉冲调制、状态与诊断 |
| Vaunix LMS/BLX | 射频、扫频、Chirp、脉冲、适用型号的 BLX 序列、NI 触发步进、状态与存储 |
| Newport SMC100 | 回读角度和状态码、归零、绝对定位、微动、停止、NI 触发的循环旋转和联动采集 |
| NI 采集卡 | 计数器与触发、设置 AI 通道和量程、采样、连续写盘、读数、导出 CSV、查看路由及诊断 |
| 通用 SCPI | 指定设备执行命令或查询，读取返回值和命令日志 |
| 设备中心、跨设备联动、软件更新 | 发现和连接设备、创建虚拟实验室、导出和恢复配置、编辑保存的联动任务及扫描点表、检查与下载更新、安装版空闲升级 |

每个面板报告当前型号、连接、占用和选件条件下实际可用的控件。选择「只读」可查看已打开的当前页、点表、任务状态及已有采样，或直接回读已连接且空闲的仪器。打开窗口、翻页、设置字段、探测和运行任务使用「实机控制」。本机设置的接入权限和令牌始终由实验电脑上的用户管理。

SCPI 控制台支持带参数的查询，例如 `:SOUR1:VOLT? MAX`。鼎阳诊断一次接受一条命令。DG 和通用控制台支持仪器接受的复合命令。v0.7.35 起，通过 `send_scpi` 发送后，用原 `request_id` 调用 `get_panel_request`。即使窗口切页或关闭，也能从同一次设备中心会话的近期回执取回这条命令的结果。

- `scpi.state` 为 `pending` 时继续查询该回执。变为 `completed` 后读取 `scpi.reply`。仪器查询返回原始响应，写命令返回驱动发送结果。实际输出需要用仪器回读确认。
- 长回复按字符分页。将下一次的 `offset` 设为已读字符数，直到累计读满 `scpi.reply_length`。通信失败时，`scpi.state` 为 `error`，原因见 `scpi.error`。写入超时后先核对仪器状态。

| 工具 | 用法 |
| --- | --- |
| `discover_devices`、`set_connection` | 按 kind 搜索资源，按唯一设备名或 ID 连接、断开。通过 `list_devices` 检查结果 |
| `open_control_panel`、`inspect_panel` | 打开或关闭 device、linkage 窗口。查看 device、linkage、center 或 updates 的当前状态。可指定 search、offset、limit |
| `use_panel_control` | 使用本次发现的 ref 点击按钮、设置字段、选择行或编辑单元格。切页后重新读取控件 |
| `read_panel_data`、`read_analog_samples` | 分页读取点表、选中行、诊断日志、可见波形或采集缓存中的多通道电压 |
| `read_motion_state`、`send_scpi` | 查询空闲 Newport 的位置、速度和状态码。通过已连接的 DG、SSG 或通用 SCPI 控制台发送单行命令 |
| `get_panel_request`、`answer_panel_dialog` | 查询执行回执，读取并回应此次操作打开的确认框 |
| `manage_center` | probe_saved、create_virtual_lab、export_configuration、import_configuration。导入导出指定实验电脑上的完整 .json 路径，导入可显式设置 reconnect |

**例如，请 Codex 用指定 NI 采集卡读取电压**

1. 用 `list_devices` 查到目标，确认名称与资源地址，再从 `get_capabilities` 取得 `panel`。以 `{"scope":"device","device":"id:<ID>"}` 为 target，确认已连接，调用 `open_control_panel`。
2. 用 `inspect_panel` 查找「模拟输入」按钮，把返回的 ref 交给 `use_panel_control` 并使用 `operation="click"`。再读取该页，选择通道、量程和采样率，点击「开始采集」。每个动作提供独立的 request_id。
3. 通过 `get_panel_request` 查询动作。queued 表示已排队，dispatching 表示正在执行窗口操作，dispatched 表示窗口已接收，failed 带有错误说明。通过 `inspect_panel` 的 acquisition 或状态文字核对采集是否真的在运行。若出现确认框，先核对原文再用 dialog_ref 和 button_ref 作答。
4. 调用 `read_analog_samples`，可指定 `first=0` 和 `limit=128`。返回通道名、各通道采样值、采样率和绝对序号。续读时传入同一个 acquisition_id 和上一页的 next_index。missed 给出请求区间中已被滚动缓冲淘汰的样本数。停止后可继续读取已保留的数据。导出 CSV 时用 value 指定完整的新文件名。

要看实验员屏幕上的曲线，在 NI「模拟输入」或 Newport「联动连续采集」页通过 `inspect_panel(search="waveform")` 取得波形 ref，再用 `read_panel_data` 读取。每个通道各有一组电压值，顺序与 `channel_names` 相同。`offset=0` 是当前可见窗口最早的点，`first_sample_index` 是返回页首点的绝对序号。`seconds_per_division` 和 `volts_per_division` 表示横纵轴每格标度，后者为 null 时纵轴自动缩放。采集运行时屏幕窗口会向前滚动，连续取数可用上一步的采集 ID 和绝对序号。

在点表中，`operation="select_rows"` 配合空列表可取消选择和当前单元格。删除前可从 `read_panel_data` 的 `selected_rows` 核对所读分页中的选中行，从 `current_cell` 核对当前行列。要查看设备卡片提示的离线原因或仪器身份，用 `inspect_panel` 读取 center，按设备 ID 查 `devices[].detail`。

单选项可传选项文字或索引，带单位的字段传 `{"value":200,"unit":"mVpp"}`。编辑点表用 `operation="cells"`，例如 `[{"row":1,"column":0,"value":"1200000000"}]`。行列从 0 开始。使用 `read_panel_data` 检查修改，再通过面板的应用或布防按钮下发。通过设备窗口或联动窗口启动的任务，在原窗口点击停止并查看结果。遇到超时、断线或下发结果不明时，先查看回执、回读和设备占用。
