"""Loopback Streamable HTTP endpoint for the running device center."""
from __future__ import annotations

import asyncio
import hmac
import os
import secrets
import socket
from threading import Thread
from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import Field, StrictBool
from starlette.responses import PlainTextResponse
import uvicorn

from .mcp_scan import Channel, DeviceRef, RequestID, ScanSpec, Setting
from .mcp_panel_tools import register_panel_tools
from .models import DeviceKind
from .runtime import bundle_root, is_frozen


PORT = 18765
TOKEN_ENV = "LAB_CONTROL_MCP_TOKEN"
GUIDES = {"mcp": "MCP_CN.md", "devices": "USER_MANUAL_CN.md", "ssg": "SIGLENT_SSG_CN.md",
          "newport": "NEWPORT_ROTATION_CN.md", "triggers": "DG4000_TRIGGER_AUDIT_CN.md",
          "configuration": "CONFIG_BACKUP_CN.md"}
Topic = Literal["mcp", "devices", "ssg", "newport", "triggers", "configuration"]
DisplayName = Annotated[str, Field(min_length=1, max_length=512, description="设备中心自定义显示名称")]
Result = dict[str, Any]


def registration_command(port=PORT):
    return f"codex mcp add lab-control --url http://127.0.0.1:{port}/mcp --bearer-token-env-var {TOKEN_ENV}"


def user_token():
    """Persist the bearer outside portable data, backups, commands and logs."""
    import winreg
    import ctypes
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, "Environment", access=winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
        try:
            token, _ = winreg.QueryValueEx(key, TOKEN_ENV)
        except FileNotFoundError:
            token = os.environ.get(TOKEN_ENV) or secrets.token_urlsafe(32)
            created = True
        else:
            created = False
        if not isinstance(token, str) or len(token) < 32 or not token.isascii() or not all(
            c.isalnum() or c in "-_.~+=" for c in token
        ):
            raise ValueError(f"用户环境变量 {TOKEN_ENV} 需要至少 32 个有效的令牌字符")
        if created:
            winreg.SetValueEx(key, TOKEN_ENV, 0, winreg.REG_SZ, token)
            ctypes.windll.user32.SendMessageTimeoutW(0xffff, 0x001a, 0, ctypes.c_wchar_p("Environment"),
                                                     0x0002, 500, None)
    return token


def guide(topic):
    if topic not in GUIDES:
        raise ValueError("未知的使用说明主题")
    root = bundle_root() / ("release/docs" if is_frozen() else "docs")
    return (root / GUIDES[topic]).read_text(encoding="utf-8-sig")


