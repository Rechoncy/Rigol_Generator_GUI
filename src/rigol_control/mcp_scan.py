"""Translate MCP scan requests into the same source writers used by the GUI."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from threading import Event, RLock
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, model_validator

from .drivers.dg4000 import StepParameter
from .linkage import LinkageAxis, LinkageRunLogger, LinkageSnapshot, MultiDeviceTriggerController, generate_linkage_points
from .linkage_parameters import linkage_parameter, validate_source_axis
from .models import DeviceKind, DeviceRecord
from .scan import MAX_SCAN_AXES, ScanMode
from .sequence import MAX_SCAN_POINTS
from .siglent_linkage import SsgNativeLinkageParticipant, SsgSoftwareLinkageWriter
from .trigger import ControllerState
from .vaunix_linkage import VaunixLinkageWriter
from .virtual_lab import is_virtual_resource


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


DeviceRef = Annotated[str, Field(min_length=1, max_length=512, description="设备中心的唯一自定义名称或 id:<ID>")]
RequestID = Annotated[str, Field(min_length=1, max_length=128, description="新操作的唯一 ID，重试同一请求时保留")]
Channel = Annotated[int, Field(ge=1, le=2, strict=True)]
Parameter = Literal["frequency", "amplitude", "rf_power"]


class Setting(InputModel):
    parameter: Parameter
    value: FiniteFloat
    unit: Literal["Hz", "kHz", "MHz", "GHz", "Vpp", "mVpp", "Vrms", "mVrms", "dBm"]


class AxisTarget(InputModel):
    device: DeviceRef
    channel: Channel
    parameter: Literal["frequency", "amplitude", "rf_power", "phase", "psk_phase", "fsk_frequency"]
    unit: str


class Axis(AxisTarget):
    start: FiniteFloat
    step: FiniteFloat
    count: int = Field(ge=1, le=MAX_SCAN_POINTS)


class PointList(AxisTarget):
    values: list[FiniteFloat] = Field(min_length=1, max_length=MAX_SCAN_POINTS)


class Counter(InputModel):
    device: DeviceRef
    counter: str = Field(default="ctr0", pattern=r"^ctr[0-9]+$")
    terminal: str | None = Field(default=None, pattern=r"^PFI[0-9]+$")


class ScanSpec(InputModel):
    axes: list[Axis | PointList] = Field(min_length=1, max_length=MAX_SCAN_AXES)
    mode: Literal["synchronous", "cartesian"] = "synchronous"
    ni: Counter | None = None
    ssg_mode: Literal["software_step", "native_external"] = "software_step"
    rising: bool = True
    dwell_s: FiniteFloat = Field(default=0.01, ge=0.01, le=100)

    @model_validator(mode="after")
    def check_clock(self):
        if self.ni is None and self.ssg_mode != "native_external":
            raise ValueError("软件步进需要指定 NI 计数设备")
        return self


def axis_for(record, channel, parameter, unit, start, step, count):
    axis = LinkageAxis(record.id, linkage_parameter(parameter), channel, unit, start, step, count)
    validate_source_axis(axis, record.kind)
    axis.validate()
    if axis.parameter in (StepParameter.FREQUENCY, StepParameter.FSK_FREQUENCY, StepParameter.AMPLITUDE):
        if min(axis.start, axis.start + axis.step * (axis.count - 1)) <= 0:
            raise ValueError("输出频率和峰峰值必须大于零")
    return axis


def software_writer(manager, record, device_points):
    if record.kind is DeviceKind.DG4000:
        return manager.dg_driver_for(record)
    if record.kind is DeviceKind.VAUNIX_LMS:
        return VaunixLinkageWriter(manager.vaunix_device_for(record))
    if record.kind is DeviceKind.SIGLENT_SSG:
        return SsgSoftwareLinkageWriter(manager.session_for(record), device_points)
    raise ValueError(f"设备“{record.name}”不支持信号源控制")


class NativeScan:
    """One SIGLENT EXT list running independently of a host counter."""
    def __init__(self, participant):
        self.participant = participant
        self.cancel = Event()
        self.operation = RLock()
        self.state = ControllerState.STOPPED
        self.error = None
        self.retry_stop = False
        participant.set_cancellation_probe(lambda: not self.cancel.is_set())

    @property
    def is_quiescent(self):
        return self.state not in (ControllerState.STARTING, ControllerState.RUNNING,
                                  ControllerState.STOPPING) and not self.participant.requires_stop

    def snapshot(self):
        return LinkageSnapshot(self.state, 0, 0, None, self.error)

    def request_stop(self):
        self.cancel.set()

    def start(self):
        with self.operation:
            if self.cancel.is_set():
                return
            self.state = ControllerState.STARTING
            try:
                self.participant.prepare()
                if not self.cancel.is_set():
                    self.participant.arm()
                self.state = ControllerState.RUNNING if self.participant.requires_stop else ControllerState.STOPPED
            except Exception as exc:
                self.state, self.error = ControllerState.ERROR, str(exc)
                raise

    def stop(self):
        self.request_stop()
        with self.operation:
            self.state = ControllerState.STOPPING
            try:
                if self.retry_stop:
                    self.participant.recover_and_stop()
                else:
                    self.participant.stop()
            except Exception as exc:
                self.state, self.error = ControllerState.ERROR, str(exc)
                self.retry_stop = True
                raise
            self.state, self.error = ControllerState.STOPPED, None


@dataclass
class ScanPlan:
    sources: dict[str, DeviceRecord]
    ni: DeviceRecord | None
    points: tuple
    spec: ScanSpec
    native: set
    bindings: dict[str, str]

    @classmethod
    def resolve(cls, spec, directory):
        records = directory.repository.list()
        sources, axes, bindings, explicit = {}, [], {}, {}
        for item in spec.axes:
            record = directory.resolve(item.device, records)
            sources[record.id] = record
            bindings[item.device] = record.id
            if isinstance(item, PointList):
                axis = axis_for(record, item.channel, item.parameter, item.unit, item.values[0], 0, len(item.values))
                positive = (StepParameter.FREQUENCY, StepParameter.FSK_FREQUENCY, StepParameter.AMPLITUDE)
                if axis.parameter in positive and min(item.values) <= 0:
                    raise ValueError("点表的频率和峰峰值必须大于零")
                explicit[axis.target] = item.values
            else:
                axis = axis_for(record, item.channel, item.parameter, item.unit, item.start, item.step, item.count)
            axes.append(axis)
        ni = directory.resolve(spec.ni.device, records) if spec.ni else None
        if ni and ni.kind is not DeviceKind.NI_DAQ:
            raise ValueError("计数设备必须是 NI 采集卡")
        if ni:
            bindings[spec.ni.device] = ni.id
        points = generate_linkage_points(axes, ScanMode(spec.mode), explicit_values=explicit)
        native = {r.id for r in sources.values() if r.kind is DeviceKind.SIGLENT_SSG
                  and spec.ssg_mode == "native_external"}
        if spec.ssg_mode == "native_external" and not native:
            raise ValueError("原生外触发仅适用于鼎阳 SSG")
        if not ni and (len(sources) != 1 or not native):
            raise ValueError("独立原生扫描只使用一台鼎阳 SSG，跨设备联动需要 NI")
        if native and not 2 <= len(points) <= 500:
            raise ValueError("鼎阳原生 LIST 展开后需要 2 至 500 行")
        if ni and is_virtual_resource(ni.resource) and any(not is_virtual_resource(sources[k].resource) for k in native):
            raise ValueError("真实鼎阳原生外触发需要公共物理触发源，不能使用虚拟 NI")
        return cls(sources, ni, points, spec, native, bindings)

    def summary(self):
        return {"source_ids": list(self.sources), "ni_id": self.ni.id if self.ni else None,
                "native_source_ids": sorted(self.native), "point_count": len(self.points),
                "first_points": [[{"id": v.device_id, "channel": v.channel, "parameter": v.parameter.value,
                                   "value": v.display_value, "unit": v.unit_key} for v in p.values]
                                 for p in self.points[:5]]}

    def controller(self, manager, owner, log_path: Path):
        writers, native = {}, {}
        groups = [point.grouped() for point in self.points]
        for key, record in self.sources.items():
            values = [group[key] for group in groups]
            if key in self.native:
                native[key] = SsgNativeLinkageParticipant(
                    manager.session_for(record), values, rising=self.spec.rising, dwell_s=self.spec.dwell_s,
                    reconnect_for_stop=lambda record=record: manager.connect(record, owner=owner))
            else:
                writer = software_writer(manager, record, values)
                for point in values:
                    writer.validate_step_values(point)
                writers[key] = writer
        if self.ni is None:
            return NativeScan(next(iter(native.values())))
        counter = manager.counter_for(self.ni, counter=self.spec.ni.counter,
                                      terminal=self.spec.ni.terminal, rising=self.spec.rising)
        return MultiDeviceTriggerController(counter, writers, self.points, device_order=tuple(writers),
                                            logger=LinkageRunLogger(log_path), native_participants=native)
