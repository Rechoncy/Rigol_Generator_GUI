# 用 Codex 控制实验室设备

## 连接设备中心

Windows 安装包、便携 ZIP 和独立 EXE 都内置 Python 和 MCP。使用便携包时，完整解压并双击解压目录内的 `Lab Control Center.exe`。

仓库根目录的同名 EXE 用本机 Python 运行源码。若出现 `No module named 'mcp'`，可从正式发行包启动。需要运行源码时，在最新的 `%LOCALAPPDATA%\RigolGeneratorControl\logs\launcher-*.log` 中查看 `Selected Python`，在项目目录用该解释器执行 `-m pip install -e ".[instrument]"` 后重新打开设备中心。

1. 在实验电脑的设备中心点击「Codex 接入」和「启动本机服务」。每次启动服务时进入只读模式。需要回读或控制输出时，先在设备中心连接目标仪器。
2. 点击「复制 Codex 接入命令」，在新开的终端执行一次。完全退出并重新打开 Codex，让它读取 Windows 当前用户的令牌。
3. 在同一台电脑的 Codex 中说「列出所有 DG4162，显示名称、序列号和 USB 地址」。在设备中心用「接入权限」选择「设备管理」可整理设备登记。选择「实机控制（含设备管理）」还能下发参数、开关输出和启停扫描。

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
| `delete_device` | `device_id`（`list_devices` 返回的 ID）、`request_id` |

`kind` 支持 `dg4000`、`siglent_ssg`、`vaunix_lms`、`ni_daq`、`newport_smc100` 和 `generic_scpi`。三种操作均只写本机登记，通过 `list_devices` 可核对结果。新操作使用新的 `request_id`，同一次请求重试时沿用原 ID 和原参数。

## 查询与下发

| 工具 | 用途 |
| --- | --- |
| `get_guide` | 查看本指南，或通过主题 devices、ssg、newport、triggers 读取随包说明 |
| `list_devices`、`get_capabilities` | 识别仪器、支持的通道、参数与单位 |
| `get_status` | 查看接入模式、占用、MCP 扫描与带时间戳的最近回读。cached 表示上次观察，stale 表示连接或任务已变化，unknown 表示缺少记录 |
| `read_output` | 对已连接、空闲的指定通道即时回读。输出关闭时仍可读取配置值 |
| `set_parameters`、`set_output` | 下发参数或开关输出，随后从仪器回读，返回确认状态 |
| `preview_scan`、`start_scan`、`stop_scan` | 预览扫描、启动、按 run_id 停止 |

DG 支持 CH1、CH2 的频率和峰峰值（Vpp、mVpp）。鼎阳 SSG 和 Vaunix 使用通道 1、频率和绝对射频功率（dBm）。设备中心还会列出 NI、Newport 和通用 SCPI 设备。NI 可用作步进计数器。支持的具体范围见每台仪器的能力和驱动校验。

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
