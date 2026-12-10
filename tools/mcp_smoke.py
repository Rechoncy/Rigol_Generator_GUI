"""Exercise a packaged MCP server with the official client and virtual devices."""
from __future__ import annotations

import asyncio
import secrets
import tempfile
from pathlib import Path

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from rigol_control.connections import DeviceConnectionManager
from rigol_control.mcp_control import AccessMode, LabControl
from rigol_control.mcp_service import McpListener
from rigol_control.models import DeviceKind, DeviceRecord
from rigol_control.repository import DeviceRepository
from rigol_control.virtual_lab import VIRTUAL_DG_RESOURCE, VIRTUAL_DG2_RESOURCE, VIRTUAL_NI_RESOURCE


async def _client(listener, token, control, first, second, ni):
    url = f"http://127.0.0.1:{listener.port}/mcp"
    async with httpx.AsyncClient(trust_env=False, timeout=8) as client:
        for _ in range(100):
            if listener.server.started:
                break
            if not listener.active:
                raise RuntimeError(f"MCP listener stopped: {listener.error}")
            await asyncio.sleep(0.025)
        assert (await client.post(url, json={})).status_code == 401
        client.headers["Authorization"] = f"Bearer {token}"
        async with streamable_http_client(url, http_client=client) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                names = {t.name for t in (await session.list_tools()).tools}
                assert {"get_guide", "list_devices", "get_status", "get_capabilities", "preview_scan",
                        "start_scan", "stop_scan", "set_parameters", "set_output", "read_output",
                        "add_device", "rename_device", "delete_device"} <= names
                guide = await session.call_tool("get_guide", {})
                assert not guide.isError and "同型号" in guide.content[0].text
                resource = await session.read_resource("lab://guide/mcp")
                assert "list_devices" in resource.contents[0].text
                rows = await session.call_tool("list_devices", {"query": "DG4162"})
                assert not rows.isError and first.id in str(rows.content) and second.id in str(rows.content)
                args = {"device": second.name, "channel": 2, "enabled": True, "request_id": "test-output"}
                assert (await session.call_tool("set_output", args)).isError
                registration = {"kind": "dg4000", "name": "备用光源", "resource": "SIM::DG4000::spare",
                                "request_id": "register-spare"}
                assert (await session.call_tool("add_device", registration)).isError
                control.set_access_mode(AccessMode.DEVICE_MANAGEMENT)
                added = await session.call_tool("add_device", registration)
                assert not added.isError, str(added.content)
                spare_id = added.structuredContent["id"]
                rename = {"device": "备用光源", "new_name": "备用泵浦", "request_id": "rename-spare"}
                renamed = await session.call_tool("rename_device", rename)
                assert not renamed.isError and renamed.structuredContent["id"] == spare_id
                assert (await session.call_tool("rename_device", rename)).structuredContent == renamed.structuredContent
                listed = await session.call_tool("list_devices", {"query": "备用泵浦"})
                assert spare_id in str(listed.content)
                assert (await session.call_tool("set_output", args)).isError
                deleted = await session.call_tool("delete_device", {"device_id": spare_id, "request_id": "remove-spare"})
                assert not deleted.isError and deleted.structuredContent["id"] == spare_id
                assert spare_id not in str((await session.call_tool("list_devices", {})).content)
                control.set_control_mode(True)
                result = await session.call_tool("set_output", args)
                assert not result.isError, str(result.content)
                assert result.structuredContent["id"] == second.id
                assert result.structuredContent["confirmation"] == "confirmed"
                result = await session.call_tool("set_parameters", {
                    "device": second.name, "channel": 2, "request_id": "test-amplitude",
                    "settings": [{"parameter": "amplitude", "value": 200, "unit": "mVpp"}]})
                assert not result.isError and result.structuredContent["confirmation"] == "confirmed", str(result.content)
                assert not (await session.call_tool("set_output", dict(args, enabled=False, request_id="test-off"))).isError
                spec = {"axes": [{"device": second.name, "channel": 2, "parameter": "frequency",
                                  "unit": "kHz", "start": 10, "step": 1, "count": 2}],
                        "ni": {"device": ni.name, "counter": "ctr0", "terminal": "PFI0"}}
                preview = await session.call_tool("preview_scan", {"spec": spec})
                assert not preview.isError and preview.structuredContent["source_ids"] == [second.id]
                spec["axes"][0]["device"] = "id:" + second.id
                started = await session.call_tool("start_scan", {"spec": spec, "request_id": "test-scan"})
                assert not started.isError, str(started.content)
                run_id = started.structuredContent["run_id"]
                try:
                    control.manager.virtual_lab.emit_trigger(ni.resource)
                    for _ in range(100):
                        status = await session.call_tool("get_status", {})
                        if status.structuredContent["scan"]["software_point_index"] == 0:
                            break
                        await asyncio.sleep(0.025)
                    else:
                        raise AssertionError("MCP virtual scan did not reach P0")
                finally:
                    stopped = await session.call_tool("stop_scan", {"run_id": run_id})
                    assert not stopped.isError and not stopped.structuredContent["devices_reserved"], str(stopped.content)
                return {"authenticated": True, "read_only_enforced": True, "tools": sorted(names),
                        "registry_crud": True, "selected_by_name": True, "channel_2_verified": True, "ni_scan_stopped": True}


def run():
    with tempfile.TemporaryDirectory() as tmp:
        repo = DeviceRepository(Path(tmp))
        manager = DeviceConnectionManager()
        control = LabControl(repo, manager)
        records = []
        for name, resource in (("探测光", VIRTUAL_DG_RESOURCE), ("泵浦光", VIRTUAL_DG2_RESOURCE)):
            record = repo.save(DeviceRecord.create(kind=DeviceKind.DG4000, name=name, resource=resource))
            manager.connect(record)
            records.append(record)
        first, second = records
        ni = repo.save(DeviceRecord.create(kind=DeviceKind.NI_DAQ, name="实验触发", resource=VIRTUAL_NI_RESOURCE))
        manager.connect(ni)
        previous = [manager.virtual_lab.generator_snapshot(r.resource).channels for r in records]
        listener = McpListener(control)
        token = secrets.token_urlsafe(32)
        listener.start(token, port=0)
        try:
            result = asyncio.run(_client(listener, token, control, first, second, ni))
            after = [manager.virtual_lab.generator_snapshot(r.resource).channels for r in records]
            assert previous[0] == after[0] and previous[1][0] == after[1][0]
            assert after[1][1].amplitude_vpp == 0.2 and not after[1][1].output and after[1][1].frequency_hz == 1e4
            return result
        finally:
            listener.stop()
            listener.thread.join(5)
            manager.close_all()
            if listener.active:
                raise RuntimeError("MCP listener failed to stop")
