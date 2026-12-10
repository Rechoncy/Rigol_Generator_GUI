# DG4000 + SIGLENT SSG + Vaunix + Newport + NI 多设备联动控制：开发日志与维护指南

文档版本 1.21

对应软件版本 0.7.35

最后更新于 2026-12-10
适用仓库：`Rigol_Generator_GUI`

## v0.7.35 MCP 面板结果与选行修复

复现、处理方式和回归范围记录在[本版开发记录](#mcp-panel-results-0735)。操作示例收录于 [MCP 使用指南](MCP_CN.md)。

## v0.7.34 MCP 设备面板与采集数据

六类设备的 28 个设置页面、跨设备联动和软件更新复用桌面端的控件、校验、驱动与任务控制器。MCP 在 Qt 线程验证设备 ID、类型、资源地址、控件引用和当前权限。客户端可分页读取点表、诊断文字和 NI 模拟采样。扫描点既可按起点和步长生成，也可显式提供任意点序列。

面板请求先返回回执，等待本次操作的 Qt 确认框时，客户端仍可查询状态并作答。已排队的操作在权限切换后失效。设备接入权限继续由实验电脑本地设置。虚拟设备回归覆盖同型号设备与 CH2 隔离、鼎阳 LIST 和调制、Vaunix Chirp、Newport 定位、NI 计数与采集。冻结自检使用官方 MCP 客户端验证桌面工具的发现、调度和结果读取。

虚拟通用控制台发送 `:SOUR1:VOLT? MAX` 可复现旧版把带参数查询当作写入并显示“已发送”。控制台现在按各 SCPI 命令头判断是否需要读取响应。回归覆盖混合命令、引号和数据块中的分隔符。

## v0.7.33 MCP 设备登记管理

v0.7.32 的 MCP 工具清单只有设备查询和运行控制入口。v0.7.33 增加 `add_device`、`rename_device`、`delete_device`，复用设备中心的记录校验、稳定 ID 和请求去重。GUI 线程在受理时再次核对权限及目标。卡片、设置窗口和联动编辑器同步更新，删除正在编辑的联动轴所选设备后需要重新选择。

新设「设备管理」权限，实机下发仍需选择实机控制。删除离线登记与同一物理资源的连接、探测和扫描互斥，仅在配置写入成功后清理会话缓存。历史任务和参数快照按原 ID 保留。冻结自检通过官方 MCP 客户端在临时目录执行添加、改名、删除和只读拒绝流程。

## v0.7.32 本机 MCP

2026-12-09 修复源码启动器选择 Python 的问题。原启动器遇到第一个能导入 Qt 的解释器就启动，导致已安装多个环境的电脑点击「Codex 接入」时可能报缺少 `mcp`。现在自动选择会试导入实际接入面板，并识别项目内已建立的发行构建环境。用户指定的 Qt 环境和仅具备 Qt 时的手动操作仍可使用。v0.7.32 的 Windows 正式包已内置 MCP。

监听在设备中心显式开启，每次启动都进入只读模式。GUI 线程批准目标设备占用，后台线程使用共享连接和扫描控制器执行 I/O。设备名称在操作入口解析成保存的 ID；已布防的任务继续使用原始设备记录。针对性回归覆盖两台 DG4162 的通道隔离、名称冲突、权限、通信结果未知、NI 首触发 P0 和原生停止。调用示例见[MCP 使用指南](MCP_CN.md)。

## 1. 文档目的

本文面向接手项目的开发者、测试人员和实验室管理员，集中记录系统目标、代码结构、关键设计决策、版本演进、数据格式、测试方法、发布流程和已知限制。当前功能操作见[总使用说明](USER_MANUAL_CN.md)、[鼎阳 SSG 详细使用说明](SIGLENT_SSG_CN.md)、[Newport 操作说明](NEWPORT_ROTATION_CN.md)和[配置备份](CONFIG_BACKUP_CN.md)；鼎阳命令、状态与测试交接见[SSG 开发说明](SIGLENT_SSG_DEVELOPMENT_CN.md)；便携运行、构建和迁移见[发行说明](../release/README.md)及[0.7.0 变更](../release/NOTES-0.7.0.md)；现有 PDF 尚未重建，不能作为新增功能的完整说明。本文重点回答“为什么这样设计、改动应落在哪里、如何验证不会破坏现有联动”。

每次完成可发布功能后，应同步更新本文第 12 节的版本记录、相关设计决策、测试矩阵和已知限制。不要只修改界面而遗漏驱动、虚拟设备、持久化、自动测试或说明书。

## 2. 项目边界

### 2.1 当前目标

- 在一个首页中保存、连接和管理多台 DG4000、鼎阳 SIGLENT SSG、Vaunix LMS/BLX、Newport SMC100CC / PR50CC、NI DAQ 与通用 SCPI 设备。
- 为每台设备打开独立设置窗口，通过连接管理器共享已建立的设备连接。
- 覆盖 DG4000 常用功能，并保留原始 SCPI 控制台作为完整手册命令入口。
- 通过鼎阳自身的 STEP/LIST 和两级触发执行扫描；支持扫描与允许的调制并用，以及 SSG3021X / SSG3032X 脉冲 BUS。
- 使用 NI 硬件累计边沿计数触发 DG4000 参数步进，不使用 NI AO 电压控制信号发生器。
- 支持频率、幅度、相位、PSK 相位和 FSK 频率的单机或跨设备多轴循环扫描。
- 支持 NI 多通道硬件定时模拟输入、实时绘图和连续 CSV/TXT 文本记录。
- 通过 Vaunix Windows SDK 1.15 完整控制 LMS/BLX，并用 NI 累计边沿驱动频率和绝对功率联合扫描。
- 用 NI 外部触发推进 Newport PR50CC 小角度循环扫描，保持首点并在末点下一触发回跳；可在同一任务内记录连续模拟输入。
- 通过版本化配置包迁移设备、参数、保存任务和连接恢复列表，导入不自动开启输出或运动。
- 提供内置 Python/Qt 的 Windows x64 安装程序 EXE、目录 ZIP 和单文件 EXE，目标电脑免 Python 安装；保留原有源码启动器供开发使用。
- 异步检查公开 GitHub 最新正式 Release，发现更高版本时在首页提示并后台下载适用附件，验证大小与 SHA-256 后独立保存；安装版在设备空闲并正常退出后保留数据升级，便携格式手动迁移。API 限流时可尝试受限官方清单；离线继续使用仪器功能。
- 在无硬件、无 PyVISA、无 NI-DAQmx 的环境中提供可重复的虚拟联调路径。

### 2.2 非目标和边界

- 软件命令屏障不等于多台仪器的电气同时更新。微秒级同步需要公共硬件触发和仪器端预装载能力。
- `:OUTP<n>:LOAD` 是外部负载匹配/幅度校准设置，不会把 DG4000 输出级的固有源阻抗物理改成任意数值。
- 独立触发和模拟采集窗口仍互斥；新增 Newport 旋转任务可作为同一个租约所有者，在内部管理同卡 counter 与可选连续 AI，启动时由 DAQmx 验证资源组合。
- 当前跨设备模式不提供事务回滚。后续设备失败时，先前设备可能已经更新。
- 当前软件不以 NI AO 代替 VISA/SCPI 参数下发。

## 3. 运行架构

```text
PyQt6 UI
  ├─ 设备中心 / 单设备窗口 / 跨设备任务窗口
  ├─ DeviceConnectionManager（共享连接与设备租约）
  ├─ 任务控制器（触发、跨设备、旋转扫描、模拟采集）
  ├─ 类型化驱动（DG4000、SIGLENT SSG、Vaunix LMS/BLX、Newport、NI counter、NI analog）
  └─ PyVISA / vnx_fmsynth.dll / pyserial / NI-DAQmx / VirtualLab

Windows 发行：PyInstaller EXE -> 内置 Python/Qt/Python 仪器接口 -> 应用
  ├─ Setup EXE：按当前用户安装，程序与持久化数据分离，升级先备份、卸载旧程序、安装后核对恢复
  ├─ 目录 ZIP：EXE + _internal + docs + licenses，配置在 EXE 旁 data
  └─ 单文件 EXE：运行时解压到临时目录，配置仍在原 EXE 旁 data

Windows 源码：根目录旧 Lab Control Center.exe -> tools/launch_app.py -> 本目录 src

本地数据目录
  ├─ devices.json
  ├─ device_parameters.json
  ├─ step_tasks.json
  ├─ linkage_tasks.json
  ├─ update_settings.json（本机自动检查/下载/安装偏好，不随设备配置包导入导出）
  ├─ updates/v版本号/（已校验的更新附件，安装版可在空闲后自动交接安装）
  ├─ run_logs/*.csv
  └─ 用户指定的模拟输入 CSV/TXT

配置迁移：四个配置文件 + 连接恢复列表 -> 带校验和的 JSON 配置包
旋转任务目录：config.json（含点表）/ rotation.csv / 可选原始 AI CSV
```

UI 线程只负责控件状态和提交后台工作。VISA 写入、NI 计数监视和模拟采集均不能在 UI 线程中执行长时间阻塞操作。所有回调到界面的状态必须通过既有提交/信号路径处理。

## 4. 源码地图

| 文件 | 责任 | 修改注意事项 |
|---|---|---|
| `src/rigol_control/app.py` | CLI、Qt 应用创建、字体和主题启动 | 新增命令行参数时补 smoke test |
| `src/rigol_control/models.py` | 设备类型和不可变设备记录 | 字段变化需考虑旧 JSON 兼容 |
| `src/rigol_control/repository.py` | `devices.json` 与 `device_parameters.json` 读写、唯一性和原子替换 | 新保存跨 SCPI 类型同资源拒绝；旧列表仍可读，保留 schema |
| `src/rigol_control/config_archive.py` | 完整配置包校验、备份、恢复日志与原子替换 | 不迁移采集数据；保留稳定 ID，导入不得启动输出或运动 |
| `src/rigol_control/connections.py` | 共享连接、同资源别名租约、连接/断开保留、虚拟/实机工厂 | 活动占用阻止断开/close_all；连接过渡阻止新任务；SSG 继续遵循其状态证据 |
| `src/rigol_control/services.py` | VISA/NI 资源发现与设备探测 | 未安装厂商驱动时必须返回可解释状态 |
| `src/rigol_control/drivers/scpi.py` | 单 VISA 会话串行化、查询和批量写入 | 不允许多个线程绕过会话锁直接访问同一资源 |
| `src/rigol_control/drivers/visa_resource_manager.py` | 应用内共享 PyVISA 管理器的租用计数和最后释放 | 连接、搜索和探测都必须经此入口；某台清理不能关闭仍有使用者的管理器 |
| `src/rigol_control/drivers/dg4000.py` | DG4000 类型化命令、负载、步进参数命令映射 | 新命令需同时覆盖格式校验和 fake backend 测试 |
| `src/rigol_control/drivers/siglent_ssg.py` | 分型号能力、原生扫描、调制、BUS、回读与虚拟后端 | 普通 3000X 不发 -V 命令；触发不重发、列表全量校验、参数验证后启用 |
| `src/rigol_control/drivers/vaunix_lms.py` | Vaunix SDK 1.15 ctypes 绑定、稳定序列号连接、完整 LMS/BLX 控制和虚拟设备 | DLL 句柄不是稳定身份；频率为 10 Hz 单位；功率编码为 0.25 dB、实际分辨率为 0.5 dB |
| `src/rigol_control/drivers/newport_smc100.py` | SMC100 串口协议、控制器/旋转台身份、状态与运动 | 型号与完整 ID 分离；运动命令不重试，连接不归零或移动 |
| `src/rigol_control/drivers/ni_counter.py` | NI-DAQmx 累计边沿计数 | PFI、计数器和边沿必须来自真实设备能力 |
| `src/rigol_control/drivers/ni_analog.py` | NI 多通道连续采样和数据块模型 | 保持一个任务内通道同步和样本形状一致；Task.close 失败保留原 Task 供重试 |
| `src/rigol_control/units.py` | 单位换算、可编辑点表及 DG 命令的浮点往返格式 | 内部使用 Hz、V、度、秒等基准单位；不以固定有效位数合并不同浮点值 |
| `src/rigol_control/sequence.py` | 首触发 P0 和永久循环索引 | 首点语义属于核心契约，不可改成启动即下发 |
| `src/rigol_control/scan.py` | 扫描轴、同步/笛卡尔联合点生成与校验 | 控制最大联合点数，避免 UI/内存失控 |
| `src/rigol_control/trigger.py` | DG/Vaunix 累计触发监视与有序写入 | 不添加人为最小触发间隔或静默丢弃；快照具有创建次序 |
| `src/rigol_control/controller_lifecycle.py` | 启动取消、线程退出、NI 清理与停止重试 | is_quiescent 同时检查启动/工作线程/计数器；停止超时不得释放租约 |
| `src/rigol_control/linkage.py` | 跨设备点分组、严格顺序屏障、CSV 运行日志 | 先保留设备结果再写日志；日志失败不抹去已完成下发；partial_stopped 不增完成数 |
| `src/rigol_control/rotation_scan.py` | Newport 循环点表、运动/稳定屏障、触发异常停止与可选 AI | 启动保持 P0，首触发 P1；忙时触发和跳增不得补跑 |
| `src/rigol_control/step_tasks.py` | 单机步进任务持久化 | 结构变化需做 schema 兼容 |
| `src/rigol_control/linkage_tasks.py` | 跨设备任务持久化 | 设备引用使用稳定 device ID，不用显示名 |
| `src/rigol_control/analog.py` | 连续文本写入、有限内存缓存、采集控制器 | 成功 flush 后再提交保存计数；错误不掩盖清理状态，静止前保留资源 |
| `src/rigol_control/virtual_lab.py` | 两台虚拟 DG、Vaunix、Newport、NI 触发与四路模拟输入 | 缓存连接/身份使用短锁，避免与管理器锁反向等待；新硬件功能增加虚拟等价路径 |
| `src/rigol_control/ui/main_window.py` | 多设备首页、连接/断开、窗口管理 | 不在卡片组件内创建第二份连接会话 |
| `src/rigol_control/installation.py`、`src/rigol_control/install_update.py` | 安装标记、独立数据目录、运行互斥与退出后的安装交接 | 安装请求固定下载元数据，重新校验；关闭被拒或设备忙时不得卸载/强退 |
| `src/rigol_control/install_data.py` | 升级前完整数据快照、哈希清单和安装后核对恢复 | 备份失败阻止卸载，保留同名冲突，不遍历链接/重解析点 |
| `src/rigol_control/ui/update_panel.py` | 检查/下载/安装偏好、进度、安装请求与重试 | 界面不直接启动安装进程，保留已校验的路径和附件摘要 |
| `src/rigol_control/ui/dialogs.py` | 添加/编辑设备和资源下拉发现 | 保留手工输入作为驱动缺失时的后备路径 |
| `src/rigol_control/ui/device_windows.py` | DG/NI 单设备页面和任务入口 | 文件较大，新增逻辑优先抽到模型/控制器后再接 UI |
| `src/rigol_control/ui/siglent_window.py` | SSG 四页窗口、后台执行、租约与参数保存 | 编辑值与回读分离；重连不重放，底部常驻停止/RF 关闭 |
| `src/rigol_control/ui/vaunix_window.py` | Vaunix 全功能页面、BLX 序列和 NI 频率/功率联动 | 依据连接型号能力禁用不支持操作；页面参数必须自动持久化 |
| `src/rigol_control/ui/newport_window.py` | 旋转台运动、NI 扫描和采集页面 | 参数恢复不运动，运行期间锁定配置并共享设备租约 |
| `src/rigol_control/ui/rotation_table.py` | 只读旋转点表及当前循环状态、高亮 | 当前目标不等于已到达；按完成数标记，避免每次回读重建点表 |
| `src/rigol_control/ui/linkage_window.py` | 跨设备轴编辑、任务保存、运行指标 | 修改轴后必须把旧点表标为过期 |
| `src/rigol_control/ui/waveform.py` | 多通道实时曲线 | 只显示有限窗口，不承担完整数据归档 |
| `tools/capture_manual_screenshots.py` | 无硬件生成说明书截图 | 新增关键页面后更新截图脚本和 Markdown 标记 |
| `tools/build_user_manual.py` | Markdown 到 PDF 的受控排版 | 重新发布 PDF 前重建并目视检查；保留旧 PDF 时注明覆盖范围 |
| `tools/windows_launcher.cs`、`tools/launch_app.py` | Windows 运行时发现、项目定位、启动与错误日志 | 不写死开发机路径，启动必须使用 EXE 同目录源码 |
| `tools/create_shortcut.ps1`、`tools/windows_shortcut.cs` | 生成指向同目录启动器的相对快捷方式 | `.lnk` 不纳入 Git；下载后用 `create_shortcut.cmd` 生成 |
| `tools/build_windows_launcher.ps1`、`tools/build_app_icon.py` | 重建源码启动器和图标资源 | 不得将旧小型启动器视为内置 Python 的发行包 |
| `tools/build_release.ps1`、`tools/build_release.py` | 独立构建环境、PyInstaller 目录/单文件产物、许可材料、清单及校验和 | 目标 Windows x64；完整复制运行时，不能依赖开发机 Python |
| `src/rigol_control/runtime.py`、`tools/frozen_entry.py` | 编译/源码运行路径、可写目录检查、独立运行时自检与启动错误日志 | 不把单文件临时资源目录用于保存用户配置；自检仅使用虚拟设备 |
| `tools/lab_control.spec`、`release/requirements-build.txt`、`.github/workflows/release.yml` | 固定依赖、打包资源与动态后端、自动构建和标签发布 | 三种产物共用应用载荷；更新版本后重新检查许可材料与发行清单 |
| `tools/build_installer.py`、`release/installer.iss` | Inno Setup 安装、旧安装版卸载、独立数据恢复与卸载保留 | 测试使用隔离 AppId 和临时目录，禁止覆盖真实安装或用户数据 |
| `release/README.md`、`release/NOTES-0.7.0.md` | 便携运行、数据迁移、硬件依赖和版本交付说明 | 构建验证与实机验收分别记录 |

## 5. 关键运行流程

### 5.1 设备连接与共享

1. 首页从 `DeviceRepository` 读取设备记录。
2. `DeviceConnectionManager.connect()` 按设备类型选择 PyVISA、Vaunix DLL、Newport 串口、NI 探测或虚拟实验室。
3. SCPI 会话以 device ID 缓存，首页和设置窗口通过同一 manager 获取同一会话。
4. 关闭设置窗口不自动断开设备；显式断开或应用退出才释放会话。
5. 设备被任务租约占用时禁止断开或被另一个任务复用；DG/SSG/通用 SCPI 同一规范化地址共用占用身份，别名不能绕过。
6. connect/disconnect 通过资源过渡保留覆盖慢 I/O，期间禁止同资源新连接、手动访问或任务获取。close_all 先拒绝活动占用/过渡，再整体清理，防止检查后资源被复用。
7. 首页编辑/删除只有在原设置窗口同意 close 后才继续；拒绝关闭时保留窗口、记录和任务跟踪。

### 5.2 DG4000 / Vaunix 单设备触发步进

```text
NI 硬件累计计数 -> monitor thread 更新 received_count
                     |
                     v
writer thread 在 applied_count < received_count 时逐个补发
                     |
                     v
触发 1 -> P0，触发 2 -> P1，...，末点后回到 P0
```

监视周期仅决定软件多久读取一次累计计数，不是去抖间隔，也不是触发死区。若两次读取之间发生多个边沿，计数会跳增，写入线程按序补齐每个触发。`backlog = received_count - applied_count`。当 VISA 下发比触发慢时允许积压；积压不改变次序，但物理生效时间会滞后。

### 5.3 跨设备联动

每个扫描目标使用 `设备 ID + 通道 + 参数` 唯一标识。联合点先按设备分组，再按设备首次出现在扫描轴中的顺序串行下发。每台设备内部使用一个受锁 SCPI 批次；只有本联合点的所有设备成功后才增加 `applied_count`。先提交实际 device_results/完成数，再写 CSV；日志失败停止后续点，保留本点真实结果及原设备错误，不能让磁盘失败把已经执行的点变成未执行。

当前 `STRICT_SERIAL` 模式重视确定性和可追踪性，不宣称电气同步。运行日志记录触发号、点号、开始/结束 UTC、总耗时、跨设备完成偏差、每设备结果和错误。

### 5.4 NI 多通道连续模拟输入

1. 连接后枚举真实 `ai` 通道，界面用带复选框的下拉列表多选。
2. 所有勾选通道加入同一个 NI-DAQmx 连续任务，共享硬件采样时钟。
3. 读取线程每获得一个 `AnalogInputBlock`，先校验通道、采样率和连续样本序号。
4. 启用连续记录时，数据块立即追加到 CSV/TXT 并在每块后刷新；只有 flush 成功后才增加 saved_samples 和提交下一预期样本号。已接收总数和成功保存数分开保留，写盘失败不自动重放。
5. 绘图和统计只保留用户指定的有限样本窗口；旧显示点可丢弃，磁盘文件不截断。
6. 读取、写入或刷新异常必须发布 ERROR，即使随后的关闭再次失败也不能丢失原始错误。文件 close 即使 flush 失败也尝试底层 close；未确认关闭的句柄保留供显式重试。
7. 停止在后台执行。只有启动、读取与清理结束且 NI/文件资源均确认释放，is_quiescent 才为真；停止超时或清理失败保留控制器和租约、阻止 start/clear。后续显式 stop 可重试，不把线程 join 超时视为 STOPPED。
8. 快照区分 ERROR/STOPPING 下的 cleanup_pending，并按 revision 创建次序交给 UI；迟到更新不能倒退保存计数或覆盖停止错误。正常 RUNNING 不因持有资源显示清理待完成。

### 5.5 Vaunix LMS/BLX 与 NI 联动

1. `locate_vaunix_dll()` 依次检查 `VAUNIX_LMS_DLL`、项目目录、驱动目录和本地 `lms-sdk-*` x64 路径。
2. `VaunixLmsApi.enumerate_devices()` 返回临时 SDK 句柄、型号、序列号和状态；持久化资源只使用 `VAUNIX::LMS::<serial>`。
3. 连接时重新枚举并按序列号匹配，初始化后读取频率/功率范围、快速脉冲、Chirp、BLX 能力和 SDK 版本。
4. 普通控制经类型化方法下发；频率从 Hz 编码为 10 Hz 无符号单位。绝对功率先校验为 0.5 dB 网格，再按 DLL 的 0.25 dB 编码转换为有符号整数。
5. NI 联动复用 `TriggerStepController` 的累计计数、首触发 P0 和有序积压契约；在 Vaunix 驱动内把频率轴映射为 `SetFrequencyEx`，功率轴映射为绝对 `SetPowerLevel`。
6. 启动时原子租用 Vaunix 与 NI；启动、工作线程和 NI 清理确认结束后才释放。停止超时/清理失败保留原控制器及租约，重试停止完成清理。设备端 BLX 序列与软件 NI 逐点联动不得同时运行。

### 5.6 Newport 旋转扫描与可选采集

1. 启动要求 READY；默认读取当前位置为 P0，也可指定初始角度。指定模式需先显式移动到 P0，启动时复核容差与连续稳定；开始扫描不自动归零或移动到其他起点。
2. 首个 NI 边沿移动到 P1，后续边沿依次推进；到达末点后保持，下一边沿绝对定位回 P0，继续循环。
3. READY、位置回读容差和连续稳定时间共同确定到位。运动或稳定期间触发、计数跳增/回退、超时及设备故障会停止任务，不按 DG/Vaunix 的积压规则补跑。
4. 同一任务租用 Newport 与 NI，在内部管理 counter 与可选连续 AI。原始采集数据独立写盘；阶段日志时间为主机观测时间，不能视为逐样本的硬件角度标签。

### 5.7 配置迁移与启动器更新

导出前读取已打开窗口的最新参数；导入先校验版本、校验和、设备与任务引用，再备份并替换四个配置文件。导入恢复连接时不应用参数或启动任务；运行中的任务和后台硬件操作会阻止导入。重启时先恢复未完成的导入事务，再初始化仓库。

迁移时保留整个项目文件夹，并在目标电脑安装运行依赖；旧快捷方式通过 `create_shortcut.cmd` 重建。EXE 直接启动同目录源码，后续 Python 驱动修复同步源码并完全重启即可生效；修改 C# 启动器后才需重编 EXE。

### 5.8 鼎阳原生扫描、调制与 BUS

1. 连接读取身份和实际状态，不应用保存参数、不打开 RF。
2. 扫描 OFF 时配置调制，再准备 STEP/LIST；检查型号、有效点、闭环/IQ 条件，上传并回读参数和完整列表。
3. 启用时再次准备并核对；由仪器处理扫描触发和点触发。单次模式额外执行一次，软件不依赖 NI 逐点下发。
4. 脉冲 BUS 配置先关闭 PULM，验证 BUS 被接受后再启用；触发按钮重新检查实际源/模式/PULM/MOD，仅发一次全局 `*TRG`。
5. 停止扫描与 RF 关闭独立。通信失败置 unknown，已知型号保留租约；重连查询并确认 OFF 后释放。
6. 参数、列表和 BUS 选择随原有设备参数及归档保存，恢复只改变 UI。

完整命令、状态和错误处理见[SSG 开发说明](SIGLENT_SSG_DEVELOPMENT_CN.md)。

## 6. 设计决策记录

### ADR-001：NI 只提供触发和采集，不用 AO 控制 DG4000

状态：已采纳。DG4000 参数必须经 VISA/SCPI 下发。原因是 AO 电压不能完整表达 DG4000 的频率、调制和系统功能，也会引入额外标定关系。

### ADR-002：采用硬件累计计数而非软件边沿事件队列

状态：已采纳。累计计数能保留两次软件读取之间发生的多个边沿。若计数回退，控制器进入错误状态，因为无法再证明触发序号连续。

### ADR-003：不设置软件最小触发间隔

状态：已采纳。系统不主动节流或合并边沿，超出 DG4000 SCPI 吞吐的触发形成可观测积压。实验设计者应根据可接受延迟控制触发速率。

### ADR-004：DG4000 / Vaunix 第一个触发才应用 P0

状态：已采纳，适用于 DG4000 / Vaunix。任务启动仅准备计数器和线程，不预先写入起始点。第一个有效边沿写 P0，随后逐点推进并永久循环。Newport 使用 ADR-015 的保持首点语义。

### ADR-005：跨设备采用点级完成屏障

状态：已采纳。一个点的所有设备成功才提交完成计数。当前实现严格串行，以获得稳定顺序和清晰故障证据。

### ADR-006：磁盘完整流与绘图缓存分离

状态：已采纳。连续 CSV/TXT 是完整实验记录，有限内存只服务实时显示。达到内存上限不允许停止文件写入或改写样本序号。

### ADR-007：设备资源使用显式租约

状态：已采纳。单设备触发、跨设备任务、NI 独立计数和 NI 模拟采集不能静默争抢同一资源。启动应原子获取所需设备，停止/异常路径只有在后台操作和资源清理确认结束后才释放。DG/Vaunix 步进与跨设备任务使用 is_quiescent 检查启动、监视、写入及 NI 清理；超时或关闭失败保留控制器与租约，允许重试，不能只按 ERROR/STOPPED 文字释放。

### ADR-008：模拟输入端口采用复选下拉框

状态：已采纳。它在有限空间中支持逐路选择、全选、清空和摘要，同时保证所有通道进入同一硬件定时任务。

### ADR-009：负载阻抗放在“存储与系统”，默认 50 Ω

状态：已采纳，自 0.5.4 起生效。CH1/CH2 界面和虚拟设备默认均为 50 Ω。负载使用独立的 `:OUTP<n>:LOAD` 操作，支持逐通道或同时应用；“通道与波形”批次不再包含 LOAD，避免修改频率、幅度或波形时意外覆盖已经确认的负载。旧的 `configure_channel()` 保留兼容，新的 UI 使用 `configure_waveform_output()`。

### ADR-010：总览状态必须来自共享连接和设备状态，不使用创建时静态文本

状态：已采纳。设备总览保存所有指标标签引用，并由共享 `DeviceConnectionManager` 的状态转换更新。DG4000 连接后异步查询 `:OUTP1?` 和 `:OUTP2?`；界面下发输出命令成功后立即更新对应通道。连接、断开、设备增删和 NI 列表变化会同步到已经打开的设置窗口。读取失败时通道显示“未知”，不得继续显示可能过期的“关闭”。

### ADR-011：设备参数按稳定设备 ID 自动保存，恢复时不自动下发

状态：已采纳。每个设备窗口以 500 ms 周期比较当前参数快照，仅在变化时原子写入 `device_parameters.json`，关闭窗口前再次强制保存。通用控件保存基准数值、显示单位、下拉选择、多选通道、开关和文本；DG 单设备触发扫描额外保存动态扫描轴、顺序及手工点表。重新打开窗口时先恢复界面，再允许用户主动应用或启动任务；恢复过程绝不自动发送 SCPI、启动 NI 任务或改变实体输出。设备删除时同时删除对应参数快照，避免孤立配置误用。

### ADR-012：Vaunix 使用序列号作为资源身份，SDK 句柄只在连接期使用

状态：已采纳，自 0.6.0 起生效。Vaunix `DEVID` 由 DLL 枚举产生，其顺序可能随 USB 插拔变化，不能写入 `devices.json`。资源统一编码为 `VAUNIX::LMS::<serial>`；每次连接重新枚举并按序列号匹配。这样设备参数、窗口和任务租约始终绑定同一台物理设备。

### ADR-013：Vaunix 型号能力来自运行时查询，不以型号字符串硬编码

状态：已采纳。连接后读取频率/功率范围、快速脉冲和 Chirp 能力；BLX 序列能力只由 BLX 系列身份启用。UI 首次显示宽范围编辑器，连接后收紧量程并禁用不支持按钮，驱动层继续做最终校验。虚拟设备选择全功能 BLX-403，用于覆盖所有页面，而非冒充任意实机型号。

### ADR-014：DG4000 频率上限由型号与已知波形决定

状态：已采纳，自 2026-08-15 起生效。未连接状态使用全系列最高 200 MHz，确保 DG4202 保存值和预配置不会被原先固定的 160 MHz 截断；连接后从身份字符串提取型号并套用 DG4062=60 MHz、DG4102=100 MHz、DG4162=160 MHz、DG4202=200 MHz。同一能力对象同时约束 CH1/CH2 基本频率、FSK 跳跃频率、原生扫频起止值、单机触发点和跨设备联合点。UI 范围用于即时反馈，驱动层校验是最终类型化命令边界；原始 SCPI 控制台仍不解析命令，以保留型号/固件特有功能。未知型号暂用家族最高值并在界面说明，不能冒充已经识别。

0.7.15 在上述型号总上限基础上，按官方表增加 SIN/SQU/RAMP/PULS/USER 各波形上限，周期频率下限为 1 μHz；不将 NOIS 带宽当作 FREQ 设置范围。基本波检查明确选择的波形；触发任务每次布防在一次耦合查询后读取两个通道的 FUNC?，写入器按快照校验输出频率，无逐点查询。外部修改波形或耦合后必须停止并重新核对/布防。完整表格与来源见[专项说明](DG4000_TRIGGER_AUDIT_CN.md#82-型号波形与布防快照)。

### ADR-015：Newport 保持首点，机械忙时触发明确停止

状态：已采纳。支持当前位置或指定初始角度作为 P0，首边沿移动到 P1，末点下一边沿回到 P0；每次运动后必须满足到位与稳定条件才能接受下一边沿。指定起点时先显式定位，扫描启动只做位置与稳定检查。用户目标触发为 3 Hz、3.3 V，步长绝对值小于 1°，但这些输入不保证实机能在每个周期内完成运动；遇到忙时边沿或累计跳增时停止并记录原因，不补跑积压。该约定是 ADR-002/003 的旋转任务专用处理，DG/Vaunix 行为保持不变。

### ADR-016：控制器版本、旋转台型号和完整标识分别保留

状态：已采纳。VE 用于控制器版本识别，兼容现场 `SMC_CC - Controller-driver version 3.1.2`；ID? 首个下划线前的型号段需匹配 PR50CC。`stage_identifier` 保留包括 PN/UD 的完整标识用于显示和记录，避免将 `PR50CC_PN:B2210116_UD:01/10/2021` 误判为其他型号。错误控制器和相似但不同的型号仍拒绝连接。

### ADR-017：鼎阳使用原生扫描及独立的两级触发

状态：已采纳。用户明确仪器具有触发步进能力，故预装 STEP/LIST 并使用扫描/点触发，不复用 NI 累计计数与软件积压。扫描配置不自动关闭调制；组合按型号与功能条件校验。扫描开关和当前点不足以证明单次完成。

### ADR-018：脉冲 BUS 按型号开放，先回读后启用

状态：已采纳。官方 3000X 用户手册确认 BUS，补齐原软件缺项；普通 6000A 仍保持未开放。BUS 配置回读失败不退回 AUTO，触发前检查仪器实际设置。`*TRG` 为全局事件，不声称只触发脉冲，且失败不自动重发。

### ADR-019：SSG 未知状态不作为停止

状态：已采纳。已知型号通信失效时关闭会话以隔离旧回复，并保留扫描占用；重连不重放输出或启动。确认扫描 OFF 后释放租约。停止与 RF 关闭可排队，但不能打断正在执行的通信。

### ADR-020：运行时随发行产物携带，构建环境与目标电脑分离

Windows 发布使用 PyInstaller，提供目录 ZIP 与单文件 EXE，内置固定 Python、Qt 和 Python 仪器接口。构建机通过专用 `build/release-venv/` 准备依赖；用户机器启动时无需下载 Python 或创建 venv。VISA、NI-DAQmx、USB 串口等系统驱动仍独立安装。目录包必须整体复制；单文件解压到临时目录不改变持久化位置。

### ADR-021：编译版默认保存到 EXE 旁，迁移路径显式可控

编译版默认 `data/` 位于实际启动的 EXE 同目录，而不是 PyInstaller 临时资源目录或当前工作目录。优先级为 `--data-dir`、`RIGOL_GUI_DATA_DIR`、默认目录；源码默认继续使用 AppData。不会自动合并旧 AppData 数据，迁移通过现有配置导入导出或关闭程序后复制数据完成，避免意外覆盖实验配置。

### ADR-022：占用按资源身份保护，连接过渡也占用资源

DG、SSG、通用 SCPI 的同一规范化地址共享资源键，记录 ID/显示名称/类型不构成绕过租约的隔离。旧配置可读但相同资源记录不能同时连接；新保存直接拒绝跨类型重复。连接/断开保留覆盖 I/O 执行窗口，获取任务与手动操作检查此状态；close_all 不强制关闭仍有活动租约或过渡的资源。该身份规则不自动合并同一仪器不同物理接口的地址。

### ADR-023：设备执行结果先于日志持久化

主机设备调用已返回这一事实不会因 CSV 写入失败而撤销。Linkage 先提交 device_results；全成功才增加 applied_count，再尝试写日志。日志失败停止后续点、报告落盘失败并保留原设备错误，不能重放本点。CSV 在失败点可能缺行，界面执行状态与持久化成功是两个不同事实。

## 7. DG4000 命令约定

### 7.1 DG4000 SCPI

| 功能 | 命令模板 | 备注 |
|---|---|---|
| 函数 | `:SOUR<n>:FUNC <func>` | SIN/SQU/RAMP/PULS/NOIS/USER |
| 频率 | `:SOUR<n>:FREQ <Hz>` | 内部基准单位为 Hz |
| 幅度 | `:SOUR<n>:VOLT <Vpp>VPP` | 明确携带单位，不依赖当前 VRMS/dBm 显示单位 |
| 偏置 | `:SOUR<n>:VOLT:OFFS <V>` | 核对幅度与偏置组合限制 |
| 相位 | `:SOUR<n>:PHAS <deg>` | 0–360°，含端点 |
| 输出 | `:OUTP<n> ON/OFF` | 上电前进行安全检查 |
| 负载 | `:OUTP<n>:LOAD <1..10000\|INFINITY>` | 0.5.4 起独立显式下发，默认 50 Ω |
| PSK 相位 | `:SOUR<n>:MOD:PSK:PHAS <deg>` | 0–360°；开始步进前先正确配置 PSK |
| FSK 跳频 | `:SOUR<n>:MOD:FSK:FREQ <Hz>` | 开始步进前先正确配置 FSK |

所有数值先由 `units.py` 转为基准单位。DG 类型化数值使用浮点往返格式；基本幅度、幅度步进和 ASK 均显式携带 VPP，原始 SCPI 仍按原文发送。类型化 API 只覆盖高频操作；原始 `write()` 和 `query()` 必须保持可用，以覆盖编程手册中型号/固件特有的全部命令。

### 7.2 Vaunix Windows SDK 约定

| 功能 | SDK 调用 | 内部/界面单位 |
|---|---|---|
| 当前频率 | `fnLMS_SetFrequencyEx` / `GetFrequencyEx` | DLL 为 10 Hz；内部 Hz，界面 Hz/kHz/MHz/GHz |
| 绝对功率 | `fnLMS_SetPowerLevel` / `GetAbsPowerLevel` | DLL 编码为 0.25 dB；仪器分辨率和界面步长为 0.5 dB |
| RF 与参考 | `SetRFOn` / `SetUseInternalRef` | 布尔状态 |
| 扫频 | Start/End/Step、SweepTime 或 Dwell/Idle、Direction/Mode/Type/Trigger/Start | LMS 使用总时间，BLX 使用驻留/空闲 |
| 脉冲 | `SetFastPulsedOutput` / `SetUseExternalPulseMod` | 秒；内部选件按能力启用，外部输入独立尝试并保留 DLL 错误 |
| Chirp | Mode/Length/Repeat/ExternalTrigger | 秒；受型号能力限制 |
| BLX 序列 | Element/Start/Count/Dwell/Idle/StartSequence | 最多 50 项，可独立控制频率/功率 |
| 状态与保存 | `GetDeviceStatus` / `SaveSettings` | 保存写设备非易失存储，需用户确认 |

SDK 返回状态必须统一经过 `_check_set_status()`；读取型函数不能把合法的负功率值误判为错误。功率换算保留 `dBm / 0.25 dB` 的 API 编码，但 `_power_units()` 必须先拒绝非 0.5 dB 网格，不能把可编码值误认为硬件可实现值。版本号按 `0xMMmm` 打包，SDK 1.15 表示为 `0x010F`，显示时必须解码为 `1.15`。

Vaunix 任务 prepare_trigger 绑定连接代次；真实及虚拟路径采用相同整点校验，空点、CH2 或非法参数在任一设置前拒绝。触发点 setter 使用 retry_transient=False；StartSweep(True)、非 STOP 的 StartSequence 与 SaveSettings 也禁止自动重试，普通幂等 setter/读取和 STOP 保留原有短暂 USB 重试。SDK 串行锁继续覆盖设备操作，is_connected/身份等缓存由短 status 锁读取，避免主线程为缓存状态等待长期 SDK I/O。

0.7.15 将射频输出、扫频和完整序列的输入校验扩展到首次 SDK 设置之前：所有频率/功率编码、时间、序列索引及量化后的方向/步长先通过检查。真实与虚拟实现一致，输入错误不得留下前半批设置；通信失败仍可能发生在部分设置已接受之后，不承诺回滚。

## 8. 持久化和输出文件

编译发行版默认数据目录为实际 EXE 旁的 `data/`；源码运行默认仍为 `%APPDATA%\RigolGeneratorControl`。两者都可由 `--data-dir` 或 `RIGOL_GUI_DATA_DIR` 覆盖，命令行优先。编译版不自动迁移旧 AppData；配置迁移和采集文件迁移分别处理。单文件 EXE 的临时解压目录只存运行时，不用于持久化用户数据。

| 文件 | 版本/格式 | 用途 |
|---|---|---|
| `devices.json` | schema 1 | 设备 ID、类型、名称、资源、连接方式和时间戳 |
| `device_parameters.json` | schema 1 | 按设备 ID 保存全部可编辑控件、单位、通道选择、动态扫描轴和手工点表 |
| `step_tasks.json` | schema 1 | 单设备触发配置、扫描轴和显式点表 |
| `linkage_tasks.json` | schema 1 | NI 触发源、跨设备扫描轴、模式、设备顺序和点表 |
| `run_logs/*.csv` | CSV | 每个跨设备触发的点级和设备级执行证据 |
| 用户选择的 `.csv`/`.txt` | Continuous Analog Input CSV v2 | 完整连续样本、时间和各通道电压 |
| 用户导出的配置包 `.json` | `rigol-control-configuration` schema 1 | 四个配置文件、连接恢复列表及 SHA-256 校验 |
| `.config-import-pending.json` | 导入恢复日志 | 导入被中断后恢复旧配置；由程序管理 |
| 旋转任务 `config.json` / `rotation.csv` | JSON / CSV | 点表、完整设备身份、阶段、触发和完成记录；可附原始 AI CSV |

JSON 保存采用临时文件写入后替换，避免正常保存中途留下半文件。新增必填字段时不要直接破坏旧文件；应提升 `SCHEMA_VERSION`、实现明确迁移或给出可操作错误。

连续模拟输入文件使用 UTF-8 BOM，前五行包含格式、创建时间、采样率、首样本序号和连续记录标记，第六行为 `sample_index, elapsed_s, <channel...>`。通道顺序必须与任务创建顺序一致。

## 9. 开发环境和常用命令

```powershell
# 基础开发安装
python -m pip install -e .

# 实机依赖
python -m pip install -e ".[instrument]"

# 从源码运行
$env:PYTHONPATH = "src"
python -m rigol_control --data-dir .\runtime-data

# 无界面冒烟
$env:QT_QPA_PLATFORM = "offscreen"
python -m rigol_control --smoke-test --data-dir .\runtime-data\smoke

# 全量测试
python -m unittest discover -s tests -v

# 生成说明书截图和 PDF
python tools\capture_manual_screenshots.py
python tools\build_user_manual.py
```

Windows 源码也可运行 `run_app.cmd`。便携构建入口为 `powershell -NoProfile -ExecutionPolicy Bypass -File .\tools\build_release.ps1`，完整构建和产物说明见[发行文档](../release/README.md#7-开发者构建)。测试必须使用临时数据目录，不要读写用户真实的 AppData 或便携版 `data/`。

## 10. 自动测试策略

| 层级 | 重点 | 主要文件 |
|---|---|---|
| 纯模型 | 单位换算、扫描点、首触发循环、任务序列化 | `test_scan.py`、`test_sequence.py`、`test_step_tasks.py` |
| 驱动 | SCPI 命令、型号范围、NI 配置、Vaunix 能力和失效连接、Newport 现场回包 | `test_hardware_core.py`、`test_vaunix.py`、`test_vaunix_recovery.py`、`test_newport.py` |
| 控制器 | DG/Vaunix 有序积压、Newport 回跳/忙时停止、连续文本和缓存丢弃 | `test_analog.py`、`test_linkage.py`、`test_newport.py` |
| 基础设施 | 资源发现、连接共享、设备租约、原子仓库 | `test_discovery.py`、`test_connections.py`、`test_repository.py` |
| VISA 生命周期 | 双连接隔离、发现/探测/初始化失败清理、最后释放与并发 | `test_visa_manager_lifetime.py`；冻结自检 `visa_session_lifetime` |
| 虚拟实验室 | DG/Vaunix/Newport 状态、触发、四通道采集、默认 50 Ω | `test_virtual_lab.py`、`test_vaunix.py`、`test_newport.py` |
| UI 端到端 | 六台虚拟设备、动态范围、DG/Vaunix 联动、Newport 身份与运动状态 | `test_ui_smoke.py`、`test_newport_ui.py` |
| 鼎阳 SSG | 原生扫描、两级触发、型号约束、脉冲 BUS、配置保存、失联租约 | `test_siglent_ssg.py`、`test_ssg3021x_compatibility.py`、`test_siglent_ui.py` |
| 信号源只读回读 | 类型化查询/Getter、原生单位、整组失效、UI 后台响应、连接代次与任务期间访问 | `test_dg_readback.py`、`test_dg_readback_ui.py`、`test_siglent_readback.py`、`test_vaunix_readback.py` |
| 旋转点表 | 未知起点、负步长、回跳/停止状态、10000 点刷新 | `test_rotation_table.py` |
| 配置迁移 | 往返、备份、损坏包、写入失败/中断恢复、连接恢复和运行互斥 | `test_config_archive.py`、`test_config_archive_ui.py` |
| Windows 源码入口 | 目录迁移、特殊字符路径、解释器回退、失败日志 | `test_windows_launcher.py` |
| 便携发行 | 冻结路径、数据目录优先级、权限错误、厂商 DLL 定位、打包文件选择 | `test_runtime.py`、`test_release_build.py` |
| 联网更新 | 正式版本比较、受限异步请求、API 限流/官方清单、退避/缓存、附件 URL/大小/SHA-256 校验、进度、取消、重试、偏好及窗口关闭 | 更新检查、下载服务及更新区 UI 回归；默认测试不访问真实 GitHub，实网诊断单独记录 |
| 安装与保留数据升级 | 安装标记/目录、已校验安装请求、任务忙时等待、退出交接、数据备份/恢复、同名冲突和卸载保留 | `test_installer_update_ui.py`、`test_install_update.py`、`test_installation_controller.py`、`test_install_data.py`、`test_installer_build.py`，实际 Setup 在隔离标识/临时路径验收 |
| 编译产物自检 | 依赖来自包内、Qt 插件/图标、六台虚拟设备和窗口、普通 GUI 启动 | `tools/frozen_entry.py`、`tools/build_release.py` |

当前新增回归重点为共享 VISA 管理器的双连接隔离、搜索/探测与打开失败的清理、最后释放、重复清理及并发边界，冻结入口另以模拟资源检查八项生命周期标志。保留原有更新检查、下载与安装、Newport 恢复、DG/SSG/Vaunix 回读、NI 清理、CH2 隔离和任务租约回归。历史版本结果保留在第 12 节，不作为本版全量或冻结产物检查结果。本轮实际验证见[0.7.30 记录](../release/NOTES-0.7.30.md)，未进行十几天实机连续运行验收。

关键回归契约：

- SSG 准备扫描保持 OFF、不改变 RF/MOD；列表完整回读后才能启用。
- SSG3021X 不收到 -V 专用命令；BUS 被拒绝或忽略时不启用脉冲、不回退 AUTO、不发送触发。
- SSG 触发失败不重发；已知型号状态未知时保留占用，重连后确认停止再释放。
- DG/SSG/Vaunix 专用回读不调用设置、不覆盖编辑，不轮询或按点查询；坏回复整组失效，连接更换后拒绝迟到快照，慢会话不阻塞 Qt 主线程。普通手动写入继续受运行租约保护。

- 启动任务前 DG 不应自动收到 P0。
- DG/Vaunix 第一个触发应用 P0，点表结束后循环回 P0。
- DG/Vaunix 快速触发形成积压且最终按序追平。
- Newport 启动保持 P0，首触发移至 P1，末点下一触发回跳；指定起点未就位时不能启动 NI/AI 或隐式移动，忙时触发、计数跳增和超时必须停止。
- Newport 连接接受现场 SMC_CC 版本和带 PN/UD 的 PR50CC 标识；连接/状态刷新不发送运动命令，错误型号继续拒绝。
- 跨设备部分失败或途中停止不增加完成计数；严格顺序停止不再下发后续设备，CSV 区分 partial_error / partial_stopped。
- 停止超时或 NI 清理失败时保留控制器与租约；启动、监视、写入、NI 清理全部结束前禁止重启/关闭，重试停止可恢复。
- DG 连接代次变化使旧任务写入器失效，重新布防后才允许下发；UI 迟到快照不能覆盖新错误或倒退累计计数。
- 同一资源不能被两个运行任务占用，也不能通过 DG/SSG/通用 SCPI 不同记录绕过；连接/断开过渡期间拒绝获取。
- 启动仍在排队时停止只登记取消，CallTask 完成后再清理；旧 controller/task 回调不能释放新任务占用。
- Vaunix 触发点及非幂等 SDK 动作失败不重放，真实/虚拟 writer 在重连后均失效；普通设置/STOP 保留既有重试。
- CSV 写入失败停止后续点，但保留已执行点、部分结果与原设备错误；首页编辑/删除尊重窗口拒绝关闭。
- 多通道采集文件每行列数一致，样本序号无间断。
- 绘图缓存丢弃旧点时连续文本仍完整增长。
- 模拟采集 flush 失败不增加成功保存数，错误关闭不得掩盖原始写入错误；底层 close 失败保留句柄供显式重试。
- 模拟采集停止超时、NI Task.close 失败或文件未关闭时不得标成 STOPPED、释放租约、重启或清空；后台停止重试确认静止后才解除占用。
- CH1/CH2 负载控件默认 50 Ω；应用波形不得改变已经单独设置的负载。
- DG 与 NI 连接后总览必须显示“已连接”；DG 输出查询和下发后 CH1/CH2 指标必须与真实状态一致。
- DG 窗口先打开、随后添加或连接 NI 时，触发步进下拉框必须动态出现该设备并显示连接状态。
- Vaunix 自动发现必须始终保留虚拟资源；实机资源必须使用序列号而不是 SDK `DEVID`。
- Vaunix 首个 NI 触发应用频率/功率 P0，计数跳变必须完整补发且末点循环。
- Vaunix `-7.5 dBm` 必须编码为 `-30`；`-7.25 dBm` 虽能形成整数编码，但必须在驱动、BLX 序列和 NI 点表预检中被拒绝。
- 不支持快速脉冲、Chirp 或 BLX 序列的型号不得强行下发相关命令。
- LMS 不调用 BLX 的 FrequencyStep / DwellTime / IdleTime；总览回读只依赖基础输出状态。
- 配置恢复保留稳定 ID，损坏包不写入，失败可恢复；导入不自动下发参数、开启输出或移动。
- Windows 启动器在旧目录失效后仍使用新目录源码，不依赖开发机 Python 地址。

## 11. 实机验收清单

1. 在 NI MAX 中确认 DG4000 VISA 资源、NI 设备名、计数器、PFI 和 AI 通道。
2. 对 DG4000 执行 `*IDN?` 和 `:SYST:ERR?`，记录型号与固件。
3. 在输出关闭状态下设置 CH1/CH2 负载，确认默认 50 Ω、75 Ω、高阻和一个自定义值。
4. 修改频率/幅度后再次查询 LOAD，确认没有被波形应用覆盖。
5. 用低风险幅度验证 CH1/CH2 波形、调制、扫频和脉冲串。
6. 用慢速外部触发验证 DG 首边沿 P0、循环顺序和停止行为。
7. 逐步提高触发速率，记录积压、平均下发时延和可接受上限。
8. 跨两台 DG 验证设备顺序、点级屏障、运行 CSV 和断线错误。
9. NI AI 先以低采样率验证四通道，再提高到目标速率并检查文件增长和 CPU/磁盘占用。
10. 长时间采集后检查文件末尾样本序号、列数、停止时关闭状态和可读性。
11. 用本地 x64 SDK 搜索 Vaunix，核对型号、序列号、SDK 1.15、频率/功率范围与能力位。
12. 保持 RF 关闭，验证频率、绝对功率、参考、扫频、脉冲/Chirp/BLX 序列的设置和回读；不支持功能应禁用。
13. 用 NI 单步及批量触发验证 Vaunix 频率/功率同步和组合扫描、首触发 P0、循环、积压与停止释放。
14. 关闭厂商串口工具后连接 Newport，保存 VE / ID? 原始回复，确认 PR50CC、READY、当前位置和速度；先完成只读连接验收。
15. 按 `docs/NEWPORT_ROTATION_CN.md` 验证小角度移动、首点保持、逐点稳定和末点下一触发回跳，再确认 3 Hz 连续扫描能完成运动及稳定；忙时触发必须停止。
16. 在 DAQmx/NI MAX 核对用户所称 USB6364 的实际产品型号、计数器/PFI 和 3.3 V 电气规格；验证同任务 counter + AI 的资源组合与原始数据记录。

17. 按[鼎阳实机验收表](SIGLENT_SSG_CN.md#13-虚拟设备与实机验收)记录 SSG3021X 身份、固件、STEP/LIST、两级触发、脉冲 BUS 与调制并用；用实际波形确认一次触发行为，验证断线和重连不重放。

实体输出测试必须由实验负责人确认幅度、偏置、负载、端接方式、PFI 电平、接地和被测电路耐压。自动测试不能替代这些电气检查。

## 12. 版本开发日志

<a id="mcp-panel-results-0735"></a>

### 0.7.35 · MCP 点表、曲线、连接详情和命令回复（2026-12-10）

- 虚拟 DG 选中第 2 行、传空列表、再按删除，旧版会将 4 行删至 3 行。Qt 仍保留当前单元格，DG 删除动作会回退到该行。清空选择时一并清除当前索引，分页读取报告当前单元格和该页选中行。
- 虚拟 NI 已绘出 1000 点，旧版面板仍没有波形引用。现从 NI 与 Newport 的绘图缓冲读取当前时间窗口，多通道按相同绝对序号对齐。收到不连续数据时开始新段。测试覆盖可见数据与采集缓存一致、标度、空图及间断。
- 在虚拟 DG 查询 `*IDN?` 后切页，旧版回执只含已不可访问的日志引用。现在 SCPI 完成回调将原始回复或通信错误绑定到请求。回归覆盖长回复、关闭窗口、同一请求超时去重，以及鼎阳原命令成功但后续状态读取失败。
- 将一张模拟设备卡置为 USB 通信超时，旧版只报告离线。设备中心现在按登记 ID 返回卡片提示，读取诊断沿用只读路径。

### 0.7.31：三类信号源跨设备联动与鼎阳双模式 — 2026-11-09

- 用户要求跨设备联动补齐 Vaunix 与鼎阳，并明确鼎阳软件逐点、原生共外触发两种方式均支持同步/笛卡尔组合。原 UI 仅筛选 DG，不能只扩大下拉：DG AMPLITUDE 是 Vpp，Vaunix 旧 SDK 步进同名却是 dBm。
- 新 `linkage_parameters.py` 独立 RF_POWER 和仅 dBm 的联动功率单位族；原 DG 参数枚举不变。任务保存 source_kinds、SSG 模式和驻留，旧无类型映射任务仍按 DG 解释；配置包也精确核对类型，不能将 Vpp 自动改解释为 dBm。
- `vaunix_linkage.py` 在边界把显式 RF 功率映射到旧 SDK 绝对功率，复用能力/编码与连接代次固定的无重试触发写入。`siglent_linkage.py` 软件模式预检有效频功组合及循环过渡，启动不改输出，每点在共享事务内按合法顺序设置并核对；原生模式投影完整展开 LIST，OFF 上传回读后 AUTO/EXT 布防，不逐点发命令或 *TRG。
- MultiDeviceTriggerController 增加原生参与者的 prepare/arm/stop 生命周期；NI 和所有原生源确认收尾才静止。原生 OFF 失败保留租约；显式重连停止核对同一身份且只 OFF，不自动恢复列表或重放参数。仅原生任务不伪造软件完成数或当前位置。
- 取消探针在原生列表重新准备完成、enable 前检查，已取消时不再启用扫描；原单机默认返回及调用行为保留。新增确定性“第二次准备结束时取消”回归。界面测试也改为等待 SnapshotBridge 的真实前端投递，保留通知合并；相关 27 项连续 5 轮共 135 次通过，最初未等待前端的全量失败日志保留。
- 最终复查确定性复现“取消后首次 OFF 失败”的 UI 边界：旧 pending_stop 会在启动收尾回调中再次自动调用停止，意外进入恢复并释放占用。现先处理启动错误并消费原取消请求，保持控制器、代次和租约，待用户看到错误后明确点击“重试停止”才恢复；新增回归先 RED 后 GREEN，相关 UI 27 项 / 5.700s 通过。
- 全量测试另捕获旧安装交接脚本直接 Set-Content 与状态读者之间的 Windows 共享冲突；用受控读锁复现后，改为完整临时 JSON + 原子 Move/Replace，仅 32/33 重试最多 3s，不重复安装或应用启动。Windows PowerShell 5 的空 backup 参数显式使用 NullString；新增共享锁与非共享错误回归，更新/交接相邻 98 项通过。首次 fixture 变量大小写错误及修正记录单独保留，生产安装器未在本机执行。
- 首轮 main Windows CI 42621158100 的 929 项仅有一项测试收尾错误：假应用写完回执后仍短暂占用 EXE，TemporaryDirectory 清理发生 WinError 5；源码自检成功。测试改为假应用等待专用释放文件，测试在其存活时核对临时 EXE 路径并绑定进程句柄，完成断言后显式释放且等待退出；不按已退出 PID 清理、不忽略删除错误、不放宽生产验收。
- 联动 UI 按源限制参数和通道，连接/启动在后台；原生行标实际触发/积压/点位未知，NI 计数不能代替 SSG 接受。原生总表 2–500 行，驻留 0.01–100s，等待全部布防后输入边沿；虚拟边沿分发不绕过原生驻留。
- 只读核对用户提供 C01A 编程手册 3.4.5.25–27（PDF53–55）：枚举和沿有依据，首沿/忙期排队没有定义。保留实机首点与输入速率需核验的边界，未操作真实仪器。
- 本轮针对性、全量、源码和冻结/安装验收分组记录在 `dist/verification/0.7.31/` 及正式组；发行文件、源码快照与校验值使用同一提交。实际结果见[发行说明](../release/NOTES-0.7.31.md)，不沿用旧版测试数字。0.7.30 的 VISA 共享管理器修复继续保留，旧交付与用户数据不覆盖。
- 最终本机完整回归 930 项 / 128.668s、OK（1 项 Windows 符号链接权限跳过），日志 full-unittest-final.log；源码入口 source-self-test-final.json 的 success/version0.7.31/hardware_access=false，混合联动十一项与所有既有检查通过。此前929项/127.547s及联动整组97项、SSG/原生兼容108项、更新邻接98项、UI同进程135次结果均留存；新正式标签独立重建、冻结和隔离安装，以该组清单为准。

### 0.7.30 GitHub 正式发行 — 2026-11-09

- 用户明确授权发布 v0.7.30 GitHub Release。本次同步正式下载链接、文件示例及副本目录；应用及版本仍为 0.7.30，本次只更新发布文档。正式标签从本次文档提交重新构建并运行回归、冻结和隔离安装验收，验证后发布，不预写新标签工作流成功、未知提交或正式文件校验值。
- 正式安装 EXE、便携 ZIP、独立 EXE 和同组附件本地保存到 `dist/published/v0.7.30/`；保留原 `dist/local/v0.7.30/` 候选（源码 `4b351286e379c3957289b2c62c2e9f0ee6faac71`）、v0.7.29 正式/候选与历史交付，沿用用户 DATA，不覆盖旧包或删除配置。
- 前期候选本机完整 827 项、119.412 秒通过（1 项因本机 Windows 符号链接权限跳过）；Windows 检查 [42575278808](https://github.com/Rechoncy/Rigol_Generator_GUI/actions/runs/42575278808) 执行 827 项、139.865 秒通过，main 构建 [42575279306](https://github.com/Rechoncy/Rigol_Generator_GUI/actions/runs/42575279306) 执行 827 项、118.978 秒通过。候选三种冻结自检、Windows 普通启动、隔离安装及每格式 VISA 生命周期八项通过；同组七文件和 194 个源码文件核验成功。这些结果保留于 `dist/verification/0.7.30/`，不能代替本次新正式组清单与验收。
- 新版仍不自动复位、定时重连或重放未知结果命令；现场恢复须先停止涉及任务并确认收尾，再显式断开、连接和回读。软件已复现并修复共享管理器关闭隐患，尚不能确认用户十几天运行后 USB 超时的直接原因，未声称长期实机验收。正式交付状态见[0.7.30 说明](../release/NOTES-0.7.30.md)及同组实际证据。

### 0.7.30 本地候选：多台 VISA 设备的共享资源管理器关闭隔离 — 2026-11-09

用户在 0.7.29 连续运行十几天后，连接 RIGOL 时出现 `SCPI 查询失败 [*IDN?]：VI_ERROR_TMO`。截图还显示其他设备上次探测为“可用”，不能据此断定这些会话当前仍正常；未发现可证明“十几天必然到期”的软件周期，实际 USB/VISA 失联原因尚未在用户实机复现。

- 审查确认一个独立可复现缺陷：PyVISA 的 `ResourceManager` 可在同一底层库中共享，`close()` 会关闭其管理的全部资源。原 `VisaBackend.close()`、构造失败清理，以及 `DeviceDiscoveryService` 搜索和 `DeviceProbeService` 临时探测的 `finally` 都直接关闭 manager；断开 B 或完成一次搜索/探测，可能使 A 的已保存会话失效，而 A 的内存连接状态仍是上次结果。依据为 PyVISA 官方[ResourceManager.close 说明](https://pyvisa.readthedocs.io/en/stable/api/resourcemanager.html)及本地已安装库源码，不根据猜测调整 DG 协议或超时。
- 所有应用内 VISA 入口改为统一租用管理器，按共享对象管理使用计数；成功连接、临时搜索/探测及失败路径都只释放自己的租用，最后一个使用者才关闭 manager。设备资源仍单独打开和关闭，重复清理不会重复释放其他连接的使用计数；并发获取与最后释放需要串行保护，仪器查询不持有全局生命周期锁。
- 保留原首触发 P0、有序累计计数、CH2 隔离、停止失败占用及 SSG 原生扫描规则；不会为恢复通信而重放触发、未知接受结果的写入、输出开关或扫描启动。无定时重连、复位、清缓冲或额外身份轮询。
- 恢复步骤写入总使用说明第 4.3 节：先停止涉及任务并确认后台收尾，再显式断开、连接和手动回读；持续超时仅在实验空闲、正常退出被接受后重启应用，仍失败则检查 USB/系统 VISA 和仪器。截图中的 GitHub 网络失败是独立状态。
- 本轮本机验证记录在 `dist/verification/0.7.30/`：新增生命周期回归先失败后通过，最终 18 项、0.229 秒；生命周期与相邻传输/连接/发现组合 67 项、0.726 秒通过。完整 `full-unittest.log` 共 **827 项、119.412 秒、OK**，其中 1 项因本机 Windows 符号链接权限跳过。2026-11-09 的完整源码 `source-self-test.json` 成功，版本 `0.7.30`、`frozen=false`、`hardware_access=false`，新增 `visa_session_lifetime` 八项标志及全部既有自检通过。
- 该阶段版本为 0.7.30 本地修复候选。Windows CI、三种冻结程序和隔离安装验收随候选构建执行，结果以对应工作流、同组 `release-manifest.json` 和本轮证据文件记录为准，不以本机源码通过或历史 0.7.29 结果替代候选产物验收。三种候选程序文件、源码快照与校验清单单独保存到 `dist/local/v0.7.30/`，保留已交付版本及用户数据。该阶段未创建标签或 GitHub Release，当时公开正式版为 v0.7.29；随后获用户授权正式发行，见上方独立记录。未进行十几天实机连续运行验收。

实施与验证状态见[0.7.30 说明](../release/NOTES-0.7.30.md)。

### 0.7.29 GitHub 正式发行 — 2026-10-29

- 用户明确授权将 v0.7.29 推送 GitHub 并发布新 Release。本次同步下载入口、文件示例及正式副本目录；发布文档提交参加新 v0.7.29 标签工作流，重新构建、回归、冻结与隔离安装验证后发布，不预写尚未产生的新标签构建成功或提交 SHA。
- 正式安装 EXE、便携 ZIP、独立 EXE 与同组附件本地保存至 `dist/published/v0.7.29/`。三种程序格式内置 Python/Qt、Python 仪器接口及 Vaunix x64 SDK DLL；正式运行副本沿用用户 DATA。保留原 `dist/local/v0.7.29/` 候选（源码 `3237f58`）、0.7.28 正式/候选与历史交付，不覆盖旧包。
- 前期 `3237f58` 候选 Windows 检查为 809 项、114.617 秒通过；`main` 候选构建为 809 项、132.680 秒通过，三种冻结自检、隔离安装验收和回复同步八项标志全部验证。以下本机 809 项/107.475 秒及首次 VRMS fixture 失败/修正记录仍保留；候选结果不代替本次新标签验收，正式结果以对应工作流及 `release-manifest.json` 为准。
- 本次仅修改发布文档，应用、测试和版本号保持 0.7.29。仍不把截图/FIFO 替身复现当作用户 DG4162 USB 的硬件根因或实机修复证明；首次 query 起算的剩余预算不能抢断底层 I/O，回复未同步仍需停止任务后显式断开、连接、手动回读。

### 0.7.29 开发修复与本地候选：DG 单位跟随与 VISA 回复同步 — 2026-10-29

用户 DG4162 + USB 截图显示上方为 mVpp、底部仍为 Vpp，另有数值查询 `:SOUR1:VOLT:HIGH?` 收到 `VPP`。本轮分别建立显示和传输复现；不能从截图证明实机空帧的硬件/固件原因，也不将软件替身复现当作用户实机已验收。

- CH1/CH2 的回读显示在初始化及上方幅度单位改变时，跟随各自 Vpp/mVpp。底部手动覆盖保留到上方下一次切单位；只重画有效缓存，不新增仪器查询、写入或 DATA 持久化，原生负 dBm/Vrms 保留，不猜跨单位转换。
- FIFO 回复替身复现旧 `VisaBackend.query()` 只读一帧：多条空结束帧使 `UNIT?` 先回空，后续 `HIGH?` 取到前条 `VPP`。按 PyVISA 官方实现，对明确必须非空的身份/完成/DG 基础参数及预检查询，在同一请求内续读空帧；不重发 query、不设置仪器单位、不 clear、不引入猜测的固定等待。总查询超时从首次 query 起算，续读仅用剩余预算，并设 16 个空帧上限，结束后恢复原 timeout。Python 无法抢断已开始的底层 I/O 或 `query_delay`，不承诺绝对墙钟上界；未知通用 SCPI 合法空回复保留。
- 续读未完成或回复关联不能确认时，专用 `ScpiResponseSyncError` 阻止后续 query，不进入自动查询恢复；普通 write 保留，原普通 I/O 和幂等写入恢复规则不作无关重构。DG 数值字段收到 VPP/VRMS/DBM 会提示疑似错位，整组失效并暂停自动回读，不丢掉非空回复继续寻找想要的类型。
- NI/联动任务不自动重放、不自动重连、不提前释放占用；显式恢复为停止任务并等待清理，断开连接、重新连接、再手动回读。取消后重新勾选自动不能消除会话回复未同步标记。原首触发 P0、累计计数、CH2 隔离与停止失败保留占用规则保持。

实际源码验证记录位于 `dist/verification/0.7.29/`：新增 6 项单位跟随 UI 回归先复现失败后通过，已有 UI/自动回读等组合 35 项、24.875 秒通过。新增 18 项传输空帧回归，连同相邻恢复/驱动共 111 项、5.795 秒通过，日志 `visa-framing-adjacent-final.log`；DG 回读驱动 27 项、0.085 秒通过，新增一项错误类型回归覆盖 HIGH/LOW/FREQ/VOLT × VPP/VRMS/DBM 的 12 个子场景，确认标记未同步且立即停止整组。最终 `full-unittest.log` 共 809 项、107.475 秒、OK，1 项因本机 Windows 符号链接权限跳过。

`source-self-test.json` 成功，新增 `dg_readback_reply_alignment` 八项标志均为 true，`hardware_access=false`；原自动回读八项、显示单位和电平差检查继续通过。初次自检的 mVpp 测试场景误用前段留下的原生 VRMS 配置，保留 `source-self-test-initial-vrms-fixture.json`；仅补齐虚拟 fixture 的原生 VPP 设置后重跑成功，未把应用的 Vrms 保留规则改成错误换算。该阶段尚未记录远程 CI 与冻结/安装交付，后续候选与正式发布安排见上方独立记录，不预写新标签成功。依据为原厂 CHM 和 PyVISA 官方[通信资源说明](https://pyvisa.readthedocs.io/en/latest/introduction/resources.html)、[MessageBasedResource 源码](https://pyvisa.readthedocs.io/en/latest/_modules/pyvisa/resources/messagebased.html)。

该阶段源码版本升至 0.7.29，当时作为本地修复候选，不创建标签或 GitHub Release，正式下载继续 0.7.28。候选交付目录使用 `dist/local/v0.7.29/`；随后用户明确授权新正式发行，见上方正式发行记录。保留 0.7.28 正式/候选、旧版与用户数据，详情见[0.7.29 说明](../release/NOTES-0.7.29.md)。

### 0.7.28 GitHub 正式发行 — 2026-10-29

- 用户明确授权发布 v0.7.28 GitHub Release，并在本地保存正式安装 EXE、便携 ZIP 和独立 EXE。本次据此创建正式标签与 Release，替代前期只交付候选的安排；下载入口、文件名和正式副本目录同步到 v0.7.28。
- 本次发布文档提交重新参加 v0.7.28 标签工作流，构建、回归、冻结及隔离安装验证后发布同组七份附件；实际结果以标签工作流和正式 `release-manifest.json` 为准，不预写尚未产生的构建成功或提交 SHA。此次只改发布说明，不改版本号、应用或测试。
- 正式附件副本保存至 `dist/published/v0.7.28/`，原 `dist/local/v0.7.28/` 候选（源码 `9a5c0a8`）和 0.7.25/0.7.26/0.7.27 候选、正式包分别保留，不覆盖交付。安装/便携/独立三种格式内置 Python/Qt、Python 仪器接口及 Vaunix x64 SDK DLL，用户数据继续独立保留。
- 相对上一正式版带入 0.7.26 的 DG 空 `UNIT?` 高低电平差兼容、0.7.27 的 Vpp/mVpp 本地显示与原生负 dBm/Vrms 保留，以及本版事件驱动自动回读。保留原生扫描、首触发 P0、CH2 隔离、累计计数与停止失败占用规则，未据此确认用户 DG4162 USB 实机根因或物理时序性能。
- 前期 `9a5c0a8` 候选 Windows CI 为 784 项、78.167 秒通过；`main` 候选构建为 784 项、144.747 秒通过，并通过三种冻结自检和隔离安装八项检查。以下 784 项、102.894 秒等源码实测记录仍保留，这些候选结果不替代本次正式文档提交的新标签验收。

### 0.7.28 开发修复与本地候选：参数下发与触发步进后的自动回读 — 2026-10-29

- 用户要求下发参数及触发步进任务后自动回读。DG、Vaunix、SSG 共用 `AutoReadback` 事件调度，回读区默认勾选，可取消。成功写入或真实 `applied` 变化标脏，每 100ms 检查调度条件，约 150ms 安静窗口、本调度器新增读取请求至少 500ms 间隔，多事件合并；没有新变化不持续读取。SSG 每次复用已有快照不追加查询，不属于新增请求限流；参数编辑、连接与恢复本地参数不触发本功能的自动查询。
- 积压、starting/stopping、后台操作与未知占用时先让位；停止及清理确认后最后一次变化可补读。DG/Vaunix 在各条 SCPI query/SDK Getter 前后核对真实控制器及累计接收/应用计数、连接代次、写修订和请求票据，放弃旧读取及迟到结果。规范资源活动跟踪覆盖跨设备联动、单设备窗口和 Vaunix 共享 DLL，不能仅靠当前窗口 UI 空闲决定查询。
- SSG 正常自动回读复用既有合法的频率/功率/RF 三字段快照，原生扫描沿用约 1500ms 监测。自动暂停/取消且没有独立当前点预览时，仅保留 `SWEep:STATe?` 安全状态 poll，不重复基本频率/功率坏回复；不增加 NI 控制或推断外部真实触发数。DG/Vaunix 首触发 P0、有序累计计数、CH2 隔离、停止失败保留租约，以及 SSG 原生扫描/恢复规则不变。
- 单条已经开始的 USB 查询/SDK Getter 不能强撤回，可能延迟随后到来的新触发；自动让位不构成零延迟、逐边沿实测或输出物理稳定的承诺。查询只读，不重连、清缓冲或重放写入；单位本地显示与空单位差值来源提示保留。
- 自动错误非模态，整组未知并暂停，后续触发不循环重试；手动回读成功或取消再勾选后恢复。窗口关闭先取消自动并停 timer，若关闭被拒手动仍可用，可重新勾选恢复自动；任务/清理占用不因此提前释放。取消自动不使无新写入的有效缓存失效，mVpp 本地显示继续可用，但旧在途自动票据及真实输出变化后的旧结果仍须失效。新控件跳过持久化，不修改用户 DATA 或编辑参数。
- 开发阶段版本提升为 0.7.28，先交付本地候选，当时未创建标签或 Release，正式下载保持 v0.7.25；随后用户明确授权正式发布，见上方发行记录。旧候选和正式包保留，历史 0.7.27 数字与异常记录不改写为本轮验证。本版源码、虚拟、候选及正式标签验收各用实际记录，不预写硬件性能结论。
- 自动核心阶段回归 `auto-core-final.log` 为 53 项、6.800 秒、OK；其他源自动及相关 UI 的 `other-auto-ui.log` 为 44 项、16.352 秒、OK。独立审查发现仅布防/零触发分离误事件、关闭被拒后手动失效、取消自动后 mVpp 缓存误失效及 Vaunix 独立任务需补自动请求，逐项修正并加回归。
- `source-self-test.json` 成功；新增 `automatic_output_readback` 八项均为 true，覆盖参数/触发刷新、合并、首触发前无查询、P0/CH1、关闭后旧自动结果失效、SSG 复用与不持久化，`hardware_access=false`；原显示六项和电平差七项继续通过。虚拟预览 `automatic-readback-preview.png` 核对默认自动勾选、CH2 `1MHz / 125mVpp` 与 CH1 分列、编辑值不回写，不作为实机吞吐或电气稳定性证据。
- 全量初轮因旧 `test_dg_channel_ui` 的固定 `submit` 替身不接收 `after_write`，在 Qt 回调中退出；用详细日志定位后适配替身。第二轮执行 784 项、102.950 秒，剩一项 ERROR 为 `test_ui_smoke.FakeSession` 缺少 `connection_generation`，补齐协议代次后对应 5 项、3.569 秒通过。上述测试替身适配不修改仪器协议；初轮、第二轮及针对性记录保留，完整重验的最终结果另以实际日志记载，不能提前记全量 OK。
- 最终完整重验 `full-unittest.log` 为 784 项、102.894 秒、OK，仅 1 项因本机 Windows 符号链接权限跳过；上述替身适配及独立审查修正均已纳入本次结果。源码虚拟自检八项新标志与旧标志继续通过，阶段失败记录不删除。远程 CI、候选冻结与隔离安装的结果另随本版实际日志和同组清单记录，不用此源码全量通过代替。

### 0.7.27：DG4000 回读 mVpp/dBm 显示 — 2026-10-29

- 用户要求回读兼容 mVpp/dBm。DG4000 编程手册 `VOLTage:UNIT?` 的原生单位为 VPP、VRMS、DBM，MVPP 是数值前缀表达，不能把它当成仪器返回的第四种单位。本轮在显示层处理电压前缀，保留原驱动对原生单位的判断。
- DG 回读区每通道提供 Vpp/mVpp 本地选择；仅转换 `amplitude_unit=VPP` 的有效缓存，mVpp 为原值乘以 1000，反向显示使用原缓存，不累计缩放。原生 DBM 负数原样显示 dBm，VRMS 保留 Vrms，不猜负载或波形、不按 50 Ω 正弦关系跨功率和电压换算。
- 选择只重绘快照，不发 SCPI、不重新回读、不覆盖编辑参数、仪器单位或输出，也不写用户 DATA。整个回读区继续跳过持久化，新控件不进入设备参数或配置包；断连、连接代次、失败与迟到结果的失效规则保留，显示切换不能复活旧缓存。
- 空 `UNIT?` 的高低电平差兼容保留；其 Vpp/mVpp 仍标明高低电平差来源和仪器原单位未知，不能从中推断 dBm。此快照是基本波配置参数，不代表触发时刻或调制/扫频的瞬时物理输出。
- 源码版本提升到 0.7.27，本轮为本地候选，不创建标签或 Release，正式下载仍为 v0.7.25；0.7.25/0.7.26 候选及正式包分别保留，新版不覆盖旧交付。既有 0.7.26 历史记录不改写为本版验证。
- 四模块针对性回归（`test_dg_readback_ui`、`test_dg_readback`、`test_dg_parameter_semantics`、`test_input_wheel`）60 项、12.290 秒通过，`targeted.log` 包含本版新增 7 项 UI 回归（共 22 项回读 UI、26 项回读驱动等）。完整 unittest 执行 717 项、86.609 秒、OK，一项因本机 Windows 符号链接权限跳过，见 `full-unittest.log`。
- 初次源码自检在创建临时虚拟设备时，`devices.json.tmp` 原子替换为 `devices.json` 遇 `WinError 5`，因而虚拟实验室未完整建立、新增显示检查未执行到；保留原失败报告 `source-self-test-initial-file-lock.json`。受控重跑的 `source-self-test.json` 成功；未据此改写存储逻辑或武断确定异常原因。
- 重跑自检新增 `dg_readback_display_units` 六项标志全部为 true，覆盖无 I/O 的 Vpp/mVpp 切换、原生 dBm/Vrms 保留、差值来源说明、不持久化及缓存失效，`hardware_access=false`；原 `dg_readback_voltage_levels` 七项亦继续通过。虚拟界面预览 `readback-display-preview.png` 显示 `125 mVpp` 与 `-20 dBm` 并列，不作为实体输出测量。
- 本版源码证据目录为 `dist/verification/0.7.27/`，远程 CI、冻结和隔离安装检查分别以本版实际新日志及同组 `release-manifest.json`、`SHA256SUMS.txt` 记录，不用源码或历史结果替代产物验收，不预写产物检查成功，也不声称用户 DG4162 USB 实机已确认修复。

### 0.7.26：DG4000 幅度单位空回复的只读兼容 — 2026-10-29

- 用户截图显示 DG 回读在 `:SOUR1:VOLT:UNIT?` 收到空字符串后失败，补充仪器为 DG4162、USB。该查询是原厂手册合法缩写，不能据此断言型号不支持；具体传输/固件根因仍未知。已确认原软件在空串处丢弃整组，按软件可复现问题补兼容，不要求先拿到更多硬件证据才开始修改。
- 依据 DG4000 编程手册的 `VOLTage:HIGH?`、`VOLTage:LOW?`（返回单位 V，与当前幅度单位独立）增加受限只读路径：单位回复为空时，同通道前后各取一组高低电平，两组一致且字段有效才以差值显示 Vpp，界面注明“高低电平差；仪器当前幅度单位未知”。正常 VPP/VRMS/DBM 路径不变，不把非空未知单位或超时混作空单位。
- 任意查询异常、无效回复或两组电平不一致仍使整组快照失效；不自动设置单位、清缓冲、重连或重放，不假设 50 Ω 或 RMS 关系。专查 CH2 只读取同通道，不对 CH1 下发设置；默认双通道快照仍依次查询各自通道，不代表电气同时采样。
- 使用说明说明再次点击回读时如何辨识兼容来源，失败仍显示未知。完整错误、`*IDN?` 型号/固件和 USB 信息有助于继续诊断，但现有代码修复不以必须补交现场资料为前提。回读仅为载波/基本波配置快照，不能当作瞬时物理输出测量。
- 源码版本提升至 0.7.26，当前仅本地修复候选，不自动创建标签或 Release；正式链接仍为 v0.7.25。原 `dist/local/v0.7.25/` 候选及正式附件保留，新候选另行交付，不覆盖已有文件。未在用户 DG4162 USB 实机验收，不声称空串根因已确认或该实机已修复。
- 兼容解析补充成对引号中的空值；不配对引号仍作为无效非空单位拒绝，首末两次单位检查都不将非空坏单位当成空值。增加末次非空坏单位拒绝、第二组电平超时不重连，以及阻塞 `HIGH?` 时已准备写入器必须等待整组回读结束的回归；虚拟 SQU/VRMS、高阻和负偏置用例不依赖负载或正弦 RMS 假设。
- 最终驱动回归 26 项、0.097 秒通过，记录 `driver-final.log`；回读 UI 15 项、12.786 秒通过，记录 `ui-empty-unit-green.log`。完整 unittest 执行 710 项、83.736 秒、OK，仅一项因本机 Windows 符号链接权限跳过，见 `unittest.log`。
- `source-self-test.json` 成功；新增 `dg_readback_voltage_levels` 七项标志全部为 true，覆盖空单位查询、来源与原单位未知标注、只读不重连、配置编辑不变、坏电平整组作废及正常重试清除兼容提示，`hardware_access=false`。既有 DG/Vaunix/NI/SSG、更新和安装生命周期等虚拟自检继续通过。未进行实体仪器操作，不把软件自检当作用户 DG4162 USB 上的修复确认。
- 本轮正常推送源码，再由 `main` 的手动构建流程生成独立候选，不创建新标签或 Release。源码证据目录为 `dist/verification/0.7.26/`；Windows CI、冻结自检、普通启动和隔离安装实际验收随本次同组清单与验证文件记录，源提交、运行时、源码快照及散列以本组 `release-manifest.json`、`SHA256SUMS.txt` 和日志为准，不由源码或 0.7.25 通过结果代替冻结检查。

### 0.7.25 GitHub 正式发行 — 2026-10-29

- 用户在本地修复交付完成后明确要求“发布到 GitHub”，本次据此创建 v0.7.25 正式标签与 Release，替代开发阶段不创建标签/Release 的安排。README、使用说明和发行下载文件名同步至 [v0.7.25](https://github.com/Rechoncy/Rigol_Generator_GUI/releases/tag/v0.7.25)；保留下方真实源码测试、联网诊断及本地候选记录。
- 正式发布流程从本次文档提交重新构建 Setup、便携 ZIP、独立 EXE、源码快照、发行说明、构建清单及 SHA-256 共七份附件，执行完整回归、冻结与隔离安装检查，成功后才上传。新标签的实际构建和发布结果以对应 GitHub 工作流及正式组 `release-manifest.json` 为准，不预写通过结果，也不将此前候选产物的检查替代新构建验收。
- 正式附件本地副本使用 `dist/published/v0.7.25/`，原 `dist/local/v0.7.25/` 候选（源码提交 `47884b2`）和旧 v0.7.24 正式附件分别保留，不覆盖已有交付。此次只同步正式发行文档，不修改应用源码、版本号、测试或仪器协议。
- 正式 Release 可由旧更新器检测；旧 v0.7.24 已受 API 限流时，仍应等待恢复或从发行页手动运行新 Setup 并保留原数据，不能要求未升级的旧程序预先具备本版备用检查逻辑。

### 0.7.25 开发修复与本地候选：GitHub API 限流后的更新检查 — 2026-10-29

- 用户反馈安装后检查更新提示 GitHub 暂时限制请求。首次 urllib 只读诊断取得 API HTTP 403、`X-RateLimit-Limit: 60`、`X-RateLimit-Remaining: 0`；相同仓库的官方 `releases/latest/download/release-manifest.json` 返回 200、正式版本 0.7.24。随后使用真实 v0.7.24 源码 Qt 更新检查器，API 返回 200、剩余额度 58；代理/网络路径或限流状态可能不同，不能据 urllib 结果声称已完整复现用户安装环境。
- 原有自动检查是启动约 3 秒一次、运行中每 6 小时一次，正在检查时合并请求；未发现自动请求风暴。确认原版把所有 HTTP 403/429 都当作限流，失败后立即允许继续请求，且首次检查失败时没有发布页按钮。GitHub 匿名 REST API 额度按出口 IP 共享，其他应用、同网络及代理用户的请求也会消耗额度，不能把额度耗尽归结为本应用单独发了 60 次请求。
- 本轮新增官方发行清单备用检查，限制官方 HTTPS、项目路径、正式版本、跳转数量、响应大小和总检查时间；从清单构造规范附件元数据，下载与安装继续校验字节数和 SHA-256。取消、关闭与迟到结果保持原规则，不以任何网络失败触发自动安装。
- 按 `Retry-After`/`X-RateLimit-Reset` 安排 API 退避，成功缓存 60 秒、失败冷却 30 秒，均仅保存在本进程内存，不写 DATA。区分普通访问拒绝和真实限流；首次失败也提供固定仓库发布页入口。系统代理按实际请求地址解析，不改变全局设置；不提供或内置 GitHub 令牌，不上传仪器参数或用户数据。
- 重复或缓存的同版通知保留已验证 Setup 和待安装请求，避免重新检查清掉等待中的安装；安装失败后重新检查同一更新不自动重放，保留显式“安装更新”重试。核心更新相关针对性回归执行 102 项，最后的更新区与安装 UI 回归为 38 项，均通过；新增界面修复纳入以下完整最终回归。
- 开发修复阶段版本提升到 0.7.25，先按维护授权推送源码和交付本地候选，当时未创建标签或 Release，正式下载仍为 v0.7.24；随后用户明确授权正式发布，见上方发行记录。文档说明旧更新器已限流时可能需要手动取得新 Setup 或等待额度恢复，保留原用户数据后安装，不要求先手动卸载或删除配置。公开规则来源为 [GitHub API 限流说明](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)和[官方发行附件固定链接](https://docs.github.com/en/repositories/releasing-projects-on-github/linking-to-releases)。
- 完整源码 unittest 执行 692 项、131.669 秒、OK，仅一项因本机 Windows 符号链接权限跳过，记录为 `unittest-final.log`。最终源码虚拟自检 `source-self-test-final.json` 成功；新增 `github_rate_limit_fallback` 的六项标志与 `installed_update_lifecycle` 的保留待安装请求、失败显式重试两项均为 true，新增检查网络/硬件访问为 false。
- Qt 真实联网验收 `live-qt-update-check.json` 成功：普通检查经 API 200、剩余额度 57，1.438 秒；独立场景仅注入 API 403，后续真实官方最新清单 302、固定正式标签清单 302、CDN 200，3.158 秒，确认正式 v0.7.24。ZIP/独立 EXE/Setup 的大小与 SHA-256 均与正式发布附件相同；立即重复检查命中缓存，无新增请求。该独立联网工具不读取用户数据、不构造仪器主界面、不下载应用附件、不执行安装器或访问硬件。
- 开发阶段正常推送源码后，使用 `main` 的手动构建流程生成候选 Setup、便携 ZIP、独立 EXE 与源码快照，未创建标签或 Release。候选的 Windows CI、冻结自检、普通启动及隔离安装验收结果随同组 `release-manifest.json` 和验证文件记录；证据目录 `dist/verification/0.7.25/`，源码与冻结验收分别使用实际新结果，不覆盖已交付 v0.7.24。正式发行采用上方说明的新文档提交与新标签构建。

### 0.7.24：保存的虚拟设备重启探测与旧版迁移复查 — 2026-10-28

- 用户要求再次检查旧版到正式 v0.7.23 的完整流程，沿用已授权的检查、修复、推送与正式发行。本次修复使用新补丁版本 0.7.24，发行目标为 [v0.7.24](https://github.com/Rechoncy/Rigol_Generator_GUI/releases/tag/v0.7.24)，正式附件本地副本目录为 `dist/published/v0.7.24/`；保留已发布的 v0.7.23 及 `dist/published/v0.7.23/`、`dist/local/v0.7.23/` 和其他历史包，不替换旧附件。
- 真实旧版快照复查区分了更新能力：0.7.20 无联网更新入口，0.7.21 只检查并提示，0.7.22 可自动下载/校验便携 ZIP 或独立 EXE，首次改用安装版仍需手动运行 Setup 并选择旧版实际数据目录；0.7.23 及后续安装版支持后续正式新版自动安装。未登记的旧便携程序不作为历史安装器卸载，不能用新版载荷仅修改显示版本号来声称验证了真实旧安装器。
- 实际执行真实 0.7.22 源码中的更新界面，自动检测并下载正式 v0.7.23 ZIP，57,201,473 字节，32.764 秒；下载前后原配置不变。旧更新设置无 `automatic_install` 字段，新版读取保留原检查/下载选项并采用安装选项默认值，不重写旧 JSON。单独数据小复现也确认显式路径优先于环境变量，再优先于安装标记，缺失文件恢复后全部原字节与哈希一致。
- 用正式 v0.7.23 CI 载荷重新封装独立测试 AppId 安装器，程序载荷 1185 个文件在封装前后哈希一致；首次选择含中文、空格、单引号、与号和花括号的旧数据路径，安装及备份/恢复核对成功，7 个原文件及原目录保留，包括真实旧 DG 窗口保存的双通道频率/幅度、更新选项、测量文件和自动下载 ZIP。旧便携父目录的保留文件未动。此项只证明首次安装数据保留，不等于后续启动和重装全链通过。
- 该轮真实冻结程序 `--smoke-test` 超过 180 秒未退出，现场证据保留在 `dist/verification/0.7.23-upgrade-recheck/`；随后只清理随机测试安装身份，原数据和备份保留。独立受控复现使用正式源码、私有数据及驱动 stub：快速返回时 offscreen 0.661 秒、原生界面 1.398 秒退出；三个入口各延迟 4 秒时，1.414 秒界面心跳仍执行，任务结束后 6.704 秒再次请求关闭正常退出。该现象是后台探测占用使 250ms 唯一定时关闭被拒绝，不能误报为界面主线程死锁或配置丢失。
- 确认根因是首页探测保存的未连接 SIM DG4000/NI 时，分别误调用真实 `pyvisa.ResourceManager` 和 `nidaqmx.system.System.local`；受控测试记录两次 VISA 入口和一次 NI 入口，不执行真实驱动。本版将内置虚拟设备探测留在虚拟实现，避免加载真实 VISA/DAQ，也避免虚拟设备被错误标为离线。修复不更改真实仪器协议、触发、通道隔离或恢复规则。
- 新增服务层、资源格式及真实持久化重启三项回归，先复现九处失败；修复后连同既有探测/连接共十二项通过。完整 unittest 为 669 项、80.314 秒、OK（仅一项符号链接测试因本机权限跳过）。源码自检新增六台 SIM 保存后重启的六项检查，均通过且不调用真实后端。同一旧数据目录以修复源码运行原生 Windows 启动自检，1.280 秒正常退出，七个原有文件的 SHA-256 不变；该源码结果不替代后续编译与真实安装验收。
- 新增 `tools/verify_published_upgrade.py` 和手动工作流 `upgrade-check.yml`。真实安装升级验收仅允许空白 GitHub 托管 Windows runner，并要求生产注册和互斥锁均不存在、所有测试路径位于独立 RUNNER_TEMP 子目录。本机执行拒绝；使用真实 v0.7.23 固定摘要安装包、实际 latest 目标和正常 GUI 更新行为，核对下载、正常退出、票据、旧卸载、新安装、数据备份/恢复、重启检查与正常卸载。仅编译、保护与工作流静态检查已完成；运行结果需在正式目标发布后由工作流产生，不提前记为通过。
- 本版源码回归、保存 SIM 配置后重启自检、冻结与安装验收使用 `dist/verification/0.7.24/` 的实际新记录；正式构建、校验值与发布结果以本组日志、清单及工作流为准，不预写未来测试数或发布成功。DG/Vaunix 首触发 P0、有序累计计数、CH2 隔离、停止失败保留占用、未知接受结果不自动重放与 SSG 原生扫描规则继续保留，不自动操作真实仪器。

### 0.7.23 GitHub 正式发行 — 2026-10-28

- 用户明确要求立即推送 GitHub 并发布 v0.7.23，授权创建本版标签与正式 Release，取代本版开发阶段的“不创建标签或 Release”安排。公开下载入口及文件名同步到 [v0.7.23](https://github.com/Rechoncy/Rigol_Generator_GUI/releases/tag/v0.7.23)，保留以下开发记录与历史版本事实。
- 发布采用现有 GitHub 发布工作流：以正式文档提交创建 `v0.7.23` 标签，由标签提交构建、验证并发布 Setup EXE、便携 ZIP、独立 EXE、源码快照、发行说明、SHA-256 和构建清单共七个附件；远端构建及上传结果以实际工作流和 Release 为准，不预写通过结果。
- 正式发布附件的本地副本使用 `dist/published/v0.7.23/`，与已验收的 `dist/local/v0.7.23/` 开发包分开保存，不覆盖旧包；源码提交、字节数、校验值与运行验收按本组正式 `release-manifest.json` 核对。本次只同步发行文档，不更改应用源码、版本号或仪器协议。

### 0.7.23：安装程序 EXE 与保留用户数据的自动升级 — 2026-10-28

用户要求将软件构建为可安装 EXE，后续下载更新后自动安装；有旧安装版时先卸载程序，保留用户数据并在新版本安装后恢复。

- 新增 Inno Setup 安装程序 `Lab-Control-Center-0.7.23-windows-x64-setup.exe`，按当前 Windows 用户安装到 `%LOCALAPPDATA%\Programs\LabControlCenter`，开始菜单与卸载项由安装程序管理。沿用已验证的 Python/Qt/仪器接口载荷，目标电脑无需外部 Python。
- 安装标记固定产品标识、发行格式和数据目录；默认数据为 `%LOCALAPPDATA%\RigolGeneratorControl\data`，与程序目录分开，显式数据目录覆盖仍有效。正常卸载只删除程序及登记的快捷方式，保留独立数据和安装备份，不把用户数据纳入程序文件删除表。
- 安装版更新区优先选择严格匹配版本的 `-setup.exe`，下载完成后重新校验路径、大小与 SHA-256，固定附件元数据后再请求安装。增加默认开启的“下载后自动安装（空闲时）”及手动安装重试；便携 ZIP/独立 EXE 保留下载后手动迁移，避免把独立程序误认成安装器。
- 安装交接不占用仪器队列。设备/采集任务、后台通信、导入和停止清理未完成时，保留原窗口与任务；自动请求等待空闲，关闭自动安装可取消等待。只有主窗口正常关闭被接受后才提交交接，由程序目录外的 Windows PowerShell 工作者等待旧进程完全退出，再启动安装程序；不使用强制杀进程或强制关闭仪器窗口。
- 交接前提交数值编辑并保存当前参数，写盘失败则取消交接、不退出程序。原生 Windows PowerShell 验收复现 UTF-8 无 BOM 中文脚本解析失败，改为生成带 BOM 的脚本；实际 PowerShell 进程已确认等待父进程退出、未提交票据时不能安装，`handoff-acceptance.json` 中两项为 true，且未执行安装程序、联网或访问硬件。
- 安装程序在卸载旧登记版本前调用数据快照：备份所选数据目录内的配置、日志、测量文件与空目录，排除 `updates` 缓存；逐文件字节数和 SHA-256 写入清单，拒绝符号链接、重解析点、无效相对路径及复制不完整。默认备份根为 `%LOCALAPPDATA%\RigolGeneratorControl\installer-backups`，备份失败时不卸载旧版。
- 安装后核对仍存在的同内容数据文件，仅从备份恢复缺失文件；同名不同内容或校验失败保留双方并报告，不覆盖冲突文件。安装失败仍保留独立数据及备份，但不承诺旧程序自动回滚。恢复配置不会开启 RF、扫描或机械运动；数据目录之外的采集文件保持原位置，不列入快照范围。
- 安装程序与应用使用互斥检查防止运行中替换，卸载同样保留用户数据。安装验收使用隔离 AppId、程序/数据/备份路径和虚拟设备，避免操作真实用户安装与实体仪器。源代码快照需包含 `.iss`、构建与交接脚本，安装程序与便携产物的具体内容及验收结果以本组 `release-manifest.json` 为准。
- 实际安装测试暴露并修正旧卸载器路径处理：Windows `UninstallString` 可为带引号的中文/空格路径，必须提取完整可执行文件并核对其所属安装目录；不能简单裁剪引号后把残留参数当路径。旧卸载器的启动进程可能先退出，随后由临时工作进程删除文件与登记项；升级现等待拥有的程序文件和旧卸载登记均清理完成，再安装新版。
- Inno Setup 会重建标准卸载登记键，原先在 `[Registry]` 阶段写入的数据目录与备份元数据可能被覆盖；改为在其标准登记保存后写入并检查结果。用户数据路径按字面值保留，不对路径内花括号再次展开安装器常量，覆盖中文、空格及花括号目录的实际升级场景。
- 安装交接取消写盘失败时，若已经存在提交且无法确认撤回，则保留原进程并阻止未确认退出；保留取消/提交凭据错误，排除磁盘权限或空间问题后重试，不把失败当成功。增加对应生命周期回归，仍不强退进程或绕过设备占用。
- 原生正向交接确认 Windows PowerShell 5 在当前继承环境中无法加载 `Get-FileHash`，导致安装前校验中止；未据此推断特定模块路径的根因。改为 .NET 文件流计算 SHA-256，保留大小及摘要校验。真实 PowerShell 与两个仅写参数回执的测试 EXE 已验证父进程等待、提交许可、含中文/空格/单引号/与号/花括号的路径完整传递、禁止重启参数和安装后以原数据目录重启；未使用真实安装器、注册表或硬件。
- 隔离安装实测完成首次安装、忙时拒绝替换、真实备份失败阻止卸载、旧程序拥有文件清理、用户文件与空目录保持、冻结恢复 CLI 找回缺失文件、安装版启动/自检，以及普通卸载保留数据并按原自定义路径重装。一次独立 EXE 自检创建虚拟设备未完成，补充断言中的原始对话框诊断；随后新构建的目录版、独立 EXE 与 ZIP 自检通过，不据此猜测或修改仪器协议。
- 冻结自检区分安装版的外部用户数据目录与便携版的 EXE 旁 `data/`，不能用便携断言否定正常安装版；默认目录分支增加独立回归。Windows CI 可能以 8.3 短路径提供临时目录，路径比较先规范化为同一实际目录，避免仅因长短路径表示差异误报。
- 隔离验收安装标记支持 `instance_suffix`，测试安装只持有自己的运行/安装互斥锁，并拒绝自动安装生产 Setup；生产安装使用空后缀，既有行为不变。新增 3 项对应回归通过，安装标识、控制器、默认目录及构建等 39 项针对性检查全部通过，不触碰用户正式安装。
- 最新完整源码 unittest 执行 666 项、结果 OK（79.822 秒），其中 1 项符号链接测试因 Windows 链接权限跳过；原有联网更新 71 项全部通过（0.562 秒）。最新源码虚拟自检通过，`installed_update_lifecycle` 七项与原有检查继续保留，网络/硬件访问均为 false；重编译后的冻结与实际安装验收分别以本组清单及对应日志为准，不由源码检查替代。
- 本版针对性回归、完整 unittest、源码虚拟自检、冻结产物及隔离安装/升级/卸载验证记录保存到 `dist/verification/0.7.23/`；实际安装及冻结验收以本组 `release-manifest.json` 为准，不用源码或上一版结果代替。开发阶段交付保存在 `dist/local/v0.7.23/`，后续正式发行另用 `dist/published/v0.7.23/`，保留原开发包与正式附件。
- DG/Vaunix 首触发 P0、有序累计计数、CH2 隔离、停止失败保留占用、未知接受结果不自动重放及 SSG 原生扫描/恢复规则继续保留，本轮不修改仪器协议或自动操作实体仪器。

### 0.7.22：GitHub 更新附件自动下载与校验 — 2026-10-28

用户追加需求：发现 GitHub 新版后自动下载。保留 0.7.21 的异步版本提示，并增加下载；不自动安装、执行或替换正在运行的软件。

- 首页增加默认开启的自动下载偏好，与自动检查分别保存；发现更高正式版并取得可验证的附件信息后启动后台下载，显示进度、取消、显式重试及打开文件夹入口。没有适用附件或有效 SHA-256/大小时保留发布页下载路径。
- 单文件冻结程序选择 Windows x64 EXE，目录冻结程序和源码选择便携 ZIP。仅接受本仓库与目标版本严格匹配的规范附件 URL；保存到当前数据目录 `updates/v版本号/`，完整字节数与 GitHub API 的 SHA-256 均匹配后才标为完成，不覆盖旧包或运行程序。
- 同名现有包先按大小/哈希检查，匹配则复用，内容不同则保留并报错；发布完成文件时不覆盖已有路径。取消或失败尝试清理 `.part`，进程异常退出可能保留临时文件，未完成文件不能标为可用更新。
- 下载工作与仪器队列分开，采用单个后台工作者、30 秒网络等待限制和含代理解析的 10 分钟 GUI 总期限；取消或关闭不 join 原生网络工作，迟到信号按请求代次失效，原工作者结束前不创建更多工作者。TLS 默认验证并沿用系统 HTTP 代理/PAC；下载暂不支持 SOCKS，保留浏览器发布页入口，版本检查仍使用 Qt 代理能力。
- 修复代理兼容缺陷：PAC 可以为 API、附件初始地址和 CDN 分配不同路由，下载现在按实际附件 URL 与允许的 GitHub 重定向目标分别解析代理，不复用 API 域名结果。真实 HTTPS Range 探针经 `github.com` 和 `release-assets.githubusercontent.com` 分别查询代理，返回 HTTP 206、1 字节，2.959 秒，TLS 验证开启；`live-download-range-pac.json` 仅作路径检查，不当成完整 EXE 验收。
- 自动检查/下载偏好使用本机 `update_settings.json`，旧检查偏好保持兼容；设备和任务配置包不包含该偏好或下载附件。下载完成后仍由用户停止任务、关闭旧程序并按原有配置迁移步骤使用新版。
- 修复深层 JSON 偏好解析的 `RecursionError` 未被捕获、可能中断首页启动的问题；损坏偏好按读取失败处理，自动检查/下载均暂停并显示原因，保留手动入口，补充对应回归。
- 最终针对性回归 71 项通过（0.603 秒），含后端 47 项和 UI/设置/启动 24 项。源码虚拟自检通过，下载组七个行为标志及 `verified_ssl_context` 均为 true，TLS 为 OpenSSL 3.0.21，`network_access=false`、`hardware_access=false`；冻结自检另核对 TLS 模块来自包内。真实 HTTPS 传输样本完整下载官方 0.7.20 便携 ZIP：56,293,604 字节，SHA-256 `9f9ba1cbec6872c23b6277923ad6eaa532b56b4eecb9a63601c87a28de15f7c5`，与 GitHub API 一致，38.206 秒；报告 `dist/verification/0.7.22/live-download-check.json`，该独立样本没有解压、执行或使应用降级，也没有操作硬件。耗时仅为本次网络记录。
- 最终完整源码回归 600 项通过（81.031 秒），源码虚拟自检与下载 TLS 检查通过；原有仪器、触发、回读和停止清理回归继续执行，耗时仅为本次记录。
- Windows CI 追加复查：旧 Vaunix 参数恢复测试忽略后台读取期间 `close()` 返回 False，窗口被丢弃后影响紧邻的模拟采集弹出框事件，最小两个测试顺序可复现。仅修正测试，等待恢复读取完成并断言两次关闭成功；同顺序 20 轮 / 40 次测试通过，完整 UI smoke 15 项通过。应用行为及版本保持 0.7.22，较早构建保留在 `dist/local/history/`，重新从干净提交构建对应源码快照。
- 本版回归、源码虚拟自检及产物验证证据统一放入 `dist/verification/0.7.22/`；本地开发包保存到 `dist/local/v0.7.22/`，冻结自检和普通启动实际结果以同组 `release-manifest.json` 为准。原 `dist/local/v0.7.21/`、其他开发包和正式发行附件分别保留；本轮不创建标签或 GitHub Release。
- 保持 DG/Vaunix 首触发 P0、有序累计计数、CH2 隔离、停止失败保留占用、未知接受结果不自动重放及 SSG 原生扫描恢复规则。默认自动测试不访问 GitHub、不枚举或连接实体仪器，下载验证使用受控回复与临时目录。

### 0.7.21：GitHub 正式版联网检查与提示 — 2026-10-28

用户需求：首页自动检测 GitHub 是否存在更高版本并提示，源码与便携 ZIP/EXE 使用相同实现。

- 新增独立更新服务，通过固定公开仓库的 HTTPS `releases/latest` 读取发布元数据，严格验证正式版本并按数字比较；发布页地址由已验证版本标签构造。草稿、预发布、裸标签和 main 提交不作为正式更新，不提示降级。
- 使用 Qt 异步网络，不占用仪器工作队列；单请求防重复、约 15 秒期限和回复大小限制，系统代理及默认 TLS 校验保留。网络错误、限流和无效元数据作为独立更新状态报告，无需账户令牌，不上传设备或实验配置。
- Qt 6.11.2 的异步 HTTP 入口仍可在 GUI 线程同步读取 Windows 系统代理，PAC/WPAD 内部 `WinHttpGetProxyForUrl` 可能阻塞。受控复现中 10 ms 界面定时器延迟至 236 ms，25 ms 期限也不能及时处理；改为独立守护线程解析代理，GUI 侧总期限及请求代次使超时或关闭后的结果失效，原生解析未结束时禁止创建更多解析线程。固定代理只设在更新管理器，避免重复 PAC 查询或影响其他连接。实现核对见 Qt 官方[HTTP 源码](https://raw.githubusercontent.com/qt/qtbase/v6.11.2/src/network/access/qnetworkreplyhttpimpl.cpp)与[Windows 代理源码](https://raw.githubusercontent.com/qt/qtbase/v6.11.2/src/network/kernel/qnetworkproxy_win.cpp)。
- 真实 HTTPS 检查发现 PyQt 回复在 EOF 的 `read()` 可为 `None`，直接 `bytes(None)` 会抛 `TypeError`；修复为按空读取处理，并用回归覆盖。真实公开元数据检查成功返回正式版 0.7.20，耗时 1.475 秒，正确识别本地 0.7.21 无需更新；没有访问实体仪器，报告为 `dist/verification/0.7.21/live-update-check.json`。
- 首页底部增加当前版本、手动检查、自动检查偏好和非模态新版提示；用户显式点击才打开发布页。普通交互启动约 3 秒后首检，运行中每 6 小时再检；自动偏好保存为当前数据目录 `update_settings.json`，与设备配置迁移事务分开。
- 程序不自动下载或安装，沿用新目录解压和配置备份迁移。默认源码测试、冒烟与冻结自检不访问真实 GitHub，也不连接实体仪器。
- 针对性回归 34 项通过（0.233 秒）：服务 21 项、UI/设置/启动及关闭流程 13 项；源码虚拟自检通过，`github_update_check` 的七个功能/TLS 验证标志均为 true，`network_access=false`、`hardware_access=false`。验证证据放入 `dist/verification/0.7.21/`；完整回归与冻结产物必须使用本版实际记录，不沿用旧版验收。开发产物保存到 `dist/local/v0.7.21/`，冻结自检和普通启动结果以该组 `release-manifest.json` 为准，保留原有正式附件和开发包。
- 最终完整源码回归 563 项通过（93.067 秒），源码虚拟自检再次通过；保留原有仪器及停止清理回归。耗时仅为该次运行记录，不用于推断硬件或网络性能。
- 保持 DG/Vaunix 首触发 P0、有序累计计数、CH2 隔离、停止失败保留占用、未知接受结果不自动重放及 SSG 原生扫描恢复规则。本轮不创建标签或 GitHub Release。

### 0.7.20 GitHub 正式发行 — 2026-10-27

- 按用户要求通过 `v0.7.20` 标签正式发行，更新 README、使用说明、Newport 说明及便携运行说明中的正式下载版本、文件名和发行状态；保留以下本地开发记录及旧版交付包。
- 标签流程从对应提交构建 Windows x64 便携 ZIP 和单文件 EXE，执行冻结自检及完整回归，全部成功后才发布同组附件。源提交、运行时、依赖、内置 Vaunix DLL 与三类冻结检查由 `release-manifest.json` 记录，不以先前开发包的验证替代正式标签验收。
- 发布前的源码完整回归 529 项通过（本地日志 1502.036 秒，GitHub Windows CI 56.047 秒），源码自检与本地三类冻结检查通过；这些是各次运行记录，不构成实机或跨机器性能结论。新标签构建的实际结果以正式附件清单及发布工作流为准。
- 正式附件本地副本使用 `dist/published/v0.7.20/`，核对同组 SHA-256、标签提交和源码快照。原 `dist/local/v0.7.20/` 开发包、`dist/published/v0.7.18/` 正式附件及其他历史包保留，不覆盖已有文件。
- 相对上一正式版 v0.7.18，本版带入 0.7.19 的 DG4000 快速重连快照失效修复及 0.7.20 的 Newport 状态、手动使能和停止恢复；未操作实体仪器，不宣称现场原始故障已确认或实机恢复。详见[发行说明](../release/NOTES-0.7.20.md)。

### 0.7.20：Newport 波片架状态与手动恢复 — 2026-10-27

- 用户反馈点击归零后反复出现 NOT REFERENCED 提示且无法操作，现场状态码暂不可提供。核对 SMC100CC 官方状态机：`OR` 仅接受于未建立参考且无硬件错误的状态，READY 本身不能重复寻原点；DISABLE 使用显式有地址 `MM1` 恢复使能。没有把未确认的现场状态推断为某种故障，也未操作真实仪器。
- 纯虚拟最小复现区分四类问题：普通 READY 归零拒绝后本来仍能定位，但旧路径额外发 `ST` 并把位置显示为读取失败；后台任务尚未开始即被线程池拒绝时，完成标志可能遗留未置位并阻止关闭；手动运动异常且停止失败时仍无条件释放占用；设备窗口手动连接在尚未连上时先申请仅允许已连设备的租约而被拒绝。修复范围以这些软件路径和协议状态为依据。
- 状态展示增加中文、十六进制码和操作指引；区分 `OR` 寻机械原点、READY 下绝对定位 0° 和 DISABLE 下 `MM1` 恢复使能。新增状态前置拒绝类型，携带原状态，不对从未发送的运动补发停止，也不把可只读确认的位置误标成通信失败。`0x10` ESP 配置错误保留专门说明，不盲目寻原点。
- 手动使能仅由用户点击，检查适用状态后发送一次本地址 `MM1`、检查命令错误并回读 READY，不发送广播、复位、寻原点或定位，不重试结果不明确的命令。MM1 会把设定点置于当前读到的位置并恢复电机励磁/控制环，不能承诺机械完全无微动。
- 手动停止未确认时保留原 owner、设备租约和清理待确认状态，阻止新运动、断连及关闭；显式停止重试必要时由原 owner 重连，仅停止和核对状态，不重放原 `PA`/`OR`/`MM1`。线程池拒绝真正未开始的后台任务时恢复完成标志，不能用这个恢复冒充实际清理成功。控制器扫描路径原有 NI/运动清理占用保护保持。
- 互审继续核对 ST（手册印刷 72）：未参考/CONFIGURATION 不接受 `ST`。停止前用只读 TS 确认状态，可寻原点的未参考状态或配置状态在无硬件错误时直接按静止确认，不发送不适用的 ST；ESP 配置错误、未知状态或非零错误仍不能清理成功。JOGGING 按厂商流程退出，不在未接入 JD 协议时承诺通用停止能够退出所有点动状态。
- 最终完整源码回归 529 项通过，本次日志耗时 1502.036 秒；新增状态驱动回归 18 项和 Newport 窗口 26 项通过（窗口新增 14 项），共新增 32 项回归。耗时只记录本次运行，不作为实机性能结论。源码虚拟自检通过，`newport_manual_recovery` 七项检查全部为 true，`hardware_access=false`；READY、未参考和 DISABLE 的 1180×760 默认窗口截图验收可读。完整日志、复现和源码报告在 `dist/verification/0.7.20/`；目录、单文件与 ZIP 解压后的冻结验收须以本版构建清单逐项确认。
- 保持 DG/Vaunix 首触发 P0、有序累计计数、CH2 隔离、停止失败保留占用、未知接受结果不自动重放，以及 SSG 自身原生扫描与恢复规则。版本为 0.7.20 本地开发构建，正式 Release 保持 v0.7.18，不创建新标签或 Release，不覆盖历史交付包；实际验收见[本版说明](../release/NOTES-0.7.20.md)。

### 0.7.19：DG4000 共享连接重连后的回读缓存 — 2026-10-27

- 独立虚拟复现：成功回读后，在两次界面同步之间由共享连接管理器断开并重连，连接代次从 1 变为 3；虚拟仪器改为新频率，界面仍保留上一连接的频率和回读时间，且状态同步没有新增 I/O。既有回归只覆盖尚未完成的排队/迟到结果，没有覆盖已经完成的缓存。
- 按回读快照所属连接代次检查缓存；快速重连即使没有被界面观察到中间断开状态，也会清空 CH1/CH2 的频率、幅度、输出和回读时间。新连接上启动的回读同步其所属代次，避免定时状态同步将新请求误作旧连接结果；旧连接排队请求和迟到结果保护继续保留。
- 这项缓存状态核对仅读取短状态锁下的本机连接代次，不查询仪器、不自动回读或重连，不修改通道参数、身份恢复规则、首触发 P0、有序计数、停止失败占用或未知接受结果不重放边界。
- DG 专用回读针对性回归 23 项通过（6.140 秒），新增两项分别覆盖已完成缓存跨快速重连清空、新代次待处理回读在状态同步后仍可显示。修复前最小复现失败日志为 `build/dg-readback-quick-reconnect-repro-0719.log`。完整源码回归 497 项通过（71.397 秒），源码虚拟自检成功；`dg_readback_connection_generation` 的三项检查全部为 true，`hardware_access=false`。三类冻结产物验收结果另记于[0.7.19 说明](../release/NOTES-0.7.19.md)及本版清单，不以源码结果替代冻结验收。本轮未操作实体仪器。
- 0.7.19 仅生成本地便携 ZIP/EXE 与同组源码快照、清单和校验值，并按维护授权推送源码；不创建标签或 GitHub Release。正式下载仍为已发布 v0.7.18，旧开发包及正式附件保留。

### 0.7.18 GitHub 正式发行 — 2026-10-27

- 按用户要求通过 `v0.7.18` 标签正式发行，更新 README、总使用说明、SSG 说明及便携运行说明中的下载版本、文件名与发行状态。保留以下本地开发阶段记录和旧版交付包。
- 标签发布流程从对应提交构建 Windows x64 便携 ZIP 与单文件 EXE，执行冻结自检和完整回归后才上传 Release 附件；源提交、依赖、内置 Vaunix DLL 及各项冻结运行结果由同组 `release-manifest.json` 记录。发布前已有源码完整回归 495 项通过（69.579 秒）、源码自检及本地打包自检，不能代替新标签构建的验收。
- 正式发布附件的本地副本使用 `dist/published/v0.7.18/`，与原 `dist/local/v0.7.18/` 开发构建分开保存，核对同组 SHA-256、标签提交和源码快照，不覆盖已有文件。
- 本次正式版同时带入 0.7.16 的 NI 记录/清理修复、0.7.17 的 DG4000 双通道回读和 0.7.18 的 SSG/Vaunix 回读；无实体仪器验收或新增实机性能结论。详见[发行说明](../release/NOTES-0.7.18.md)。

### 0.7.18：SSG 与 Vaunix 频率、功率及 RF 回读 — 2026-10-27

- 核对项目全部六类设备：DG4000、SSG 和 Vaunix 是本次频率/幅度回读的适用信号源；NI 在项目中只实现采集/计数，Newport 已有位置/运动回读，通用 SCPI 无固定型号语义，不猜测其命令。用户说明增加范围对照表。
- 将独立的手动回读显示扩展到 SSG 和 Vaunix，读取频率、绝对功率及 RF 开关并显示本机完成时间。结果与待应用编辑和持久化参数分开，失败或断连使旧显示失效；不以读取失败触发参数重放。
- SSG 按普通 C01A 的 `:FREQuency?`（Hz）、`:POWer?`（固定 dBm）、`:OUTPut?`（0/1）实现纯三查询，6000A/-V 官方手册复核相同基础头；不追加 ESR、扫描或调制查询，不改变扫描风险证据。命令页码见[SSG 开发说明](SIGLENT_SSG_DEVELOPMENT_CN.md#73-专用参数回读0718)。
- Vaunix 使用 SDK `GetFrequencyEx` 的 10 Hz 编码和 `GetAbsPowerLevel` 的 0.25 dB 编码读取绝对功率，并读 `GetRF_On` 及句柄状态；明确区分 `GetPowerLevel` 的相对衰减。新路径不调用 setter、连接恢复或查询重试，SDK/设备锁保证整组不穿插本程序点写入。
- 源码虚拟自检复现并修复 Vaunix 重连后首次点击的竞态：设备连接代次已更新、界面定时同步尚未执行时，新请求若仍保留旧的界面观察代次，会被随后的状态同步误判为旧结果。开始新请求时同步观察代次，同时保留真正旧请求的失效检查；新增最小回归先失败后通过，诊断保存在 `build/vaunix-readback-reconnect-repro-0718.log`。
- 三类信号源均将回读放在后台、与实际写入串行，不增加每点查询或自动轮询。按需查询会占用通信时间，保持 DG/Vaunix 首触发 P0、有序积压、停止失败保留占用、CH2 隔离以及 SSG 自身原生扫描与恢复规则。
- 完整源码回归 495 项通过（69.579 秒）；新增 30 项专用回读回归（SSG 14、Vaunix 16），覆盖纯查询、原生单位、异常整组失效、连接更换/迟到结果、慢调用、任务占用及排队停止边界。源码虚拟自检通过，新增 `siglent_output_readback` 与 `vaunix_output_readback` 的六项检查全部为 true，`hardware_access=false`；1180×760 默认窗口截图确认两个回读区的三张状态卡片可读。冻结构建的逐项实际运行结果以本版发行清单为准。
- 版本为 0.7.18 本地开发构建，实际测试、源码自检和冻结产物的证据保存在本版说明、发行清单与 `dist/verification/0.7.18/`；公开 Release 仍为 v0.7.15，保留历史产物，不自动创建标签或 Release，未操作实体仪器。详见[本版说明](../release/NOTES-0.7.18.md)。

### 0.7.17：DG4000 双通道频率与幅度回读 — 2026-10-27

- 按用户要求新增 DG4000 仪器参数的专用回读入口，在“通道与波形”页底部“仪器频率与幅度回读 · 手动快照”中显示 CH1、CH2 的频率、幅度、当前幅度单位、输出开关与回读时间；“总览”提供同名“回读频率 / 幅度”快捷按钮。回读结果与待应用编辑值分离，不覆盖持久化参数控件。
- 读取只发送明确带通道号的查询，在共享 SCPI 事务内顺序完成，不改变频率、幅度、幅度单位、负载、输出或耦合。幅度沿用仪器实际 VPP/VRMS/DBM 单位，不根据波形或假定负载转换。
- 驱动新增 `read_output_parameters(channels=(1, 2))`，返回类型化 `DG4000OutputReadback` 元组。每通道读取 `VOLT:UNIT?`、`FREQ?`、`VOLT?`、`OUTP?`，最后再次读取单位；单位变化、无效数值或连接代次变化均丢弃整组，不部分更新。全部查询禁止自动恢复连接。
- 手动后台读取不增加自动轮询或 NI 每点查询；触发/联动运行时可按需查询一次，共享会话将查询与点写入串行化。读取期间占用一段通信时间，不作为性能无影响的承诺。
- 回读失败、断连或无效回复不保留为“当前”值；不以回读失败为由自动重连，避免使已布防写入器的连接代次失效。双通道回读是顺序的参数快照，不代表原生扫频/调制瞬时信号或端口电气测量。
- 通道页改为可滚动布局，避免新增回读区挤压参数输入框；总览快捷按钮定位到回读区。虚拟会话的连接代次改用短状态锁，点击回读时不等待已有触发事务的 I/O 锁。
- 完整源码回归 465 项通过（63.479 秒），源码虚拟自检通过，新增 21 项只读回读和异步界面回归。既有联调测试补充等待前次手动操作的 finished 回调，再启动触发任务，保留应用本身的启动占用保护。
- 冻结自检新增 dg_output_readback 的七项回读检查，目录、单文件与 ZIP 解压的逐项实际结果、源提交和 SHA-256 由本版发行清单及 `dist/verification/0.7.17/` 记录。版本为 0.7.17 本地开发构建，公开 Release 仍为 v0.7.15；保留 .15/.16 历史产物，不自动创建标签或 Release，未操作实体仪器。详见[本版说明](../release/NOTES-0.7.17.md)。

### 0.7.16：NI 模拟采集写盘异常与停止清理 — 2026-10-24

- 持续检查发现可复现缺陷：连续记录先增加 saved_samples 再 flush，刷新失败时界面可能误报已保存；异常路径再次 close/flush 失败会抢先抛出，使采集状态仍显示 RUNNING。文件 close 前的 flush 失败还可能跳过底层 close。
- 保存计数改为整块写入并成功刷新后提交。写入/刷新失败明确发布 ERROR，并保留原始错误；清理继续尝试 reader.stop 与文件 close，未确认关闭的句柄保留供后续显式停止重试。失败块可能已部分进入文件，不自动重写或假定完整。
- 模拟采集控制器将“错误状态”和“资源已经静止”分开：跟踪启动、读取、清理和底层资源，停止超时或清理失败不能标 STOPPED 或丢弃引用。未静止时禁止 start/clear；显式 stop 可重试。快照增加 revision 与 cleanup_pending，成功接收点数与成功保存点数分别保留。
- NI 模拟输入驱动在 Task.close 失败时保留原 Task，后续停止继续清理，避免提前忘记仍可能占用硬件的任务。
- 进一步用已安装 nidaqmx 1.6.0 的实际 Task.close 方法及无硬件 fake interpreter 复现：close 在 native clear 报错后仍将 _handle 置空，下一次 close 只警告后返回。仅保留 Python Task 仍会把二次空操作误认为清理成功。analog/counter 驱动因此记录“原生清理未确认”，继续保留任务与占用，不恢复或重用旧句柄；需在 NI MAX/驱动层核对资源后重新启动软件。仍保有有效句柄的关闭失败继续允许显式重试。
- NI 独立采集停止交给后台执行；清理未完成时保留控制器、窗口和设备租约，提供重试，迟到回调不能释放新任务占用或覆盖新状态。相关使用说明同步解释保存数、失败文件和恢复步骤。
- 同步修复独立 NI 计数停止失败时提前丢弃任务/占用，以及 Newport 旋转任务退出时 counter/AI 清理失败后提前释放租约的路径。保留清理标记与原对象，后台显式重试确认后再释放，不自动重启任务或重放运动。
- Newport 运动 STOP 未确认或状态未知也保留清理标记与双方租约，显式重试仅停止/状态确认，不重放 MOVE。模拟采集观察者还承担 rotation.csv 块观测日志，回调异常必须进入 ERROR 并首次清理，不能作为普通 UI observer 静默吞掉；失败清理不会被错误回调反复自动重试。
- Newport 原扫描线程已结束且断连时，停止入口显示“重连并停止 / 清理”，由原租约所有者在后台恢复连接后仅 STOP/状态确认；不重新归零、定位或恢复扫描，不把旧位置缓存作为新回读。
- 完整源码回归 444 项通过（58.546 秒），源码虚拟自检通过，新增 38 项异常与生命周期回归。新 UI 测试统一通过 create_application 初始化全局滚轮保护，避免单独创建 QApplication 污染后续回归。
- 打包自检新增 analog_cleanup_retry，覆盖关闭失败、占用保留、清空拒绝、显式重试、不自动重放和实际 nidaqmx 原生句柄丢失保护。冻结产物的逐项实际结果和 SHA-256 由本次构建的独立发行清单及 `dist/verification/0.7.16/` 记录，未操作实体仪器。
- 版本更新为 0.7.16 本地开发构建，保留 0.7.15 已发布说明与附件，不自动创建新标签或 GitHub Release。详见[本版说明](../release/NOTES-0.7.16.md)。

### 0.7.15 GitHub 正式发行 — 2026-10-23

- 按用户要求以 `v0.7.15` 标签发布正式版本，同步 README、便携运行说明及本版发行说明中的交付状态；此前本地构建阶段的记录保留。
- 标签工作流从已提交源码重新构建便携 ZIP、单文件 EXE 和源码快照，执行三种打包运行自检、Windows 正常启动验收及完整回归，通过后发布 GitHub Release 和 SHA-256 清单。
- 将实际发布的同组附件保存到本地 `dist/published/v0.7.15/`，按发行清单核对版本、源提交、内置 DLL 和文件散列；原 `dist/release/` 的历史构建保留。虚拟验收不代表实体仪器已验收。

### GitHub 同步与持续自动检查 — 2026-10-23

- 同步 0.7.12 至 0.7.15 的源码、测试、使用说明和开发记录；本地 0.7.15 完整回归为 406 项通过，便携目录、单文件 EXE 与 ZIP 解压后验收通过，未实机验证。
- 新增 `.github/workflows/ci.yml`，主分支推送、PR 和手动运行均在 Windows x64 / 官方 Python 3.13 下安装锁定依赖，执行完整回归和源码虚拟设备自检。测试失败仍执行自检并上传日志，取消已被新提交替代的旧检查。
- 普通 CI 不运行完整 PyInstaller 构建；现有标签发布流程继续独立构建和验收两种便携格式。新增自动检查说明，后续只对可复现的问题和有依据的优化提交修复，保留硬件未验收边界。
- 首次远端执行发现 GitHub 不允许在 job 级 env 中引用 runner 上下文，导致校验阶段失败且未启动测试；改为首个步骤读取 RUNNER_TEMP 并通过 GITHUB_ENV 传递目录，诊断收集也保留初始化失败的兜底。
- 修正后 GitHub Windows 回归 406 项及源码虚拟自检通过。针对远端 Node.js 20 弃用注解，核对官方稳定发行和迁移说明后同步升级 CI/发布工作流的 checkout、setup-python、artifact 组件至原生 Node.js 24 版本；保留现有压缩包上传与按名称下载行为。

### 0.7.15：数值精度、DG 参数语义与整批输入校验 — 2026-10-23

- 修复 DG、跨设备和 Vaunix 可编辑点表固定 12 位有效数字造成的精度丢失；共享 roundtrip_number 使用最短浮点往返格式，DG finite_number 同步用于 SCPI 序列化。`100000000.000001` 与 `100000000.000002` Hz 两点在表格及 DG 命令中保持不同；JSON 原格式不变，不承诺任意精度。Vaunix 仍采用 10 Hz 频率编码和 0.5 dB 实际功率网格。
- 对照原 CHM 的 VOLT/ASK 单位说明，基本波、幅度触发和 ASK 命令均显式附加 VPP；不通过逐点切换单位补救。输出相位和 PSK 相位统一拒绝 0–360° 之外的值，不隐式折返。
- 根据官方四型号波形表校验 SIN/SQU/RAMP/PULS/USER 频率与 1 μHz 最小值；各型号范围见用户手册及专项说明。噪声带宽不作为 FREQ 上限，未知型号不保证完整规格校验。每次 prepare_trigger 在 NI 计数开始前查询一次耦合，CH1/CH2 各读取一次 FUNC? 并保存波形快照；每点按该快照校验，仍零逐点查询、一次 write 且不提前下发 P0。面板或其他应用改变波形后须重新布防。
- DG 手动自动恢复连接时核对型号与序列号，变化则拒绝继续发送旧配置。用户核对后可重新读取身份或断开重连确认新身份；显式 OFF 免耦合查询，但不绕过身份错配。任务写入器仍须在连接重建后重新布防。
- Vaunix 输出、扫频与完整序列将全部输入、时间及 SDK 编码/量化校验移到首次设置之前，真实/虚拟一致。无效输入零写入；通信故障仍可能部分执行，不把预检视为设备事务回滚。
- VirtualScpiSession 缓存连接/身份使用独立短锁，消除手动会话与 manager.info 反向取锁导致的冻结。QThreadPool 拒绝派发启动/停止时正确恢复状态；不自动重发，停止未派发成功保留当前任务及占用供重试。
- 完整源码自动回归 406 项通过（55.936 秒），源码自检通过。DG 自检新增 one_coupling_query_per_run、waveforms_read_once_per_channel、amplitude_vpp_explicit、microhertz_points_preserved 均为 true，DG/Vaunix/SSG 恢复检查通过。编译产物的独立运行结果以本版 release-manifest.json 为准；未连接实体仪器，也未新增实机时序结论。
- 文档同步至 0.7.15 本地构建，未发布 GitHub Release。保留 .12/.13/.14 历史结果和 0.7.12 本机模拟基准。
- 最终复核补齐 FUNC? 的 PULSE/NOISE/HARMONIC/CUSTOM 及手册内置任意波返回名称；共享驱动保留原连接身份，直接步进和重新布防同样拒绝身份错配，新增两项回归。

### 0.7.14：资源别名、启动交接及 Vaunix/日志边界补查 — 2026-10-23

- 修正 DG/Vaunix 启动 CallTask 仍排队或回调尚未完成时点击停止的交接：只 request_stop 并保留 pending cancel，等指定 start task finished 后才提交 stop。启动/停止/错误回调绑定 controller/task 身份，迟到旧回调不能清除新控制器或释放新租约。
- Vaunix 手动 submit 在提交与后台执行时双 guard，并在设备 transaction 内执行；运行任务不接受手动命令插入。真实设备缓存状态改用短 status 锁，manager.info 不再为读取缓存而等待 SDK 长调用，实际硬件操作继续串行锁保护。
- DeviceConnectionManager 对 DG4000/SSG/Generic SCPI 同一规范化资源键统一别名租约；禁止多记录同时连接，repository 新保存跨 kind 重复拒绝，旧列表读取保持兼容。connect/disconnect 增加过渡 reservation，阻止检查与 I/O 之间的别名连接/NI 任务获取；close_all 拒绝活动占用和连接过渡。
- 首页编辑/删除必须尊重 window.close() 拒绝，不能提前移除 open_windows 或设备记录，保留仍在执行的窗口与租约跟踪；Generic SCPI 的 raw CallTask 未返回时也拒绝关闭并保留任务。
- SSG 窗口持有自身 native lease 时，首次连接和停止恢复使用 manager.connect(record, owner=self.owner) 的精确当前记录授权。首页或同资源别名不得借此为运行扫描重连；保留恢复后回读状态和现场重新布防的操作边界。
- Linkage 先提交真实 device_results，全成功才增加 applied_count，然后写 CSV。日志失败停止后续点，保留本点全部/部分执行及原设备错误，不因缺日志重放；已有空 CSV 首次写入补表头。
- Vaunix real/virtual prepare_trigger 绑定 connection_generation；断开/重连后旧 writer 在 SDK 设置前拒绝，整点预验证拒绝 empty/CH2/不支持及越界参数。任务 setter 失败只调用一次；StartSweep(True)、非 STOP 的 StartSequence、SaveSettings 不重试，普通 setter/读取和 STOP 保留既有短暂错误重试。
- 首页后台探测通过 manager.probe 协调资源，已连接记录复用缓存身份；探测期间的连接请求以集合合并，完成后仅提交一次连接。创建虚拟实验室不先探测再连接，避免两个后台会话竞争。补充旧测试环境隔离和 20 次重复请求合并回归。
- 验证：382 项完整自动回归通过（52.372 秒），源码自检通过，涵盖 DG CH2 隔离、Vaunix 25 个累计边沿/连接代次失效和 SSG 断线停止恢复。目录包、单文件 EXE、ZIP 解压后检查及正常 Windows 启动的实际运行证据另存 release-manifest.json；这些检查不替代实机验收。
- 文档同步至 0.7.14 本地构建，未发布 GitHub Release。历史 .12/.13 测试和基准保留，未进行实体仪器操作或新增实机性能测量。

### 0.7.13：触发任务停止、取消与状态交接完善 — 2026-10-23

- 补查 0.7.12 停止边界：旧实现可能在写线程仍阻塞或 NI 清理失败时丢弃控制器/释放设备。新增共享 ControllerLifecycle，is_quiescent 同时核对启动检查、monitor、writer 和 NI 清理，成功结束后才释放；超时或清理失败保持控制器与租约，UI 禁止重启/关闭并提供“重试停止”。
- 启动预检查或 counter.start 执行期间取消，停止等待在后台进行；先等待启动调用返回，再清理可能部分打开的 NI 任务，取消后不创建写线程。Qt QThreadPool 对应的 Python _DummyThread 不能 join，改用 Condition 和启动完成标志等待，常规 monitor/writer 仍等待实际退出。
- DG prepare_trigger 返回的专用 writer 绑定 connection_generation，下发前在 SCPI 事务锁内核对；断开或连接恢复使旧耦合检查失效，拒绝旧 writer 继续写点，要求完成停止并重新布防。不自动恢复旧积压、不增加逐点硬件查询。
- Trigger/Linkage 快照增加递增 revision；SnapshotBridge 同时约束会话、快照次序及累计计数，防止旧 RUNNING 覆盖新错误、计数回退或不同任务快照混入。
- 严格顺序跨设备下发在下一设备发送前检查停止；已进入 VISA 的当前操作不能强制撤回，返回后不继续剩余设备。尚未全部完成的点以 partial_stopped 写入 CSV，保留已执行部分且不增加 applied_count；通信失败仍为 partial_error，全部已成功返回的点可计 complete。
- 拒绝 NaN/Infinity/非正轮询周期，校验设备执行顺序非空、唯一并与参与 writer 一致。同步使用说明、专项核对和发行文档；保留 0.7.12 模拟基准与历史测试记录，未新增实机性能结论。
- 验证：本地全量回归和 0.7.13 源码自检通过，自检新增 quiescent_after_stop / ordered_snapshot_revisions / reconnected_writer_blocked_without_io 均为 true。编译产物实际运行证据记录于 release-manifest.json，与源码及实机验收分开；未进行实体仪器操作。

### 0.7.12：DG4000 + NI 单参数触发提速与通道核对 — 2026-10-23

- 用户确认使用 DG4000 + NI 单参数步进，要求提速并检查 CH2 对 CH1 的影响。单参数原本只有一次 VISA write，合包本身没有收益；发现 Windows CPython 3.13 上 Event.wait(0.002) 实际平均约 15.5 ms。
- 新增 poll_waiter.py，在 Windows CPython ≥3.11 使用高分辨率 sleep 和最多 5 ms 切片；其他环境仍用原等待。不修改全局系统时钟，不忙等，不改变累计计数或丢弃触发。相同请求等待均值约 2.24 ms；模拟 5 ms 通信时单触发至 write 返回约 12.07→6.71 ms，均为本机模拟。
- DG4000 原生扫频/脉冲串页面从硬编码 SOUR1 改为各自选择、保存 CH1/CH2；点击时固定通道，异步执行不跟随后续选择变化。普通波形/调制/步进本来已使用显式通道头，未发现直接 CH2→CH1 写错。
- 对照本地 CHM 确认 :COUP:STAT? 总查询返回 FREQ:OFF,PHASE:OFF,AMPL:OFF。typed 配置及任务布防前检查耦合，启用或未知则拒绝，不自动修改全局开关；手动配置重连后重新检查。显式单通道输出 OFF 仍可使用。
- prepare_trigger 在 NI 启动前完成所有设备检查，返回任务专用写入器；每点不重复查询、不重连重放，传输失败不误计完成。多参数点一条分号消息且每项都带绝对 SOUR<n> 头；任一不合法值在写入前拒绝。软件完成仅表示 VISA write 返回，不表示射频输出已稳定。
- DG 手动操作提交及执行前双检设备租约，在同一 SCPI 事务锁内执行，避免全局/其他通道命令插入任务。UI SnapshotBridge 约 20 Hz 合并显示，不每触发排队 Qt 事件；终态、会话和计数回退受保护。外部 observer 和跨设备 CSV 仍逐点记录。
- 全量 307 项回归通过；新增覆盖等待、桥、通道 UI、CH2 五类参数/100 个累计边沿、耦合拒绝、重连复检、点传输失败和多设备预检查失败。冻结检查增加 CH2 25 次触发、CH1 全状态不变及拒绝耦合布防。说明见 DG4000_TRIGGER_AUDIT_CN.md；未实机验收。

- 补查将跨设备启动的耦合/NI 检查移到后台，主线程保持响应；启动前排队或预检查期间取消后不再布防，计数器打开期间取消则关闭计数器，不启写线程。关闭窗口须等待后台完成，保留租约和回调；新增 Qt 阻塞检查/取消回归。

### 0.7.11：便携 ZIP 和单文件 EXE 内置 Vaunix DLL — 2026-10-10

- 用户已将 `vnx_fmsynth.dll` 放在项目主目录并要求直接封装。核实文件为 Windows x64 PE32+ DLL，大小 130048 字节，SDK 版本 `0x010F`（1.15），SHA-256 为 `53545d870d13a3504e975f1070a5ebd4bf9371112ad5d5ba0c4aa47bc63ee3ba`。
- `tools/build_release.py` 自动选取主目录 DLL，显式 `--vaunix-dll` 可覆盖；不存在默认文件时允许不含 DLL 的构建，显式路径缺失则报错。打包前校验 AMD64、PE32+ 和 DLL 标志，拒绝其他位数/架构及损坏文件，清单保存相对包内路径、大小与校验和。
- 沿用 PyInstaller spec 的 `vendor/vaunix` 二进制入口和现有冻结路径搜索；同一次分析同时生成目录包和单文件 EXE。目录包内位置为 `_internal/vendor/vaunix/vnx_fmsynth.dll`，单文件内置资源运行时自动释放，无需外置 SDK 或环境变量。
- 驱动拆出只加载/绑定接口的 `VaunixLmsApi.load_library`，正式连接继续在共享锁内设置真实模式；冻结自检只验证全部驱动接口、包内路径、原文件校验和及 SDK 版本，不枚举 USB、不连接或操作实体仪器。
- 新增 4 项回归，覆盖自动包含/显式覆盖、缺失路径、x86/ARM64/EXE 拒绝、损坏文件以及加载检查不访问硬件；全量 273 项通过。目录包、单文件、ZIP 二次解压自检和 Windows 普通界面启动检查通过，源代码与文档同步。
- 本地发行产物保存于 `dist/release/`，解压版位于 `dist/portable/`，验证证据位于 `dist/verification/0.7.11/`。厂商 DLL 不收入源码 ZIP；重新构建需提供主目录文件或显式路径。未实机验证。
- GitHub 发布准备：提交主目录 DLL 以便远端构建；原始厂商 PDF 留在本机。修正 Shell 快捷方式测试按同一文件比较，兼容 Runner 的 8.3 TEMP 别名。发布工作流在已有完整附件时保留上传结果，避免重复创建 Release；正式产物重新从发布提交构建，清单记录其提交身份。

### 0.7.10：取消输入框滚轮改值 — 2026-10-10

- 用户反馈鼠标停在输入框上滚动页面会改变数值。新增 ui/input_behavior.py 的全局 InputWheelGuard，在 create_application 中安装，覆盖所有设备、联动窗口及动态控件。
- 数值框和内部文本区域不通过滚轮改值，收起的单位/参数下拉框不通过滚轮切换；已有焦点同样拦截。展开下拉列表保留滚动，键盘编辑/方向键与点击增减按钮保持原功能。
- 单纯忽略事件会使输入框上的页面滚动停止，改为复制位置、滚动量、阶段、方向与指点设备，将事件转交最近 QAbstractScrollArea 的 viewport 后消费原事件；不修改 QWidget 或硬件参数。
- 应用退出前通过 atexit 显式解除全局过滤器，保证 Python 回调先于 Qt 销毁结束；完整回归曾在测试结束后异常退出，加入退出清理后正常返回 0。
- 新增 3 项真实 Qt 事件回归，全量 269 项通过。冻结自检逐项覆盖六台虚拟设备窗口的数值框及下拉框，验证原值不变。源码、发行说明、使用说明与构建包同步更新，无实机操作。

### 0.7.9：STEP/LIST 独立页面与底部状态卡片 — 2026-09-28

- 用户要求源码同步修改、预览移到底部并参考 RIGOL/NI 展示、分开触发步进与列表扫描。修改 Python 源文件后统一构建，保留先前通信锁修复。
- 新建两页，各自保存触发及扫描参数；STEP 起止/点数不与 LIST 表格混放。复用 metric_card，底部四卡显示接收、积压、当前频率和幅度，配置区独立滚动。
- 一个共用仪器预览随切页移动，不复制硬件状态、不发 SCPI、不增加轮询。布防和单次检查页面配置与已应用配置匹配，防止跨页误启动。
- 旧共用扫描参数一次迁移到 LIST 独立键，STEP 与列表数据保持。新增 4 项回归，全量 266 项通过；冻结自检增加页面/底部面板与 LIST 启停验证。未实机验收。

### 0.7.8：当前值慢查询阻塞界面 — 2026-09-28

- 用户补充旧版读取当前值会卡死。复现后台 query 持通信锁、主线程定时读取 is_connected 等待该锁的路径；0.7.7 的命令替换没有修复此问题。
- 状态/身份缓存改用独立短锁，主线程不等 VISA；实际读写保持串行。连接标志仅是软件缓存，不能作为硬件可达或扫描已停止证据。
- 阻塞期间界面可响应，真实停止按钮可排队，查询失败后重连并确认 OFF；保留 5 秒默认 VISA 超时，不承诺能中断失控 DLL。
- 新增 3 项回归，前两项在旧代码失败，修复后全量 262 项通过。冻结自检加入真实会话锁下的慢查询、首页刷新、Qt 定时器、排队停止与恢复。无实机访问。

### 0.7.7：外部触发未知计数与当前值预览 — 2026-09-28

- 用户报告 v0.7.6 当前扫描点读取不可用，并明确要求监视仪器外部触发：能查询的直接显示，不能查询的为未知。
- 普通 C01A 3.4.5.29 / 3.4.5.30 提供独立当前频率与幅度查询，替代预览中的组合 DATA 查询。默认快照不查询当前值；保留原参数名以兼容调用者，值为 True 时不再返回点号。
- 原生扫描页顶部增加触发接收、积压、当前值三项。手册未提供外部触发计数或队列查询，前两项始终未知，诊断为 null。不增加 NI，不从刷新次数或值变化估算。
- 当前值显示 Hz、dBm/mV/mVpp 和本机读取时间；顺序查询可能跨扫描点。自动刷新约 1.5 秒且默认关闭、不持久化；失败关闭自动刷新并清空旧值。停止、断开、重新布防也使缓存失效，保留 v0.7.6 关断恢复。
- 新增 6 项回归，全量 259 项通过。冻结自检新增独立查询、未知计数、异常清空与关闭自动刷新检查，并继续检查模拟超时后的真实停止按钮。未访问实机，不能将手册命令存在等同于用户固件已验收。

### 0.7.6：扫描布防后的断线停止恢复 — 2026-09-28

- 实机反馈频率、幅度与布防已经可用；布防后无法停止，截图为“VISA 会话尚未连接”。确定软件缺陷是关断按钮直接向失效会话操作；首次断线的具体查询仍缺现场日志。
- 停止/RF 关闭在断线时重连原资源、核对型号与序列号，再单次发送关断和验证 OFF；排队请求使用同一流程。不恢复扫描配置、不重发启动或触发。
- 关断成功后不再依赖整组快照；停止只确认扫描 OFF，RF 关闭只确认 RF OFF。回读失败、仍为启用或身份不符时保留未确认状态和扫描占用。
- 当前扫描点改为独立按钮读取，布防与普通轮询不再自动查询。手册支持该查询，但截图不足以认定它是本次断线原因。
- 新增 6 项故障回归；全量 253 项通过。冻结自检加入实际布防、查询超时断线、真实停止按钮重连及最小回读路径。未访问实机。

### 0.7.5：运行版本、模块来源与重复 USB 报错核对 — 2026-09-28

- 用户确认已完整解压 v0.7.4，但新截图仍为 `:OUTPut:MODulation?` 超时且没有显示身份。现场程序路径与诊断文件尚未取得，不能据此断言旧版本或 USB 驱动故障。
- 对本地 v0.7.4 解压 EXE 再次执行冻结自检，并直接检查 EXE 内 PYZ 字节码：确认基础快照传递调制读取开关、失败回调保留身份、普通型号使用主命令；EXE 与发行 ZIP 中内容一致。这验证本地交付文件，不代替仪器电脑运行内容核对。
- 发现主界面版本写死为 v0.6.0，修正为真实 `__version__`。主窗口与所有设备窗口标题增加实际版本。
- SSG“状态与诊断”页和初始日志显示版本、运行程序、加载模块路径；诊断 JSON 增加 `executable`、`module_path`、`frozen`。新包可直接核对标题 v0.7.5。
- 保留 v0.7.4 的全部 SCPI 行为；本轮没有新的实机命令失败证据，不再次猜测或替换命令。全量 247 项回归通过；冻结自检增加窗口版本与诊断身份检查。
- 无仪器访问；现场超时的最终根因仍待实际运行路径和新版诊断报告确认。

### 0.7.4：SSG3021X USB 调制查询及基础读取隔离 — 2026-09-28

- 用户截图给出实际超时命令 `:OUTPut:MODulation?` 和 `VI_ERROR_TMO (-1073807339)`。这是身份读取后的状态查询失败，不是参数下发失败；旧流程把调制查询纳入连接必要步骤，失败即断开且身份未显示。
- 核对 C01A 第 3.4.7.1 节、印刷页 54 / PDF 第 58 页，主命令/示例为 `:MODulation?`，OUTPut 路径是手册等效形式。SSG3021X/SSG3032X 的总开关读写、校验、脉冲 BUS 检查统一使用主命令；并非宣布所有固件都不支持等效形式。
- UI 日常任务使用 `snapshot(include_modulation=False)`，保留 RF、扫描状态和扫描触发；调制、脉冲和矢量状态只在明确读取/应用调制后查询。调制页新增只读按钮和读取时间；未知不显示为关闭，基础刷新不冒充调制已刷新。
- 身份信息独立更新；显式调制超时继续记录并关闭通信，避免迟到回复串扰，不自动回退或重发触发。用户可基础重连，不再依赖调制查询。
- 新增 5 项回归，全量 **247 项通过**。独立普通后端拒绝截图中的等效查询；冻结自检加入 SSG3021X 身份、基本连接不查调制和显式主命令路径。未访问实机，主命令的实际固件回复待现场确认。

### 0.7.3：SSG 连接结果回调闪退与诊断 — 2026-09-26

- 用户报告点击“连接 / 读取身份”后闪退；本地未找到这次实机运行日志。通过实际按钮注入非法幅度回复，复现 `_show_snapshot()` 数值转换异常逃出 GUI 完成回调、冻结入口退出全程序，同时 `_busy` 和临时租约遗留。
- `_run()` 的完成回调增加异常边界和 `finally` 清理；结果解析、显示及自定义成功回调失败时记录 traceback、保持程序运行，并依扫描运行证据决定是否释放占用。
- 显示前保存原始回读，异常 `:POWer?` 回复进入诊断 JSON；不根据异常内容猜测实机原因或伪造数值。排队停止/RF 关闭在错误后继续执行，定时回调开始前保留队列以阻止提前关闭窗口。
- 冻结入口为交互式运行启用 faulthandler，记录 `logs/runtime-fault.log`，不可写时回退到本机应用日志目录；原 `startup-error.log` 继续记录未捕获的 Python 错误。
- 新增 3 项源码回归，全量 **242 项通过**。冻结自检增加实际按钮、异常幅度、原始回复和诊断保存、占用释放及恢复回读/RF 关闭验证；目录、单文件和 ZIP 均执行。未连接用户实机，本次真实回复及原生驱动原因待日志确认。

### 0.7.2：普通 SSG3000X 手册复核及 mV/mVpp 幅度 — 2026-09-26

- 用户提供普通 `SSG3000X_ProgrammingGuide_C01A.pdf` 再次核对。57 项驱动命令头均存在于手册，测试后端增加独立白名单；不将 Plus 的 FM1 分支用于 SSG3021X。AM 深度 0～1、扫描枚举及上一版占用修复维持。
- C01A 幅度章节列出 mV、默认及回读 dBm，未列出 mVpp。新增软件换算的 dBm/mV/mVpp 编辑单位：按 50 Ω 正弦载波定义，mV 为 RMS，mVpp 为峰峰值，下发和限值检查仍使用 dBm。
- 固定 RF 幅度、STEP 两端及 LIST 整列支持单位选择；实际 RF 状态显示三种等效数值。STEP 按仪器 dBm 线性步进，电压等步长可用 LIST。
- 编辑器和 LIST 未编辑单元格保留精确基准，单位切换不影响已准备扫描。列表有非法幅度时取消整次单位切换，不部分改表。
- 单位及表格持久化；兼容旧版 dBm double 快照与未记录单位的列表。API 扩展 `set_power(value, unit="dBm")`，保留原调用含义。
- 依据官方 0.01 dB 幅度设置分辨率，修复严格回读比较对电压换算值的潜在误报。固定幅度、STEP 幅度端点、LIST 幅度列接受一个步长内差异；更大偏差仍报错，其他列校验保持原规则；实际固件舍入方式未实机确认。
- 新增 13 项自动测试，覆盖射频换算参考、边界、非法值、API、STEP/LIST、显示切换、新旧配置恢复及量化回读；全量 **239 项通过**。界面截图检查及 Windows 便携构建/运行检查使用虚拟设备；未连接真实 SSG3021X，原 USB 首次错误仍需实机日志。
- 本地生成 0.7.2 ZIP 和单文件 EXE，源码快照包含更新说明；验证及校验和见 `dist/release/release-manifest.json`。旧版目录及用户配置保留。

### 0.7.1：SSG3021X USB 下发、读取与窗口占用排查 — 2026-09-26

- 用户环境：USB、SSG3021X、v0.7.0 portable；用户暂不在实机旁，未取得第一条错误或固件版本。对照用户提供的 SSG3000X Plus CN01A PDF，与普通 SSG3000X EN01C 及其他已存手册交叉核对，详细依据见[专项核对报告](SIGLENT_SSG3021X_AUDIT_20260926_CN.md)。
- 确认 AM 深度单位缺陷：界面 30% 曾直接发送 30，手册要求比例 0～1；修正为 0.3，回读按同一比例比较，已有百分比参数不迁移。
- 确认窗口锁定缺陷：普通连接/读取失败后也留下已知型号的任务租约，关闭和断开均被阻止。增加独立扫描运行证据，仅真实读到扫描启用或尝试启用后失联才保留占用；首次读取失败可以释放临时租约，状态仍为未知。
- ESR 错误区分历史错误与本次具体命令，每条配置后检查，出现错误即停止后续下发。仪器明确拒绝/回读不一致保留 USB 连接，传输异常才关闭会话；启动和触发不重放。
- 扫描状态先查询并严格解析手册枚举；脉冲输出状态移到详细查询，EXT/EGATE 时间/沿/极性仅按模式读取，PTRain 转 SINGLE 后再查周期。
- SSG 原生占用不再称为 NI 联动任务。自动保存错误诊断到 `data/diagnostics/siglent-*.json`，包含版本、身份、资源地址和最近错误；诊断页可手动保存。
- 普通 SSG3021X 的 FM 继续使用 FM 命令，Plus 的 FM1/FM2 不照搬，未开放 Plus 写权限。
- 验证：官方 CPython 3.13.15 构建环境下全量 **226 项测试通过（23.574 s）**，含本次新增 11 项；尚未实机验证 USB、固件、脉冲或扫描时序。已确认源码缺陷不等同于完整实机根因已确认。
- 产物：重新构建本地 0.7.1 便携 ZIP、单文件 EXE 与源码快照；版本运行验证和校验和见 `dist/release/release-manifest.json`。旧 v0.7.0 EXE 不随源码修改更新，需退出旧程序、复制原 `data/` 后使用新包。

### 0.7.0：内置 Python 的 Windows 便携发行 — 2026-09-21

- 新增 Windows x64 构建入口，要求官方非 Conda 的 64 位 CPython（推荐 3.13），避免 Conda ICU DLL 与 Qt 冲突；源码运行不受此构建限制。在 `build/release-venv/` 建立专用构建环境，使用 PyInstaller 输出目录便携 ZIP 与单文件 EXE。内置 Python、Qt、PyVISA、pyserial 和 nidaqmx，目标机器无需 Python/pip，也无需首次启动联网安装环境。
- 产物写入 `dist/release/`，同时生成 `SHA256SUMS.txt`、`release-manifest.json` 和源码快照，携带操作文档及组件许可材料。Vaunix x64 SDK DLL 为可选构建/外置材料，本次默认产物不包含该 DLL，清单记录为 false。
- 编译版默认使用 EXE 旁 `data/`，单文件的临时解压目录不参与持久化。允许环境变量与命令行覆盖，源码版沿用 AppData；不自动导入旧数据，原配置归档继续可用。
- 新增 GitHub Actions 工作流：手动触发保留构建附件，推送版本标签时要求版本匹配，在构建与回归成功后上传 GitHub Release。
- 保留根目录小型源码启动器与 `run_app.cmd`；README 优先提供发行包入口，并明确新旧 EXE 与数据位置区别。
- 增加[发行使用与构建说明](../release/README.md)和[0.7.0 版本说明](../release/NOTES-0.7.0.md)，说明整体复制、单文件迁移、驱动边界、校验和及升级步骤。将此前 SSG、Newport 与配置迁移功能纳入本版，下面历史条目的“未发布”保留当时阶段含义。
- 验证：正式构建环境 CPython 3.13.15 全量 215 项测试通过（23.021 s），其中本次新增便携运行路径 12 项、构建 2 项。
- 实际产物验收通过：目录包、单文件 EXE、ZIP 二次解压三次冻结自检成功，依赖和 Qt 插件均来自包内，六台虚拟设备与六个窗口连接/关闭正常，临时配置清除。程序迁移到中文、空格、撇号路径后，在清除外部 Python 搜索路径并设置无效 PYTHONHOME/PYTHONPATH 的环境中运行通过；两种 EXE 的普通 Windows Qt GUI 启动检查也通过。
- 修复构建环境的 Conda/Poppler ICU DLL 混入问题：采用官方 CPython、清理构建 PATH，并在 PyInstaller 的二进制收集结果中执行来源白名单检查，确认没有 Conda/Poppler 的外部 DLL 被打包。目录 ZIP 约 52.5 MiB、单 EXE 约 51.5 MiB，最终大小/校验和记录于发行清单。
- 四份发行相关文档的 31 个本地 Markdown 链接/锚点与代码围栏检查通过，保留随包文档相对路径。实测均在当前 Windows 机器完成，未操作实体硬件；旧 PDF 尚未重建，新增内容以 Markdown 为准。

### 未发布：鼎阳详细使用说明与开发交接 — 2026-09-21

- 以用户 SSG3021X 为主重写[详细使用说明](SIGLENT_SSG_CN.md)：安装/USB/LAN、实际状态与编辑值、STEP/LIST 示例、两级触发、模拟调制与脉冲 BUS、组合限制、保存恢复、诊断、故障处理与实机验收。
- 新增[SSG 开发说明](SIGLENT_SSG_DEVELOPMENT_CN.md)：文件地图、参数模型、分型号命令、全量列表回读、BUS 验证后启用、事务/ESR、状态与租约、保存结构、虚拟边界及测试方法。
- 同步总使用说明、README、源码地图、设计决策、测试矩阵与风险登记，保留阶段历史并明确后续 BUS 结论取代最初限制。
- 本次仅整理文档；已核对 5 份文档的 57 个本地链接/锚点、代码围栏与 JSON 示例，git diff --check 通过。最近功能回归仍为 201 项通过，未新增实机结果；旧 PDF 尚未重建。

### 未发布：开放 SSG3021X / SSG3032X 脉冲 BUS — 2026-09-21

- 核实官方 SSG3000X 用户手册 C01B 8.4.4.13 明确支持脉冲 BUS / *TRG；此前是软件未开放，并非仪器不支持。此记录取代下面历史记录中的 3000X 脉冲 BUS 限制，6080A 仍保留原限制。
- 新增型号能力、脉冲 BUS 选择、调制页“触发脉冲（全局 *TRG）”按钮和实际模式回读。触发前检查内部源、BUS、脉冲及 MOD 开关，不隐式打开 RF。
- 配置 BUS 前关闭脉冲，写入并通过回读后再启用；拒绝或忽略 BUS 时不回退 AUTO、不触发。保留全局 *TRG 作用范围说明和失败不重发。
- 新增 6 项驱动测试与 1 项界面测试，覆盖成功回读、静默忽略、ESR 拒绝、面板更改、触发失联、与扫描共同触发、按钮及配置保存。全项目 201 项测试通过，git diff --check 通过；仍未进行实机固件/波形验收。

### 未发布：SSG3021X 专项兼容核对 — 2026-09-21

- 用户明确型号为 SSG3021X，按 SSG3000X EN01C 与数据手册核对射频、原生扫描、两级触发、调制和状态查询；不走 -V 的 FM1/IQ 分支。
- 修正脉冲模式无关命令下发：EXT 专用延时/沿、EGATE 专用门极性，外部源不写内部发生器。调整周期/宽度先后次序，降低中间非法时序引起的拒绝风险。
- 修正枚举前缀比较误将 LEV 当作 LEV_FREQ；标准 SCPI 缩写先归一化再比较。
- UI 根据脉冲源/触发方式禁用无效字段及未核对的脉冲 BUS；扫描/点触发 BUS 不受影响。增加低频脉冲性能提示。
- 新增 12 项 SSG3021X 驱动专项测试与 2 项界面测试，全项目 194 项测试通过，git diff --check 通过；仍需用户实机的固件和电气时序验收，详细边界见 SIGLENT_SSG_CN.md。

### 未发布：鼎阳 SSG 原生扫描与调制基础控制 — 2026-09-21

- 新增 siglent_ssg 设备类型、USB/LAN VISA 发现、共享会话和四页独立窗口；虚拟实验室增加 SSG6082A-V。
- 依据官方三份编程手册和数据手册实现分型号能力：3000X、6083A/6085A/6087A、6082A-V；6000 系列 FM/PM 受序列号硬件批次限制，未知型号只读，选件不猜测。
- 频率、功率与 RF 开关独立；STEP/LIST 使用仪器原生扫描，不增加 NI 逐点触发任务。扫描触发、点触发和脉冲触发分别配置，应用配置保持停止。
- 实现列表上传后全量回读、参数回读校验、ESR 错误报告、失联状态未知及扫描占用；不重试启动/触发，成功回读停止后释放租约。
- AM/FM/PM/单脉冲与总调制开关，区分互斥及有限兼容；-V 的 FM1 映射和 IQ/RF Blanking 只读检查。扫描不会全局关闭调制，三路组合暂不推断兼容。
- 控件语义键与列表随原有配置归档保存，恢复只改 UI。窗口底部常驻停止/RF 关闭，扫描编辑后须重新应用。
- 新增 29 项驱动及 UI 测试，覆盖触发层级、保留调制、配置恢复、失败不重发和租约恢复；全项目 180 项测试通过，git diff --check 通过，并检查了离屏界面截图。使用说明与官方来源见 SIGLENT_SSG_CN.md。
- 边界：尚无 SSG 实机验收；不包含 ARB 上传、完整 IQ 编辑、脉冲串、可选高功率范围。3000X/6080A 脉冲 BUS 在资料间有差异，类型化界面暂未开放。

### 未发布：补充扫描初始位置 P0 — 2026-09-09

- 修正扫描页缺少初始角度输入的问题：新增“初始位置 P0”区域，可选择启动时当前位置或指定绝对角度，并提供“使用当前位置”“移动到 P0”按钮。指定模式无需连接即可预览绝对点表，当前位置未知时仍明确显示“—”。
- `RotationScanConfig` 末尾新增可选 `initial_position_deg`，默认 None 保留旧配置和原有起点规则。指定模式的点表、首触发 P1 和末点回跳均使用设定 P0，不按实测容差偏差平移点表。
- 使用当前位置仅后台读取并填写参数；移动到 P0 是独立、显式的定位操作，不启动 NI 或扫描。开始扫描先读取实际位置，不在容差内则拒绝；READY、容差及连续稳定检查通过后才启动 AI 和计数器。取消、漂移超时或预检失败不发送隐式运动指令。
- 起点模式与角度沿用稳定参数键保存并可随配置包导入导出，恢复不移动。运行日志补充起点模式、指定角度、开始时实际读数和稳定检查后的读数。界面仍区分实际位置与设定目标。
- 增加控制器与 UI 回归，覆盖离线预览、旧配置默认、起点保存/导入、重新读取实际位置、未到位拒绝、显式定位后的触发循环、指定网格与容差偏差、稳定检查取消和超时。READY 等预检失败时仍保留已知的指定起点预览。仅操作协议替身与虚拟设备，未实机验证。
- 验证：151 项全量自动测试通过（约 21.5 秒）；截图脚本成功生成 16 张页面图，已检查指定 P0 的运行界面与离线预览。初始位置区域位于顶部，较小窗口可纵向滚动查看保存目录；固定侧栏仍提供停止入口。`git diff --check` 通过。

### 未发布：NI 循环旋转步进页面与扫描点表 — 2026-09-09

- 扫描页改为顶部位置总览、左侧参数和右侧点表。三张卡分别显示实际回读角度、当前扫描目标和点号/下一点；参数分为“旋转参数”和“NI 触发”，同页提供读取位置、启动、停止及虚拟触发入口。
- 新增只读扫描表格，列出 P0 至末点的目标角度、相对起点偏移和运行状态。运行中高亮当前目标并跟随滚动，按实际完成数标记本圈已到达；开始回跳时清除上一圈标记，不把发出运动命令当作已经完成。
- 预览采用最近一次有效位置，未读位置时显示未知；启动后使用控制器捕获的实际点表，实际角度更新不改变点表起点。停止后保留运行表，显式刷新或编辑参数后重新预览。
- 定时界面更新只读取缓存快照，不新增串口轮询。断线后保留故障和计数，清除当前读数；重新连接不复用旧任务的实际位置。设置页签继续遍历原有稳定参数键，配置导入导出与自动恢复保持兼容。
- 点表使用 QAbstractTableModel，支持 10000 点；仅在计划或可显示进度变化时通知表格刷新。新增点表模型测试和 UI 回归，覆盖负角度、真实起点覆盖预览、循环回跳、停止后预览、读取失败/扫描断线与重连，以及分组后全部参数的保存恢复。
- 已检查 1280×900、1180×760 和 940×620 的虚拟运行截图；默认 1180×760 可完整显示页面，较小窗口纵向滚动，固定侧栏仍提供停止操作。全量 142 项自动测试通过（约 27 秒），包括 8 项点表模型测试及 9 项 Newport UI 测试；未操作实体旋转台或 NI 设备。

### 未发布：开发汇总与源码同步 — 2026-09-09

- 本轮纳入 GitHub 功能分支 `codex/continuous-ni-text-recording` 的改动：DG4000 型号频率上限、Newport 循环旋转扫描及现场 VE/ID? 回包兼容、完整配置导入导出、Vaunix LMS-802 能力分流和失效连接清理、软件图标及跨电脑启动器。
- 补齐维护指南的架构、源码地图、配置格式、测试矩阵和故障排查；同步 README，明确 DG/Vaunix 首触发 P0 与 Newport 首触发 P1、忙时停止的区别。
- 提交前最近一次代码验证：130 项自动测试全部通过（约 20.9 秒）；包括现场完整 VE/ID? 回包的协议与 UI 回归、Vaunix 真实 DLL 隔离 Test Mode、配置恢复和 Windows 入口测试。根目录 EXE 的无界面 smoke test 返回 0；未操作实体仪器。本次日志整理仅修改文档。
- 软件版本保持 0.6.0；本次为功能分支源码同步，不创建版本标签或 GitHub Release，现有 PDF 未重建。下面各日期条目保留当时的验证结果与提交状态，当前提交范围以本条为准。
- 换电脑时同步整个项目目录，运行 `create_shortcut.cmd` 生成当地快捷方式；保留或导入原配置。启动器直接使用本目录 `src`，Python 驱动更新后须完全重启应用。
- 尚待现场验收：LMS-802 和 PR50CC 实物重新连接、机械稳定时间、末点回跳，以及实际 NI 型号与 3.3 V / 3 Hz 触发和可选 AI 联动；协议替身及虚拟测试不代表这些实机项目已经通过。

### 未发布：PR50CC 带 PN/UD 附加信息的 ID? 回包解析 — 2026-09-09

- 现场完整 ID? 回包为 `PR50CC_PN:B2210116_UD:01/10/2021`。控制器 VE 已识别成功，但前版把完整标识与裸型号 PR50CC 比较，导致错误拒绝连接。
- 使用下划线分隔的首段作为型号，规范化为 stage_model=PR50CC；stage_identifier 和 identity 保留完整回包（去除两端空白），供身份栏、连接缓存和扫描日志使用。连接失败或断开时清除缓存。
- 保留型号边界校验：PR50PP_PN:...、PR50CCX_PN:...、OTHER_PR50CC、_PN:PR50CC 不会被当作 PR50CC。附加信息的顺序、大小写不影响型号识别。
- 用现场完整 VE / ID 字符串先复现原错误，再验证连接与 READY/位置回读；测试覆盖完整元数据、单项元数据、顺序变化、裸型号和不同型号。补充真实驱动配假串口的共享连接与窗口刷新测试，避免仅测试正则表达式。
- 修改仍只需同步 src/rigol_control/drivers/newport_smc100.py 并完全重启软件；无需重编 EXE。验证仅使用协议替身与模拟设备，未对现场旋转架执行操作。
- 验证结果：130 项自动测试全部通过；新增的现场回包 UI 回归覆盖共享连接、完整身份显示、-5.2° 位置/READY/速度刷新，确认没有运动写入；EXE 启动检查与 git diff --check 通过。

### 未发布：现场 SMC_CC 固件 3.1.2 名称识别修复 — 2026-09-09

- 新截图给出实际 VE 回包 `SMC_CC - Controller-driver version 3.1.2`。前一版仅识别 SMC / SMC100 / SMC100CC，遗漏 SMC_CC，串口已正常收到数据却在型号判断处中止。
- 精确加入 SMC_CC 名称，继续检查名称结束边界、忽略大小写；不解析版本数字格式，因此版本数字间空格不影响识别。SMC_PP、SMC100PP、SMC_CCX、非 SMC 前缀仍拒绝；旋转台仍通过 ID? 精确验证 PR50CC。
- 使用现场 VE 字符串先复现旧错误，再验证修复后的连接、READY 与位置回读。测试确认连接及回读仅发送 VE / ID? / TS / TP，无配置写入或运动命令，并扩展错误控制器与错误旋转台边界测试。
- 本次更新文件为 src/rigol_control/drivers/newport_smc100.py。Windows EXE 启动器直接导入所在项目的 src，无需重编；另一电脑须同步更新后的源码并完全退出、重新启动软件。
- 验证结果：128 项自动测试全部通过，EXE 启动检查与 git diff --check 通过；现场实物仍需重新连接复核。

### 未发布：Windows 快捷方式跨电脑迁移修复 — 2026-09-09

- 根因：旧快捷方式的 TargetPath 指向开发机绝对路径 pythonw.exe，Arguments/WorkingDirectory/IconLocation 也固定为旧项目路径；另一电脑的解释器或项目位置不同就无法启动。
- 新增带内嵌图标的 Lab Control Center.exe，用自身所在目录定位源码，发现当前电脑可用的 64 位 Python 3.10+ 与 PyQt6。发现来源包括环境变量 LAB_CONTROL_PYTHON、项目内环境、PATH、py Launcher、注册表和 Conda；失效候选跳过，不安装或修改目标电脑环境。对子进程清理旧 PYTHONHOME/PYTHONPATH，按当前项目启动。
- 使用 Windows IShellLinkW / SetRelativePath 生成同目录启动器快捷方式，移除 Python 参数、固定工作目录和独立图标绝对路径；嵌入图标跟随 EXE。原有快捷方式运行 create_shortcut.cmd 更新一次，后续整文件夹移动；单独移动桌面快捷方式无法携带项目内容。
- 启动失败显示中文错误和日志路径，日志保存到 LOCALAPPDATA/RigolGeneratorControl/logs。run_app.cmd 复用同一启动流程；无 Python/依赖时给出安装说明，非完整免安装运行时。
- 新增 4 项 Windows 集成回归：原路径失效后 Shell 快捷方式仍解析到新目录，中文/空格/撇号/特殊字符参数完整传递，失效 Python 候选回退，应用失败/项目缺失返回错误并记录日志。迁移测试仅重命名临时测试目录，不移动用户项目。
- Windows 相对链接依据：[IShellLinkW::SetRelativePath](https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-ishelllinkw-setrelativepath)。源码为 tools/windows_launcher.cs、tools/windows_shortcut.cs，构建入口为 tools/build_windows_launcher.ps1。
- 验证结果：127 项自动测试全部通过，EXE 与 run_app.cmd 启动检查通过，git diff --check 通过。

### 未发布：LMS-802 BAD_PARAMETER 与 PR50CC 识别修复 — 2026-09-09

- 现场截图确认 Vaunix LMS-802 / SN 35730 已连接，失败点是 `fnLMS_GetFrequencyStepEx`。本地 Windows SDK 1.15 Test Mode 可复现相同 BAD_PARAMETER；旧 GetFrequencyStep 接口也不能用于 LMS。
- 根因依据：厂商 Windows 示例 LMSTest.cpp 将步长读取放在 BLX 分支；同包 Linux SDK 的 `fnLMS_GetFrequencyStepEx` 明确限制为 BLX，否则返回 BAD_PARAMETER。修复按型号分流读写：LMS 只使用 SweepTime，BLX 使用 FrequencyStep / DwellTime / IdleTime。LMS 的 sweep_step_hz 返回 None 表示不适用，不伪造 0。
- 总览连接后及应用输出后的回读改为独立 output_snapshot，仅读取频率、功率、RF、参考源和状态，不依赖扫频/序列功能。LMS 界面禁用并说明“BLX 频率步长”，完整回读不覆盖该输入框；NI 触发频率步进保持可用。BLX 实际参数错误仍正常上报。
- Newport 原实现错误要求 VE 回包包含 SMC100CC。官方手册给出的合法回包为 `1VE SMC - Controller-driver version 1.00r`，VE 表示控制器版本，旋转台型号由 `ID?` 读取。现兼容通用 SMC / SMC100 固件格式，再读取并验证 PR50CC；身份栏同时显示固件和旋转台。拒绝明确的 SMC100PP、其他控制器或不同旋转台，并报告原始识别值。
- 连接期间仅发送 VE 和 ID?，不改写旋转台配置、不触发归零或运动。协议测试覆盖旧版/新版回包、空格、错误控制器与错误旋转台；Vaunix 增加真实 DLL 独立进程 Test Mode 回归，以免纯虚拟测试遗漏厂商能力限制。
- 协议依据：[Newport 官方用户手册，ID 与 VE 命令](https://www.newport.com/medias/sys_master/resources/hb8/he4/9966292729886/SMC100CC%20and%20SMC100PP%20-%20User%20Manual/SMC100CC-and-SMC100PP-User-Manual.pdf)。以上测试不替代现场 LMS-802 / PR50CC 实物复核。
- 验证结果：123 项测试全部通过（本次新增 8 项），包括真实 Vaunix DLL 的隔离 Test Mode 测试；Qt 启动、compileall 和 git diff --check 通过。

### 未发布：Vaunix 失效连接清理与软件图标 — 2026-09-08

- 修复关闭设备报错后仍保留句柄、能力缓存和连接标志的问题；原始 USB 错误不会被后续清理错误覆盖。
- 修复连接管理器在底层已断开、UI 尚未轮询时，直接返回旧缓存而没有执行重连的问题。重连按序列号枚举获取新句柄。
- 替代 0.6.0 的 DEVICE_NOT_READY 自动重初始化策略：失效或未就绪句柄直接结束会话，等待显式重连；BAD_HID_IO 保留最多两次短暂重试，耗尽后结束会话。参数范围错误不触发断开。
- 回读检查 DEV_CONNECTED/DEV_OPENED，避免状态为 0 时仍返回 connected=True；枚举忽略热拔插期间返回错误码的条目。闲置 UI 不做额外 USB 轮询。
- 新增可编辑 SVG、PNG、包含 16–256 像素的 ICO，接入 Qt 默认窗口图标和 Windows AppUserModelID，并将资源纳入安装包。图形使用波形、采样点和旋转箭头。
- 新增 create_shortcut.cmd / tools/create_shortcut.ps1，在项目目录生成无终端窗口的 Python 启动快捷方式；支持指定 Python 路径。tools/build_app_icon.py 可用 PyQt6 和 Pillow 重新生成图标。
- 验证：115 项自动测试全部通过，其中新增 8 项覆盖失效句柄、关闭失败、枚举拔线、缓存重连以及合法负功率/高频数值。实机只读检查成功加载本地 x64 DLL 1.15，但枚举为 0 台，尚不能确认用户现场问题已解决。

### 未发布：完整配置导入、导出与连接恢复 — 2026-09-08

- 设备中心新增“导出配置 / 导入配置”。单个带版本及 SHA-256 校验的 JSON 包覆盖 `devices.json`、`device_parameters.json`、`step_tasks.json`、`linkage_tasks.json` 和导出时已连接设备 ID；导出同步读取全部已打开设备窗口的最新参数。
- 导入保留稳定 ID、任务引用、旧参数绑定结构和原有自定义字段。预览后整体替换，默认可恢复备份中的连接；不自动下发设备参数、启用输出、移动或启动任务。未知格式/设备、损坏校验和重复 ID/资源在写入前拒绝。
- 导入前保留可重新导入的旧配置包及原文件字节备份；固定文件名写入采用临时文件替换与恢复日志，失败时回滚，程序中断后在设备仓库初始化前恢复。当前配置损坏时仍保留原始字节并允许用有效包修复。
- 运行中的任务或后台硬件操作会阻止导入；确认导入后关闭旧窗口，防止自动保存覆盖新参数。配置恢复在后台执行，连接恢复复用已有连接管理器。修正旧窗口延迟销毁时可能移除同 ID 新窗口引用的问题。
- 新增配置服务与 UI 测试，覆盖五类设备/参数/任务往返、保留引用、旧参数、备份、损坏包、写入失败、模拟进程中断、取消导入、运行中阻止导入及虚拟连接恢复。新增 `docs/CONFIG_BACKUP_CN.md`，截图脚本增加导入预览。
- 验证：全量 107 项 unittest 通过，新增配置服务 10 项与 UI 4 项；无界面 smoke test 与 `git diff --check` 通过。截图脚本生成 16 张页面图，首页配置入口与导入预览已目视检查。连接恢复使用虚拟设备验证，未操作实体仪器。
- 兼容性：原四个配置文件 schema 不变，新完整配置包 schema 为 1；保留既有设备 ID 和自动保存路径。不包含采集数据、仪器运行状态或厂商驱动。当前为未发布功能，未提交或推送。

### 未发布：Newport SMC100CC / PR50CC 循环旋转步进 — 2026-09-08

- 新增设备类型、串口枚举、共享连接管理及独立运动/扫描/采集窗口；资源格式 COM3::1。串口按 57600/8N1/XON-XOFF/CRLF 连接，TS 非零错误不可吞掉，运动指令不重试；首版同串口只允许一个连接地址。
- 新增 `drivers/newport_smc100.py` 与 `rotation_scan.py`。启动读取当前位置为 P0，不运动；首触发 P1；末点下一触发绝对定位回 P0，持续循环；步长支持正负且绝对值小于 1°。
- READY + 回读容差 + 连续稳定时间构成到位屏障。忙时触发、累计跳增/回退、超时、限位和故障明确停止，不补跑；停止/错误尝试 ST，停止未确认时报告状态未知。
- 同一任务原子租用 Newport 与 NI，内部可选运行 counter + 连续 AI；采集不推进运动。运行目录保存配置、点表、运动阶段日志与可选原始 AI CSV，数据块日志仅标记主机接收观测时间，不冒充逐样本硬件角度同步。
- 参数使用稳定语义键，NI 使用稳定设备 ID，恢复不自动运动、不改绑已删除设备。虚拟实验室新增带运动耗时的 PR50CC，五台设备共同供 UI/测试使用。
- 新增协议、循环/回跳、忙时、停止/超时、资源、采集、UI 按钮与持久化测试；截图脚本增加三张 Newport 页面。
- 验证：`PYTHONPATH=src python -m unittest discover -s tests -q` 共 93 项通过；`python -m rigol_control --smoke-test --data-dir tmp/newport-smoke` 通过；`git diff --check` 通过。截图脚本生成 15 张页面图，Newport 运动、扫描、采集三页已目视检查。3 Hz 虚拟测试包含两轮及回跳；不代表实机机械性能。
- 保留用户已有 DG4000 动态频率范围与通信修改；DG/Vaunix 首触发 P0 和补发积压规则不变。作为 0.6.0 后的未发布功能，本次未执行版本发布、提交或推送。
- 详情和实机步骤见 `docs/NEWPORT_ROTATION_CN.md`。未实机验证；用户称 NI USB6364，准确产品型号和 3.3 V PFI 电气规格待 DAQmx/NI MAX 确认。

### 未发布：DG4000 型号动态频率上限 — 2026-08-15

- 删除 CH1/CH2 基本频率、FSK 跳跃频率和原生扫频起止值中固定的 160 MHz UI 上限；未连接时统一允许到 DG4000 家族最高 200 MHz。
- VISA 会话缓存连接和自动重连返回的 `*IDN?`；DG 驱动解析 DG4062、DG4102、DG4162、DG4202，并分别采用 60、100、160、200 MHz 型号总上限。
- 打开已连接设备窗口或从首页同步连接状态时，所有相关单位输入器和频率扫描轴同步收紧；DG4202 可输入和下发 200 MHz，DG4162 恢复到 200 MHz 的旧值会明确收紧到 160 MHz。
- 基本波形、FSK 类型化设置、单机触发点和跨设备联合点在发送/启动前执行第二层型号校验；错误包含联合点序号、通道、参数、识别型号和允许上限。
- 新增四个型号、虚拟型号后缀、未知型号回退、DG4162 拒绝 200 MHz、DG4202 接受 200 MHz，以及 UI 全入口动态范围回归测试。
- 兼容性：`devices.json`、`device_parameters.json` 和任务文件格式不变；未连接配置仍可覆盖全系列，连接后才按当前实体型号收紧。未使用 DG4202 实机验证，发布前需保持输出关闭并用 `*IDN?`、`:SYST:ERR?` 和低幅度信号完成验收。

### 0.6.0 硬件通信可靠性修复 — 2026-08-07

- DG4000 VISA 默认超时由 2 秒提高到 5 秒。频率、幅度、相位、调制、输出、负载、扫频、脉冲串及触发步进等幂等设置在真实 I/O 异常时关闭失效 Backend、按原资源重建会话、执行 `*IDN?` 确认后仅重发当前失败指令一次；正常路径没有新增等待或最小触发间隔。
- 原始 SCPI 控制台写入保持不自动重试，避免 `*TRG`、`*RST`、状态保存等可能产生副作用的命令被重复执行；查询允许在已连接会话失效时恢复一次。若恢复失败，会同时报告原始指令、原始错误和重连错误。
- 修复 Vaunix 后台探测会调用 `fnLMS_InitDevice`/`fnLMS_CloseDevice`、可能与正式连接竞争并关闭有效句柄的问题。探测现在只用序列号枚举和 DLL 版本生成身份，不打开设备。
- Vaunix 全部 DLL 对象改为共享进程级 `RLock`，防止资源搜索、设备探测、参数回读、UI 设置和 NI 步进同时进入 `vnx_fmsynth.dll`。射频参考、频率、功率和 RF 状态使用一个设备锁内的预检批次下发。
- Vaunix 正常路径不设置固定指令间隔；仅在 DLL 返回 `BAD_HID_IO` 时进行最多两次 20 ms 错误恢复重试，在 `DEVICE_NOT_READY` 时尝试重新初始化句柄后重试。连接管理器会交叉核对缓存标志与底层会话实际状态，失效后不再继续显示“已连接”。
- 新增 VISA 瞬时断线恢复、原始命令禁止重发、Vaunix 非侵入探测和 HID 瞬时错误重试测试；厂商 x64 DLL Test Mode 实测完成 `InitDevice`、频率、功率、RF 和关闭调用，返回值均为 `STATUS_OK`。

### 0.6.0 通道持久化修复 — 2026-08-07

- 修复 DG4000 保存后重新打开时 CH1/CH2 参数可能整体互换的问题。根因是旧实现用 `QObject.children()` 的动态遍历序号作为保存键；切换 `QTabWidget` 标签会改变页面层叠顺序，使同一个 `page_1/unit_n` 在保存和恢复时绑定到不同通道。
- DG4000 波形、频率、幅度、偏置、相位、输出状态及负载阻抗改用包含设备类型、通道和参数名的稳定语义键，例如 `named/dg4000.channel.1.frequency`，不再依赖控件创建顺序、当前标签或层叠顺序。
- 参数快照增加 `binding_version = 2`。读取旧版位置键时按界面语义顺序 CH1、CH2 迁移，首次打开后自动写回稳定键；配置文件总结构和设备稳定 ID 不变，不需要删除或重置 `device_parameters.json`。
- 新增双通道差异化回归：分别保存两套波形、频率、幅度、偏置、相位和输出状态，在 CH2 为活动标签时关闭并重开，逐项确认通道身份不变；另增加旧版位置键迁移测试。

### 0.6.0 — 2026-08-06

- 新增 `DeviceKind.VAUNIX_LMS`、自动资源搜索、序列号稳定资源地址、连接缓存和首页连接/断开状态。
- 完成 SDK 1.15 `vnx_fmsynth.dll` 的 ctypes 原型映射，覆盖设备枚举、能力/状态、频率、绝对功率、RF、参考、LMS/BLX 扫频、快速/外部脉冲、Chirp、BLX 50 项序列和非易失设置保存。
- 新增七页 Vaunix 设置窗口；连接后按设备实测范围收紧控件，并禁用不支持的快速脉冲、Chirp 和 BLX 操作。
- 新增 NI 触发频率/功率单轴、同步或笛卡尔组合扫描；保持首触发 P0、永久循环、累计计数和无最小间隔语义。
- 新增全功能虚拟 BLX-403，虚拟实验室从三台扩展为四台设备；Vaunix 与 NI 联动使用同一设备租约机制。
- Vaunix 全部界面参数、BLX 序列表和触发点表按设备自动保存；恢复不自动写硬件或开启 RF。
- 增加驱动、发现、连接、UI 与联动专项测试，重拍 Vaunix 截图并更新 README、中文使用说明 PDF 和本维护日志。
- 本机已成功加载 SDK x64 DLL 并读取版本 1.15；当前无 Vaunix USB 实机，实体型号和电气输出仍待实验室验收。
- 修正功率粒度解释：0.25 dB 是 DLL 编码单位，0.5 dB 才是仪器实际分辨率；输出、虚拟设备、BLX 序列和 NI 扫描统一执行 0.5 dB 网格校验。

### 0.5.4 — 2026-08-06

- 将 CH1/CH2 输出负载从“通道与波形”迁移至“存储与系统”。
- 两个通道控件和虚拟 DG 默认均设为 50 Ω。
- 增加逐通道应用和 CH1/CH2 同时应用；保留高阻、75 Ω、600 Ω及 1–10000 Ω 自定义值。
- 新增 `configure_waveform_output()`，波形批次不再写 LOAD；保留 `configure_channel()` 兼容旧调用。
- 增加“负载先改为 75 Ω、再改频率仍保持 75 Ω”和双通道批量应用回归测试。
- 修复 DG4000/NI 总览指标未绑定导致始终显示“未连接”的问题；DG 连接后查询 CH1/CH2 输出状态，输出命令成功后同步指标。
- 修复已打开 DG 窗口只持有 NI 设备静态快照的问题；设备增删和连接变化现在自动刷新触发步进下拉框，并提供手动“刷新”按钮。
- 修复跨设备“增加扫描轴”按钮把 Qt `clicked(bool)` 参数误当成 `LinkageAxis`、继而访问 `bool.device_id` 的问题；按钮连接显式丢弃 checked 参数，方法入口同时保留类型防御，并将端到端测试改为真实按钮点击。
- 跨设备实验保存增加 `active_task_id`：保存或加载任务后记录为当前实验，再次打开窗口会自动恢复 NI 触发配置、每个扫描轴的 DG/通道/参数/单位、扫描范围和手工编辑点表。加载前严格校验稳定设备 ID 与设备类型，绑定设备已删除时停止恢复且绝不自动改绑。
- 新增 `device_parameters.json` 自动持久化；DG4000、NI DAQ 和通用 SCPI 窗口的全部可编辑参数在变化后自动保存，重开窗口和重启软件不再恢复默认值。
- 数值同时保存基准值与显示单位；DG 动态扫描轴和手工点表使用专用结构恢复。恢复只改变界面，不自动下发硬件命令，删除设备时同步清理参数记录。
- NI 实时波形增加 X 轴时基（s/ms/µs 每格）、Y 轴自动/手动标度（V/mV 每格）和 Y 轴中心设置；默认显示最近 100 ms，用户可在采集中实时调整。
- 绘图仅截取当前时间窗口，并在点数超过像素宽度时绘制峰谷包络，解决高采样率长缓存挤成色块的问题；连续文本仍逐块保存全部原始样本，不受坐标范围和显示抽稀影响。
- 新增本文档，完善使用说明和系统页截图。

### 0.5.3 — 2026-08-06

- NI 采集端口改为可多选复选下拉列表。
- 支持展开时逐路勾选、全选和清空，收起显示通道数量与摘要。

### 0.5.2 — 2026-08-06

- 明确实现 NI 多通道并行采集：同一硬件定时任务、独立曲线、文本分列。
- 增加四通道 UI、文件列数和长时间连续性测试。

### 0.5.1 — 2026-08-06

- 模拟输入改为采集过程中逐块追加并刷新 CSV/TXT。
- 磁盘保存完整样本，内存上限只影响实时绘图窗口。
- 移除波形 PNG 保存入口，增加连续样本序号检查。

### 0.5.0 — 2026-08-06

- 增加首页跨设备联动任务中心和第二台虚拟 DG。
- 一个 NI 累计触发源可驱动多台 DG 的多参数联合扫描。
- 增加任务持久化、设备租约、严格顺序点级屏障、部分失败停止和 CSV 运行日志。

### 0.4.0

- 增加 DG4000 输出负载设置。
- 增加 NI 多通道连续模拟输入、实时波形、统计、内存窗口和数据导出。

### 0.3.0

- 增加数值单位切换和小数输入。
- 增加多扫描轴、同步/笛卡尔组合、轴排序、联合点预检和批量 SCPI。

### 0.2.1

- 增加扫描起点、步长、点数和自动扫描表。
- 支持递增、递减、小数步长和最多 10000 点。

### 0.2.0

- 增加虚拟实验室、共享连接、资源自动搜索、虚拟触发和首版详细说明书。

## 13. 扩展指南

### 13.1 增加新的 DG4000 类型化功能

1. 对照仓库内编程手册确认命令、参数范围、通道和型号差异。
2. 在 `drivers/dg4000.py` 增加纯格式/校验函数与 driver 方法。
3. 用 fake SCPI backend 测试精确命令顺序和错误输入。
4. 在 UI 页面只做控件读取和后台提交，不复制命令拼接逻辑。
5. 在 `virtual_lab.py` 解析命令并暴露状态快照。
6. 增加 UI 端到端测试、截图、使用说明和本日志条目。

### 13.2 增加新的扫描参数

1. 在 `StepParameter` 增加唯一枚举、标签和 SCPI 模板。
2. 在单位映射中声明物理量和允许单位。
3. 更新单机与跨设备轴编辑器。
4. 测试小数、单位换算、同步与笛卡尔点生成。
5. 验证一个联合点内的命令顺序、任务保存/加载和虚拟状态。

### 13.3 增加新的设备类型

1. 扩展 `DeviceKind`，并为资源发现、探测和连接管理提供实现。
2. 明确设备是否使用 VISA、NI-DAQmx 或独立 SDK。
3. 定义连接所有权、任务租约和断开语义。
4. 创建独立设置窗口，接入首页窗口工厂。
5. 提供无硬件替代实现；若无法模拟，至少用协议 fake 覆盖错误与命令。
6. 评估任务持久化是否需要新的稳定设备引用。

### 13.4 增加新的持久化字段

优先提供默认值以兼容旧 JSON。若语义不兼容，提升 schema version 并实现一次性迁移；迁移前保留原文件备份。不得在读取旧文件失败时静默覆盖用户配置。

## 14. 发布和变更管理

建议分支名使用 `codex/<feature>` 或团队约定的功能分支。每次发布按以下顺序执行：

1. 确认工作区只包含本次改动，不覆盖他人未提交内容。
2. 修改实现，并同步虚拟设备和测试。
3. 更新 `pyproject.toml`、`src/rigol_control/__init__.py`、首页版本文本和 PDF 构建脚本中的版本号。
4. 更新 README、用户手册和本开发日志。
5. 运行全量 unittest、无界面 smoke test 和 `git diff --check`。
6. 同步截图和操作文档；重新发布 PDF 时重建并逐页目视检查。若保留旧 PDF，必须标明其未覆盖的新功能，不让旧版本号冒充本次说明。
7. 运行 `tools/build_release.ps1`，验证目录 ZIP 与单文件 EXE：独立运行时、依赖加载、默认/覆盖数据目录、配置恢复、虚拟设备和中文/空格路径。保留构建清单、组件许可与 SHA-256。
8. 在有硬件条件时执行第 11 节验收；无硬件发布必须明确标注实机未验证。
9. 检查 `git diff` 后再提交，提交信息说明用户可见变化与关键兼容决策。`build/`、`dist/` 和用户 `data/` 不进入源码提交。
10. 推送并合并后再次确认 GitHub 默认分支内容；创建 GitHub Release 时上传发行附件、校验和与清单，发布说明记录实际验证结果。

版本号使用语义化意图：补丁版本用于兼容修复和局部 UI/行为完善；次版本用于新增显著功能；主版本用于不兼容的数据、协议或工作流变化。

## 15. 已知限制与风险登记

| 风险 | 当前处理 | 后续方向 |
|---|---|---|
| GitHub 不可达或 API 限流 | 异步有界请求、更新区显示错误、手动重试；仪器功能离线可用 | 在目标电脑核对网络与系统代理，不绕过证书校验 |
| SSG 实机固件/时序未验收 | 官方资料核对、协议与 UI 自动测试 | 保存身份、回读与测量波形完成实机矩阵 |
| SSG 全局 BUS 同时影响扫描和脉冲 | 按钮与说明明确作用范围，触发前检查实际脉冲设置 | 按实验所需组合验收触发次序 |
| SSG 状态未知或配置部分写入 | 不重发触发、不假定回滚，重连回读并确认停止 | 保留现场命令与回读用于固件适配 |
| SSG 尚无逐点数据与触发时间记录 | UI 当前点只用于监视 | 如需采集，单独设计硬件同步与记录 |
| DG/Vaunix SCPI/USB 吞吐低于触发速率 | 累计计数、有序积压、实时指标 | 仪器端序列预装载或硬件触发 |
| 多台 DG 完成时刻不同 | 严格串行、记录 skew | 公共触发线或支持并发的明确模式 |
| 跨设备部分成功 | 错误记录 partial_error；途中停止记录 partial_stopped，均不误计完成 | 核对已执行设备状态，不能承诺原子回滚 |
| 运行日志写入失败 | 先保留设备执行结果，停后续点并报告日志错误 | CSV 可能缺最后一条，禁止仅按缺行重放 |
| 同仪器以不同接口地址重复保存 | 相同规范化地址隔离；不同 USB/LAN 地址未自动合并 | 每台仪器选一致资源，避免外部或跨接口并发控制 |
| 停止超时或 NI 清理失败 | 保留控制器/设备占用，后台重试停止；不把错误状态视为资源已释放 | 记录阻塞通信与清理错误，等待实际结束后继续 |
| 驱动/型号能力差异 | 连接探测、诊断、SCPI 控制台 | 型号能力表和动态控件限制 |
| 长时间文本文件很大 | 逐块写入、有限内存 | 文件轮转、分段索引和容量预警 |
| 磁盘满或写入失败 | 采集进入错误并关闭资源 | 预分配/剩余空间监视 |
| NI 设备资源冲突 | 显式租约 | 更细粒度的 counter/AI 子资源租约 |
| Vaunix DLL 缺失或位数不匹配 | 自动搜索、环境变量、明确错误、虚拟设备后备 | 发布包携带经过授权和版本锁定的厂商运行库 |
| Vaunix 型号能力不同 | 连接后动态范围/能力读取和双层校验 | 建立实机型号验收矩阵 |
| 软件 NI 触发快于 Vaunix USB 下发 | 累计计数、有序积压、实时指标 | 优先使用 BLX 设备端序列或公共硬件触发 |
| Newport 单周期运动/稳定未完成 | 忙时触发或累计跳增立即停止，不补跑 | 实测 3 Hz 下步进与回跳耗时，调整扫描参数 |
| Newport AI 与角度时间对应 | 保留原始采样及主机观测阶段日志 | 需要逐样本对应时另行设计硬件同步 |
| 迁移电脑缺少 Python | 0.7.0 发行产物内置运行时，旧源码启动器仍依赖外部 Python | 明确区分下载附件和源码入口，保持两种产物验证 |
| 目标电脑缺少系统硬件驱动 | 发行包包含 Python 接口，真实驱动另装 | 保留虚拟启动路径与对应 VISA/DAQmx/串口错误 |
| 便携数据目录不可写或复制遗漏 | 支持显式数据目录；说明整体迁移与配置导入 | 验证只读目录提示，备份采集文件与外部路径 |
| UI 主文件增长 | 业务逻辑已下沉控制器 | 继续拆分 DG 和 NI 页面组件 |

## 16. 故障定位顺序

### DG4000 无法连接

1. 在 NI MAX/VISA 工具中执行 `*IDN?`。
2. 检查资源地址是否与软件保存值完全一致。
3. 检查 VISA backend、USB/LAN 防火墙和设备远程控制状态。
4. 使用“存储与系统”中的 `:SYST:ERR?` 读取错误队列。

### 负载显示或幅度不符合预期

1. 确认在“存储与系统”点击了对应 CH 的应用按钮。
2. 用 `:OUTP1:LOAD?` / `:OUTP2:LOAD?` 查询仪器当前值。
3. 区分 50 Ω 负载匹配设置与高阻测量端实际终端。
4. 检查示波器输入阻抗、线缆终端和幅度单位。

### 触发收到但 DG 更新滞后

1. 查看 received、applied 和 backlog。
2. 检查一次联合点包含的命令数和设备数。
3. 用虚拟 DG 延迟复现吞吐瓶颈。
4. 降低触发速率或采用仪器端序列；不要用软件最小间隔掩盖积压。

### DG/Vaunix 步进或跨设备任务停止未完成

1. 查看“等待停止 / 重试停止”和原始错误，区分启动预检查、VISA 下发未返回与 NI 清理失败。
2. 保留控制器、设备占用和窗口；界面错误或计数不再增长均不代表线程已退出。
3. 等当前通信返回或排除 NI 清理问题后点击“重试停止”；确认完成前不要重启任务、断开复用或关闭窗口。
4. DG/Vaunix 会话断开/恢复后，原 writer 的 connection_generation 已失效；完成停止并核对仪器状态，再重新布防。不要复用旧 writer 或重放积压。
5. 跨设备日志若为 partial_stopped，核对其中已执行设备；未执行的后续设备不会因停止而补发，已执行部分也不会自动回滚。

### 同资源连接被拒或首页不能编辑/删除

1. 检查 DG、SSG、通用 SCPI 是否保存了相同地址的多个记录；旧配置可读不意味着允许同时连接。
2. 等待正在连接/断开的操作结束，或先停止原任务并断开已连接的记录，不要用另一别名绕过占用。
3. 若设备窗口拒绝关闭，首页会保留记录；完成停止/后台操作后再编辑或删除。
4. 不把不同 USB/LAN 地址自动视为已受同一资源键保护；实验配置保持一致入口。

### 跨设备 CSV 写入失败

1. 保留错误消息中的设备结果、完成计数、原设备错误与日志错误。
2. 本点可能已全部或部分改变仪器参数，CSV 缺行不代表没有执行；不得自动重放。
3. 完成停止后检查磁盘空间、目录权限和文件状态，核对仪器输出后重新准备实验。

### NI 模拟输入停止或文本不增长

1. 检查设备是否被触发/联动任务租约占用。
2. 在 NI MAX 验证通道、端接方式、量程和采样率。
3. 检查保存目录写权限和磁盘空间。
4. 查看错误状态是否报告样本序号不连续、通道变化或采样率变化。
5. 区分 total_samples（已接收）与 saved_samples（整块写入并成功 flush）；失败块可能仅部分写入，禁止自动重放。flush 不构成断电持久化保证。
6. ERROR 不等于已释放资源。检查 is_quiescent 与 cleanup_pending；未静止时保留控制器和租约，排除 NI/磁盘错误后重试停止，不直接清空或新建任务。

### Vaunix 搜不到或功能不匹配

1. 确认使用 64 位 Python 与 SDK `x64\Release\vnx_fmsynth.dll`，或设置 `VAUNIX_LMS_DLL` 为明确绝对路径。
2. 运行发现测试确认至少返回 `SIM::VAUNIX_LMS::1`；实机未出现时关闭厂商示例程序并重新插拔 USB。
3. 核对资源中的序列号，而不是记录 SDK 临时 `DEVID`。
4. 连接后查看总览范围和能力；快速脉冲、Chirp、BLX 序列只能按驱动真实报告使用。
5. 功率使用绝对 dBm，不能把 `GetPowerLevel` 的相对衰减语义混入 UI；当前回读使用 `GetAbsPowerLevel`。
6. LMS-802 的 `GetFrequencyStepEx` 报 BAD_PARAMETER 时确认已更新 LMS/BLX 能力分流版本；LMS 只使用扫频时间，总览不依赖 BLX 步长读取。保留其他接口的具体错误码，不笼统忽略 BAD_PARAMETER。

### Newport 已响应但无法识别或扫描停止

1. 关闭 Newport 原软件，核对 COM 端口和控制器地址；保留报错中的 VE 与 ID? 完整回复。
2. 当前识别支持 `SMC_CC - Controller-driver version 3.1.2` 和 `PR50CC_PN:B2210116_UD:01/10/2021`。若相同回包仍被拒绝，先确认启动的项目目录已更新 `src/rigol_control/drivers/newport_smc100.py` 并完全重启。
3. 控制器版本与旋转台身份分别验证；不要为连接成功而跳过 PR50CC 型号检查或写入其他型号配置。
4. 扫描前确认 READY，检查运行目录的 `rotation.csv` 区分忙时触发、累计跳增、超时、限位与设备错误；降低频率或调整步长/稳定参数后重新验收。
5. 0.7.20 手动界面显示中文状态与 `0xXX`：READY 可直接定位，未参考且无硬件错才寻原点，DISABLE 显式恢复使能；ESP 台配置错误和配置模式不自动复位。完整状态表见[Newport 手动恢复](NEWPORT_ROTATION_CN.md#状态与手动恢复0720)。没有现场旧状态码时先修复/验收可复现软件路径，不能据旧报错声称实机已恢复。
6. “重试停止 / 清理”表示原手动任务或扫描停止尚未确认。保留原 owner 与租约，不能直接释放占用；必要重连仅用于停止和读状态，不重放寻原点、使能或定位。停止确认后重新读取位置，再继续实验。

### 鼎阳扫描或脉冲 BUS 不符合预期

1. 保存完整 `*IDN?`、固件和错误，核对普通 SSG3021X 分支，勿改名称冒充支持型号。
2. 分别确认 RF、MOD、扫描开关和实际脉冲源/触发，编辑框不代表仪器已接受。
3. 扫描检查 SINGLE 是否执行及两级触发；脉冲检查内部源、BUS、PULM=1、MOD=1。
4. BUS 回读为 AUTO 或 ESR 报错时，视作未成功应用，不反复自动触发；`*ESR?` 读后清除。
5. 失联不代表停止，重连只读状态，必要时面板关闭 RF；确认扫描 OFF 后再释放占用。
6. 具体查询、接口和操作顺序见[鼎阳故障处理](SIGLENT_SSG_CN.md#12-诊断与故障处理)。

### 便携发行版启动或迁移异常

1. 核对使用的是 `dist/release/` 或 GitHub Release 的编译产物，而不是仓库根目录旧小型启动器。
2. 目录包完整解压并保留 `_internal/`；单文件版本核对临时目录可用及程序旁 `data/` 可写。
3. 配置丢失先检查是否复制 `data/`，再核对 `--data-dir` 与 `RIGOL_GUI_DATA_DIR`；不从旧 AppData 自动推断用户意图。
4. 界面能启动但硬件失败时检查对应 Windows 驱动与厂商 DLL，不要求用户补装 Python。
5. 使用 `SHA256SUMS.txt` 验证文件，并记录 `release-manifest.json`、系统版本和具体错误。

### 旧源码版迁移后快捷方式无法启动

1. 确认复制了整个项目目录，包含 EXE、`src`、`tools`；从该目录运行 `create_shortcut.cmd` 重建旧链接。
2. 直接运行 `Lab Control Center.exe`，读取弹窗和 `%LOCALAPPDATA%\RigolGeneratorControl\logs\launcher-*.log`。
3. 确认目标电脑具备 64 位 Python 3.10+、PyQt6 和所需仪器依赖；自定义解释器位置可用 `LAB_CONTROL_PYTHON` 指定。启动器不自动安装依赖。

## 17. 新变更记录模板

```markdown
### x.y.z — YYYY-MM-DD

需求：
- 用户要解决的问题。

实现：
- 修改的模块和运行路径。

关键决策：
- 选择方案、替代方案及原因。

兼容性：
- 配置、任务、数据文件、设备和 API 影响。

验证：
- 自动测试命令和结果。
- 虚拟环境结果。
- 实机型号、固件、接线和结果；未执行时明确写“未实机验证”。

文档/产物：
- README、用户手册、截图、PDF 和版本号更新位置。
```

维护负责人在合并前应确认：实现、测试、虚拟路径、用户文档、开发日志和版本号六者一致。任何涉及硬件安全、触发语义、数据完整性或持久化兼容性的改动，都应在代码评审中作为单独检查项。
