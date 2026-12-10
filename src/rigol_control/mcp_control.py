"""Application operations behind the authenticated, local MCP endpoint."""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from math import isclose
from threading import Event, RLock
from uuid import uuid4

from .drivers.dg4000 import dg4000_capabilities
from .drivers.siglent_ssg import SiglentSsgDriver, capabilities as ssg_capabilities
from .mcp_devices import DeviceDirectory
from .mcp_scan import ScanPlan, axis_for, software_writer
from .linkage import generate_linkage_points
from .models import DeviceKind, DeviceRecord
from .scan import ScanMode


SOURCES = (DeviceKind.DG4000, DeviceKind.SIGLENT_SSG, DeviceKind.VAUNIX_LMS)


class AccessMode(str, Enum):
    READ_ONLY = "read_only"
    DEVICE_MANAGEMENT = "device_management"
    CONTROL = "control"


@dataclass
class Run:
    id: str
    plan: ScanPlan
    controller: object
    startup_done: Event = field(default_factory=Event)
    released: bool = False

    def status(self):
        snap = self.controller.snapshot()
        sw = set(self.plan.sources) - self.plan.native
        return {"run_id": self.id, "state": snap.state.value, "error": snap.error,
                "devices_reserved": not self.released, "source_ids": list(self.plan.sources),
                "ni_id": self.plan.ni.id if self.plan.ni else None,
                "ni_edges": snap.received_count if self.plan.ni else None,
                "software_points_applied": snap.applied_count if sw else None,
                "software_backlog": snap.backlog if sw else None,
                "software_point_index": snap.current_index if sw else None,
                "native": {key: {"received": None, "backlog": None, "point": None}
                           for key in self.plan.native}}