def create_mcp(control, port):
    host = f"127.0.0.1:{port}"
    app = FastMCP("Lab Control Center", instructions=(
        "先调用 get_guide 和 list_devices，核对自定义名称、资源地址和设备 ID。用 id:<ID> 定位同型号设备。"
        "设备管理模式允许添加、改名、按 ID 删除离线登记。添加需要用户提供或核实的资源地址。"
        "get_status 是缓存，read_output 才会回读。先 preview_scan，再用同一组设备 ID 启动。"
        "全功能设备操作使用 open_control_panel、inspect_panel 和 use_panel_control，随后核对面板和实际回读。"
        "NI 原始数据用 read_analog_samples，可见波形用 read_panel_data，Newport 状态用 read_motion_state。"
        "send_scpi 后用 get_panel_request 按请求 ID 读取 scpi.state 及回复或错误。"
        "任何未确认下发先核对状态，不要用新的 request_id 重发。"),
        host="127.0.0.1", port=port, stateless_http=True, json_response=True, log_level="WARNING",
        transport_security=TransportSecuritySettings(allowed_hosts=[host], allowed_origins=[f"http://{host}"]))
    readonly = ToolAnnotations(readOnlyHint=True, openWorldHint=False)

    @app.resource("lab://guide/{topic}", mime_type="text/markdown")
    def manual(topic: str) -> str:
        """内置说明主题 mcp、devices、ssg、newport、triggers、configuration。"""
        return guide(topic)

    @app.tool(annotations=readonly)
    def get_guide(topic: Topic = "mcp") -> str:
        """阅读应用内置使用手册及 MCP 调用示例。"""
        return guide(topic)

    @app.tool(annotations=readonly)
    async def list_devices(query: str = "") -> list[Result]:
        """按自定义名称、型号、设备 ID、序列号或资源地址搜索已保存设备，包含离线项。"""
        return await asyncio.to_thread(control.directory.search, query)

    @app.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=False))
    async def add_device(kind: DeviceKind, name: DisplayName, resource: str, request_id: RequestID,
                         connection: str = "") -> Result:
        """在设备中心登记仪器，返回新 ID。resource 填确切地址或 NI 设备名，connection 为可选显示说明。仅保存记录。"""
        return await asyncio.to_thread(control.add_device, kind, name, resource, request_id, connection)

    @app.tool(annotations=ToolAnnotations(readOnlyHint=False, openWorldHint=False))
    async def rename_device(device: DeviceRef, new_name: DisplayName, request_id: RequestID) -> Result:
        """修改软件内的仪器显示名称，保留设备 ID、参数和会话。同型号或同名时使用 id:<ID>。"""
        return await asyncio.to_thread(control.rename_device, device, new_name, request_id)

    @app.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True, openWorldHint=False))
    async def delete_device(device_id: Annotated[str, Field(min_length=1, description="list_devices 返回的稳定设备 ID")],
                            request_id: RequestID) -> Result:
        """按 ID 移除一条已断开且空闲的仪器登记。保留历史参数、任务和运行日志。"""
        return await asyncio.to_thread(control.delete_device, device_id, request_id)

    @app.tool(annotations=readonly)
    async def get_capabilities(device: DeviceRef) -> Result:
        """查询指定设备的通道、参数、单位、型号限制与控制可用性。"""
        return await asyncio.to_thread(control.capabilities, device)

    @app.tool(annotations=readonly)
    async def get_status(device: DeviceRef | None = None) -> Result:
        """查看接入模式、MCP 扫描 ID、计数、占用和最近有时间戳的仪器配置回读。"""
        return await asyncio.to_thread(control.status, device)

    @app.tool(annotations=readonly)
    async def read_output(device: DeviceRef, channel: Channel) -> Result:
        """对已连接且空闲的信号源执行一次配置回读，指定 DG 的 CH1 或 CH2。"""
        return await asyncio.to_thread(control.read_output, device, channel)

    @app.tool(annotations=readonly)
    async def preview_scan(spec: ScanSpec) -> Result:
        """展开同步或笛卡尔扫描，显示绑定 ID、总点数和前五点，无仪器 I/O。"""
        return await asyncio.to_thread(control.preview_scan, spec)

    @app.tool()
    async def set_parameters(device: DeviceRef, channel: Channel,
                             settings: Annotated[list[Setting], Field(min_length=1, max_length=2)],
                             request_id: RequestID) -> Result:
        """实机控制。设置频率、DG 幅度（峰峰值、有效值或有限负载 dBm）或 RF 功率，回读指定通道确认。"""
        return await asyncio.to_thread(control.set_parameters, device, channel, settings, request_id)

    @app.tool()
    async def set_output(device: DeviceRef, channel: Channel, enabled: StrictBool, request_id: RequestID) -> Result:
        """实机控制。开启或关闭指定输出，返回仪器回读。"""
        return await asyncio.to_thread(control.set_output, device, channel, enabled, request_id)

    @app.tool()
    async def start_scan(spec: ScanSpec, request_id: RequestID) -> Result:
        """实机控制。布防 NI 步进、跨设备联动或鼎阳原生外触发列表，返回 run_id。"""
        return await asyncio.to_thread(control.start_scan, spec, request_id)

    @app.tool()
    async def stop_scan(run_id: str) -> Result:
        """实机控制。停止对应的 MCP 扫描。停止未确认时保留占用，可按原 run_id 重试。"""
        return await asyncio.to_thread(control.stop_scan, run_id)

    register_panel_tools(app, control)
    return app


class BearerApp:
    def __init__(self, app, token):
        self.app = app
        self._expected = b"Bearer " + token.encode("ascii")

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            headers = [v for k, v in scope["headers"] if k == b"authorization"]
            if len(headers) != 1 or not hmac.compare_digest(headers[0], self._expected):
                response = PlainTextResponse("Bearer token required", status_code=401,
                                              headers={"WWW-Authenticate": "Bearer"})
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


class McpListener:
    def __init__(self, control):
        self.control = control
        self.thread = None
        self.server = None
        self.port = None
        self.error = None

    @property
    def active(self):
        return self.thread is not None and self.thread.is_alive()

    def start(self, token: str, port=PORT):
        if self.active:
            raise RuntimeError("本机 MCP 服务已经启动或正在关闭")
        if not token:
            raise ValueError("未设置本机令牌")
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            sock.bind(("127.0.0.1", port))
            self.port = sock.getsockname()[1]
            self.control.set_control_mode(False)
            app = BearerApp(create_mcp(self.control, self.port).streamable_http_app(), token)
            self.server = uvicorn.Server(uvicorn.Config(
                app, loop="asyncio", http="h11", ws="none", lifespan="on",
                log_config=None, access_log=False, proxy_headers=False))
            self.error = None

            def serve():
                try:
                    asyncio.run(self.server.serve(sockets=[sock]))
                except (Exception, SystemExit) as exc:
                    self.error = str(exc)
                finally:
                    self.control.set_control_mode(False)
                    sock.close()

            self.thread = Thread(target=serve, name="lab-control-mcp", daemon=True)
            self.thread.start()
        except BaseException:
            sock.close()
            raise

    def stop(self):
        self.control.set_control_mode(False)
        if self.server is not None:
            self.server.should_exit = True
