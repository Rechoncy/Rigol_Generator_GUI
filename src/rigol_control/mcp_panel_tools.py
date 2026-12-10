"""MCP schemas for operations shared with the device center panels."""
from __future__ import annotations

import asyncio
from dataclasses import asdict
import json
from typing import Annotated, Any, Literal

from mcp.types import ToolAnnotations
from pydantic import Field, JsonValue, StrictBool, model_validator

from .mcp_scan import DeviceRef, InputModel, RequestID
from .models import DeviceKind
from .services import DeviceDiscoveryService


class Panel(InputModel):
    scope: Literal["center", "device", "linkage", "updates"]
    device: DeviceRef | None = None

    @model_validator(mode="after")
    def check_target(self):
        if (self.scope == "device") != (self.device is not None):
            raise ValueError("仅 device 面板需要且必须指定设备名称或 id:<ID>")
        return self


Result = dict[str, Any]
Ref = Annotated[str, Field(min_length=1, max_length=64)]
Offset = Annotated[int, Field(ge=0, strict=True)]
PageSize = Annotated[int, Field(ge=1, le=256, strict=True)]


def register_panel_tools(app, control):
    readonly = ToolAnnotations(readOnlyHint=True)

    def workspace():
        if control.workspace is None:
            raise RuntimeError("此操作需要运行中的设备中心桌面服务")
        return control.workspace

    @app.tool()
    async def discover_devices(kind: DeviceKind) -> list[Result]:
        """枚举所选类别的 VISA、NI、Vaunix 或串口资源。需实机控制权限。不会登记设备或连接输出。"""
        def discover():
            control._require_write()
            return [asdict(row) for row in DeviceDiscoveryService().discover(kind)]
        return await asyncio.to_thread(discover)

    @app.tool()
    async def edit_device(device: DeviceRef, kind: DeviceKind, resource: str, connection: str,
                          request_id: RequestID) -> Result:
        """修改已断开登记的类别、资源地址与连接说明。保留 ID；先关闭此设备面板。需要设备管理权限。"""
        return await asyncio.to_thread(control.edit_device, device, kind, resource, connection, request_id)

    @app.tool(annotations=readonly)
    async def read_motion_state(device: DeviceRef) -> Result:
        """即时读取空闲 Newport 波片架的实际角度、速度、控制器状态码和恢复提示。"""
        return await asyncio.to_thread(control.read_motion_state, device)

    @app.tool()
    async def set_connection(device: DeviceRef, connected: StrictBool, request_id: RequestID) -> Result:
        """通过设备中心连接或断开一台仪器。按 request_id 查受理结果，list_devices 核对实际连接。"""
        target = Panel(scope="device", device=device)
        return await asyncio.to_thread(workspace().center, target, "connect" if connected else "disconnect",
                                       None, False, request_id)

    @app.tool()
    async def send_scpi(device: DeviceRef, command: Annotated[str, Field(min_length=1, max_length=8192)],
                        request_id: RequestID) -> Result:
        """在 DG、SSG 或通用 SCPI 控制台执行一行命令。需实机控制。用 get_panel_request 按请求 ID 读取响应或错误。"""
        if not command.strip() or "\n" in command or "\r" in command:
            raise ValueError("请提供一行 SCPI 命令")
        return await asyncio.to_thread(workspace().console, Panel(scope="device", device=device), command, request_id)

    @app.tool()
    async def manage_center(action: Literal["probe_saved", "create_virtual_lab", "export_configuration",
                                            "import_configuration"], request_id: RequestID,
                            path: str | None = None, reconnect: StrictBool = False) -> Result:
        """刷新已登记设备、创建并连接虚拟实验室，或导出/备份后导入完整配置。配置文件用绝对 .json 路径。"""
        archive = action in ("export_configuration", "import_configuration")
        if archive != (path is not None) or (reconnect and action != "import_configuration"):
            raise ValueError("配置导入导出需要 path，reconnect 只适用于导入")
        return await asyncio.to_thread(workspace().center, Panel(scope="center"), action, path, reconnect, request_id)

    @app.tool()
    async def open_control_panel(target: Panel, request_id: RequestID,
                                 action: Literal["open", "close"] = "open") -> Result:
        """打开或关闭一个设备设置或跨设备联动面板。随后使用 inspect_panel 读取当前页。"""
        return await asyncio.to_thread(workspace().open_close, target, action, request_id)

    @app.tool(annotations=readonly)
    async def inspect_panel(target: Panel, search: str = "", offset: Offset = 0, limit: PageSize = 100) -> Result:
        """读取面板状态和当前页可见控件。返回 ref、语义键、标签、可用性、值及选项。同名设备用稳定 ID。"""
        return await asyncio.to_thread(workspace().inspect, target, search, offset, limit)

    @app.tool()
    async def use_panel_control(target: Panel, ref: Ref, operation: Literal["click", "set", "cells", "select_rows"],
                                request_id: RequestID, value: JsonValue = None) -> Result:
        """操作已发现的面板控件。click 执行动作或导航。set 设置字段或标签页。cells 编辑点表，select_rows 选行。
        含单位用 {value,unit}，选项用唯一文本、数据或索引。cells 用 [{row,column,value}]，行列从 0 起。
        返回受理回执。使用 get_panel_request 和 inspect_panel 核对执行、对话框及仪器结果。"""
        signature = json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)
        return await asyncio.to_thread(workspace().operate, target, ref, operation, value, request_id, signature)

    @app.tool(annotations=readonly)
    async def read_panel_data(target: Panel, ref: Ref, offset: Offset = 0,
                              limit: Annotated[int, Field(ge=1, le=2000)] = 100) -> Result:
        """按行读取点表及其选中行，按字符读取文本，或按每通道样本数读取当前可见波形。offset 从 0 起。"""
        return await asyncio.to_thread(workspace().read_detail, target, ref, offset, limit)

    @app.tool(annotations=readonly)
    async def read_analog_samples(device: DeviceRef, first: Offset | None = None, limit: PageSize = 128,
                                  acquisition_id: str | None = None) -> Result:
        """按绝对采样序号读取 NI 或 Newport 联动采集缓存的各通道电压、采样率和下一序号。续读传采集 ID。"""
        return await asyncio.to_thread(workspace().samples, device, first, limit, acquisition_id)

    @app.tool(annotations=readonly)
    async def get_panel_request(request_id: RequestID, offset: Offset = 0,
                                limit: Annotated[int, Field(ge=1, le=2000, strict=True)] = 2000) -> Result:
        """查询面板请求。delivery 为 dispatched 时窗口已接收。send_scpi 另有 scpi.state、
        reply 或 error，切页或关闭后仍可读取。长回复按字符用 offset、limit 续读。"""
        return await asyncio.to_thread(workspace().receipt, request_id, offset, limit)

    @app.tool()
    async def answer_panel_dialog(target: Panel, dialog_ref: Ref, button_ref: Ref, request_id: RequestID) -> Result:
        """回应 inspect_panel 返回的本软件目标面板对话框。先核对提示原文和按钮，使用二者的 ref。"""
        return await asyncio.to_thread(workspace().answer, target, dialog_ref, button_ref, request_id)