class LabControl:
    def __init__(self, repository, manager, *, admit=None, registry_guard=None, registry_changed=None):
        self.directory = DeviceDirectory(repository, manager)
        self.manager = manager
        # In the desktop app admission runs on the GUI thread alongside manual
        # commands, imports and update handoffs. I/O always stays on the caller.
        self.admit = admit or (lambda records, action: action())
        self.registry_guard = registry_guard
        self.registry_changed = registry_changed
        self.workspace = None
        self._lock = RLock()
        self._mode = AccessMode.READ_ONLY
        self.access_generation = 0
        self._run: Run | None = None
        self._requests = OrderedDict()

    @property
    def mode(self):
        with self._lock:
            return self._mode

    @property
    def writable(self):
        return self.mode is AccessMode.CONTROL

    def set_access_mode(self, mode):
        with self._lock:
            next_mode = AccessMode(mode)
            if self._mode is not next_mode:
                self.access_generation += 1
                self._mode = next_mode

    def set_control_mode(self, enabled: bool):
        self.set_access_mode(AccessMode.CONTROL if enabled else AccessMode.READ_ONLY)

    def _require_write(self):
        if not self.writable:
            raise PermissionError("实机控制需要在设备中心的“Codex 接入”中选择“实机控制”。")

    def _require_registry_write(self):
        if self.mode is AccessMode.READ_ONLY:
            raise PermissionError("当前为只读模式。请在设备中心的“Codex 接入”中选择“设备管理”。")

    def _resolve(self, device):
        return self.directory.resolve(device, self.directory.repository.list())

    def capabilities(self, device):
        record = self._resolve(device)
        row = self.directory.describe(record)
        kind = record.kind
        source = kind in SOURCES
        limits = None
        if kind is DeviceKind.DG4000:
            profile = dg4000_capabilities(row["identity"] or "")
            limits = asdict(profile)
            source = profile.model_recognized
        elif kind is DeviceKind.SIGLENT_SSG:
            profile = ssg_capabilities(row["identity"] or "")
            limits = asdict(profile)
            source = profile.known
        elif kind is DeviceKind.VAUNIX_LMS and row["connected"]:
            limits = asdict(self.manager.vaunix_device_for(record).capabilities)
        dg = kind is DeviceKind.DG4000
        return {**row, "channels": ([1, 2] if dg else [1]) if kind in SOURCES else [],
                "parameters": ({"frequency": ["Hz", "kHz", "MHz", "GHz"],
                                **({"amplitude": ["mVpp", "Vpp", "mVrms", "Vrms", "dBm"]} if dg else {"rf_power": ["dBm"]})}
                               if kind in SOURCES else {}),
                "limits": limits, "supports_output": source, "supports_ni_step": source,
                "scan_parameters": (["frequency", "amplitude", "phase", "psk_phase", "fsk_frequency"] if dg
                                    else ["frequency", "rf_power"] if kind in SOURCES else []),
                "supports_native_external": source and kind is DeviceKind.SIGLENT_SSG,
                "is_trigger_counter": kind is DeviceKind.NI_DAQ,
                "panel": {"scope": "device", "device": f"id:{record.id}"},
                "panel_control_available": self.workspace is not None and self.writable,
                "control_available": source and row["connected"] and self.writable}

    def status(self, device=None):
        with self._lock:
            run = self._run
        result = {"mode": self.mode.value,
                  "scan": run.status() if run else None}
        if device is not None:
            record = self._resolve(device)
            result["device"] = dict(self.directory.describe(record), owner=self.manager.lease_owner(record.id))
            if record.kind in SOURCES:
                result["channels"] = self.manager.cached_outputs(record)
        return result

    def _reserve(self, owner, records, bindings, *, write):
        def reserve():
            with self._lock:
                if write:
                    self._require_write()
                saved = self.directory.repository.list()
                for ref, expected in bindings.items():
                    if self.directory.resolve(ref, saved).id != expected:
                        raise ValueError("名称对应的设备已变化，请重新核对设备 ID")
                current = {r.id: r for r in saved}
                for record in records:
                    now = current.get(record.id)
                    if now is None or (now.kind, now.resource) != (record.kind, record.resource):
                        raise ValueError("设备地址或类型已变化，请重新选择设备")
                    self.manager.assert_manual_access(record)
                    info = self.manager.info(record)
                    if not info.connected:
                        raise ValueError(f"请先在设备中心连接“{record.name}” ({record.resource})")
                    if write and record.kind is DeviceKind.DG4000 and not dg4000_capabilities(info.identity).model_recognized:
                        raise ValueError("连接身份不能确认是支持的 DG4000 型号")
                self.manager.acquire_devices(owner, tuple(r.id for r in records))
        self.admit(records, reserve)

    def _once(self, request_id, signature, action, *, registry=False):
        # Only an explicitly new request may attempt a write again after an
        # unknown result. Concurrent duplicate calls never enter the driver.
        with self._lock:
            if registry:
                self._require_registry_write()
            else:
                self._require_write()
            if request_id in self._requests:
                key, result, error = self._requests[request_id]
                if key != signature:
                    raise ValueError("该 request_id 已用于另一组参数")
                if error:
                    raise RuntimeError(error)
                if result is None:
                    raise RuntimeError("同一请求正在执行，请查询 get_status")
                return result
            self._requests[request_id] = (signature, None, None)
        try:
            result = action()
        except Exception as exc:
            with self._lock:
                self._requests[request_id] = (signature, None, str(exc))
            raise
        else:
            with self._lock:
                self._requests[request_id] = (signature, result, None)
            return result
        finally:
            with self._lock:
                if len(self._requests) > 256:
                    for key, (_, result, error) in list(self._requests.items()):
                        if key != request_id and (result is not None or error is not None):
                            del self._requests[key]
                            break

    def _change_registry(self, request_id, signature, reference, change):
        def submit():
            expected = self._resolve(reference) if reference is not None else None

            def commit():
                with self._lock:
                    self._require_registry_write()
                    current = None
                    if expected is not None:
                        current = self._resolve(reference)
                        if (expected.id, expected.kind, expected.resource) != (current.id, current.kind, current.resource):
                            raise ValueError("设备绑定已变化，请重新核对设备 ID 和资源地址")
                        if self.registry_guard:
                            self.registry_guard(signature[0], current)
                    record, changed = change(current)
                    if changed and self.registry_changed:
                        self.registry_changed(signature[0], record)
                    return {"id": record.id, "name": record.name, "kind": record.kind.value,
                            "resource": record.resource, "changed": changed}

            return self.admit((), commit)

        return self._once(request_id, signature, submit, registry=True)

    def add_device(self, kind, name, resource, request_id, connection=""):
        def add(_current):
            record = DeviceRecord.create(kind=DeviceKind(kind), name=name, resource=resource, connection=connection)
            return self.directory.repository.save(record), True

        return self._change_registry(request_id, ("add", kind, name, resource, connection), None, add)

    def rename_device(self, device, new_name, request_id):
        def rename(current):
            name = new_name.strip()
            if name == current.name:
                return current, False
            return self.directory.repository.save(current.updated(name=name)), True

        return self._change_registry(request_id, ("rename", device, new_name), device, rename)

    def delete_device(self, device_id, request_id):
        key = device_id.strip()
        reference = key if key.casefold().startswith("id:") else f"id:{key}"

        def delete(current):
            with self.manager.removing_offline_record(current):
                if not self.directory.repository.delete(current.id):
                    raise ValueError("设备记录已被删除，请重新核对设备列表")
            return current, True

        return self._change_registry(request_id, ("delete", reference), reference, delete)

    def edit_device(self, device, kind, resource, connection, request_id):
        def edit(record):
            new = record.updated(kind=DeviceKind(kind), resource=resource.strip(), connection=connection.strip())
            if (new.kind, new.resource, new.connection) == (record.kind, record.resource, record.connection):
                return record, False
            with self.manager.removing_offline_record(record):
                return self.directory.repository.save(new), True
        return self._change_registry(request_id, ("edit", device, kind, resource, connection), device, edit)

    def read_motion_state(self, device):
        record = self._resolve(device)
        if record.kind is not DeviceKind.NEWPORT_SMC100:
            raise ValueError("请选择 Newport SMC100 旋转台")
        owner = f"mcp-output:{uuid4()}"
        self._reserve(owner, [record], {device: record.id}, write=False)
        try:
            stage = self.manager.newport_device_for(record)
            position = stage.position()
            state = stage.status()
            return {"id": record.id, "position_deg": position, "velocity_deg_s": stage.velocity(),
                    "state": state.state, "error": state.error, "ready": state.ready,
                    "description": state.description, "guidance": state.guidance,
                    "read_at": datetime.now(timezone.utc).isoformat()}
        finally:
            self.manager.release_devices(owner)

    def _driver(self, record):
        if record.kind is DeviceKind.DG4000:
            return self.manager.dg_driver_for(record)
        if record.kind is DeviceKind.SIGLENT_SSG:
            session = self.manager.session_for(record)
            driver = SiglentSsgDriver(session)
            driver.caps = ssg_capabilities(session.identity)
            return driver
        return self.manager.vaunix_device_for(record)

    def _output(self, device, channel, *, settings=None, enabled=None):
        record = self._resolve(device)
        dg = record.kind is DeviceKind.DG4000
        if record.kind not in SOURCES or channel not in ((1, 2) if dg else (1,)):
            raise ValueError("该设备或通道不支持输出操作，使用 get_capabilities 查看支持范围")
        write = settings is not None or enabled is not None
        values = ()
        native = None
        if settings is not None:
            if len({s.parameter for s in settings}) != len(settings):
                raise ValueError("同一通道不能重复指定同一参数")
            native = next((s for s in settings if dg and s.parameter == "amplitude" and
                           s.unit in ("Vrms", "mVrms", "dBm")), None)
            axes = [axis_for(record, channel, s.parameter, s.unit, s.value, 0, 1)
                    for s in settings if s is not native]
            if axes:
                values = generate_linkage_points(axes, ScanMode.SYNCHRONOUS)[0].grouped()[record.id]
        owner = f"mcp-output:{uuid4()}"
        self._reserve(owner, [record], {device: record.id}, write=write)
        try:
            driver = self._driver(record)
            if values:
                writer = software_writer(self.manager, record, [values])
                writer.validate_step_values(values)
                if record.kind is DeviceKind.SIGLENT_SSG:
                    writer.prepare_trigger()
            revision = (self.manager.note_output_change(record) if write else
                        self.manager.output_readback_activity(record).revision)
            try:
                if native:
                    driver.set_native_amplitude(channel, native.value, native.unit)
                if values:
                    writer.apply_steps(values)
                elif enabled is not None:
                    if dg:
                        driver.set_output(channel, enabled, recover=False)
                    elif record.kind is DeviceKind.VAUNIX_LMS:
                        driver.set_rf_on(enabled)
                    else:
                        driver.set_output(enabled)
                reading = (driver.read_output_parameters((channel,))[0] if dg
                           else driver.read_output_parameters())
            except Exception as exc:
                if write:
                    raise RuntimeError(f"下发或回读未获确认，接受结果未知。请先回读核对。{exc}") from exc
                raise
            now = datetime.now(timezone.utc)
            self.manager.remember_output(record, reading, now, revision)
            result = {"id": record.id, "name": record.name, "channel": channel, "read_at": now.isoformat(),
                      "reading": asdict(reading)}
            if write:
                checks = []
                if native:
                    expected = native.value / 1000 if native.unit == "mVrms" else native.value
                    unit = "DBM" if native.unit == "dBm" else "VRMS"
                    checks.append(reading.native_amplitude_unit == unit and
                                  isclose(reading.amplitude, expected, rel_tol=1e-7, abs_tol=1e-9))
                for v in values:
                    if v.parameter.value == "frequency":
                        actual = reading.frequency_hz
                    elif v.parameter.value == "rf_power":
                        actual = reading.power_dbm
                    else:
                        actual = reading.amplitude if reading.amplitude_unit.upper() == "VPP" else None
                    checks.append(actual is not None and isclose(actual, v.value, rel_tol=1e-7, abs_tol=1e-9))
                if enabled is not None:
                    checks.append(getattr(reading, "output_enabled", getattr(reading, "rf_on", None)) == enabled)
                result["confirmation"] = "confirmed" if all(checks) else "unconfirmed"
            return result
        finally:
            self.manager.release_devices(owner)

    def read_output(self, device, channel):
        return self._output(device, channel)

    def set_parameters(self, device, channel, settings, request_id):
        return self._once(request_id, ("parameters", device, channel, tuple(s.model_dump_json() for s in settings)),
                          lambda: self._output(device, channel, settings=settings))

    def set_output(self, device, channel, enabled, request_id):
        return self._once(request_id, ("output", device, channel, enabled),
                          lambda: self._output(device, channel, enabled=enabled))

    def preview_scan(self, spec):
        return ScanPlan.resolve(spec, self.directory).summary()

    def start_scan(self, spec, request_id):
        return self._once(request_id, ("start", spec.model_dump_json()), lambda: self._start(spec))

    def _start(self, spec):
        plan = ScanPlan.resolve(spec, self.directory)
        run_id = f"mcp-scan-{uuid4()}"
        records = list(plan.sources.values()) + ([plan.ni] if plan.ni else [])
        self._reserve(run_id, records, plan.bindings, write=True)
        try:
            log = self.directory.repository.data_dir / "run_logs" / f"{run_id}.csv"
            controller = plan.controller(self.manager, run_id, log)
            run = Run(run_id, plan, controller)
            with self._lock:
                if self._run and not self._run.released:
                    raise RuntimeError("已有 MCP 扫描，请先停止当前任务")
                self._require_write()
                self.manager.watch_output_task(run_id, plan.sources.values(), controller)
                self._run = run
        except Exception:
            self.manager.release_devices(run_id)
            raise
        try:
            controller.start()
        except Exception as exc:
            self._release_if_stopped(run)
            raise RuntimeError(f"扫描 {run_id} 启动未确认。请查询 get_status 核对占用。{exc}") from exc
        finally:
            run.startup_done.set()
        return run.status()

    def _release_if_stopped(self, run):
        with self._lock:
            if not run.released and run.controller.is_quiescent:
                self.manager.release_devices(run.id)
                run.released = True

    def stop_scan(self, run_id, *, local=False):
        with self._lock:
            if not local:
                self._require_write()
            run = self._run
            if not run or run.id != run_id:
                raise ValueError("扫描 ID 不匹配，请查询 get_status")
            if run.released:
                return run.status()
            run.controller.request_stop()
        if not run.startup_done.wait(4):
            raise RuntimeError("已请求取消，正在等待启动线程退出，保留占用；请查询状态并重试停止")
        run.controller.stop()
        self._release_if_stopped(run)
        return run.status()
