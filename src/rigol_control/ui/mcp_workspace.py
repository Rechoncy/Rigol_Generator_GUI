"""MCP access to the running device center's own forms, controllers and results."""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import asdict, fields, is_dataclass
from pathlib import Path
from uuid import uuid4
from weakref import WeakKeyDictionary

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication, QAbstractButton, QMainWindow, QMessageBox, QWidget

from ..config_archive import ConfigArchiveService
from ..models import DeviceKind
from .mcp_controls import controls, describe, detail, reference, set_value, table_action


class DesktopWorkspace:
    def __init__(self, home, control, gui):
        self.home = home
        self.control = control
        self.gui = gui
        self.actions = OrderedDict()
        self.acquisitions = WeakKeyDictionary()
        self.dispatching_panels = set()

    def _record(self, target):
        return self.control._resolve(target.device) if target.device is not None else None

    def _window(self, scope, record):
        if scope == "device":
            return self.home.open_windows.get(record.id)
        if scope == "linkage":
            return self.home.linkage_window
        if scope == "updates":
            return self.home.update_panel
        return self.home

    def _message(self, window):
        dialog = QApplication.activeModalWidget()
        if not isinstance(dialog, QMessageBox) or window is None:
            return None
        # Do not traverse another top-level dialog (especially local access settings).
        parent = dialog.parentWidget()
        while parent is not None:
            if parent is window:
                return dialog
            if parent.isWindow():
                break
            parent = parent.parentWidget()
        return None

    @staticmethod
    def _controls(window):
        if isinstance(window, QMainWindow):
            yield from controls(window.centralWidget())
            yield from controls(window.statusBar())
        else:
            yield from controls(window)

    @staticmethod
    def _names(window):
        names = {}
        for name, item in vars(window).items():
            if isinstance(item, QWidget):
                names[item] = name
            elif isinstance(item, dict):
                for key, widget in item.items():
                    if isinstance(widget, QWidget):
                        names[widget] = f"{name}.{key}"
        for axis_index, axis in enumerate(getattr(window, "axis_editors", ()) or getattr(window, "scan_axes", ())):
            attributes = (f.name for f in fields(axis)) if is_dataclass(axis) else vars(axis)
            for name in attributes:
                widget = getattr(axis, name)
                if isinstance(widget, QWidget):
                    names[widget] = f"axes[{axis_index}].{name}"
        return names

    def _status(self, scope, window, record):
        result = {"scope": scope, "open": window is not None, "mode": self.control.mode.value}
        if record:
            result["device"] = self.control.directory.describe(record)
            result["owner"] = self.control.manager.lease_owner(record.id)
        if scope == "center":
            home = self.home
            result.update(transfer_pending=home._transfer_task is not None,
                          preparing_update=home.installation_controller.preparing,
                          connections_pending=list(set(home.connection_tasks) | home._pending_connections),
                          probes_pending=list(home.probe_tasks),
                          devices=[{"id": key, "name": card.record.name, "status": card.status.text(),
                                    "detail": card.status.toolTip()} for key, card in home.cards.items()])
        if window is not None:
            if isinstance(window, QMainWindow):
                result["message"] = window.statusBar().currentMessage()
            if hasattr(window, "nav_buttons"):
                result["pages"] = [button.text() for button in window.nav_buttons]
                result["page"] = window.pages.currentIndex()
            result["worker_pending"] = bool(getattr(window, "_call_tasks", ()) or
                                            getattr(window, "_manual_busy", False))
            controller = getattr(window, "controller", None)
            if controller is not None:
                snap = controller.snapshot()
                if scope == "linkage":
                    native = getattr(window, "_native_participants", {})
                    software = bool(controller.writers)
                    result["scan"] = {"state": snap.state.value, "error": snap.error, "ni_edges": snap.received_count,
                                      "software_points_applied": snap.applied_count if software else None,
                                      "software_backlog": snap.backlog if software else None,
                                      "software_point_index": snap.current_index if software else None,
                                      "native": {key: {"received": None, "backlog": None, "point": None}
                                                 for key in native}}
                else:
                    result["scan"] = asdict(snap)
            analog = getattr(window, "analog_controller", None) or getattr(window, "analog", None)
            if analog is not None:
                result["acquisition"] = asdict(analog.snapshot())
            if hasattr(window, "ni_count_label"):
                result["counter"] = {"active": window.test_counter is not None,
                                     "displayed_count": window.ni_count_label.text()}
            dialog = self._message(window)
            if dialog is not None:
                result["dialog"] = {"ref": reference(dialog), "title": dialog.windowTitle(),
                                    "text": dialog.text(), "details": dialog.informativeText(),
                                    "buttons": [{"ref": reference(b), "label": b.text()} for b in dialog.buttons()
                                                if self._can_answer(window, dialog)]}
        return result

    def _can_answer(self, window, box):
        return window in self.dispatching_panels or (len(box.buttons()) == 1 and box.icon() != QMessageBox.Icon.Question)

    def inspect(self, target, search="", offset=0, limit=100):
        def inspect():
            record = self._record(target)
            window = self._window(target.scope, record)
            result = self._status(target.scope, window, record)
            if window is None or target.scope == "center":
                return result
            names = self._names(window)
            needle = search.casefold().strip()
            items = []
            for widget in self._controls(window):
                item = describe(widget, names)
                if widget is getattr(window, "ai_stream_browse", None) or widget is getattr(window, "browse_button", None):
                    item["path_argument"] = "value"
                if widget is getattr(window, "ai_save_csv", None):
                    item["path_argument"] = "value (new .csv file)"
                if not needle or any(needle in str(item.get(key, "")).casefold()
                                     for key in ("label", "key", "text", "hint", "kind")):
                    items.append(item)
            result.update(total_controls=len(items), controls=items[offset:offset + limit])
            return result
        return self.gui((), inspect, observe=True)

    def _widget(self, window, ref):
        if not window or window is self.home:
            raise ValueError("请打开目标设备、联动或更新面板后重新读取控件")
        for widget in self._controls(window):
            if widget.property("mcpControlRef") == ref:
                return widget
        raise ValueError("控件已失效或不在当前页，请重新读取该面板")

    def read_detail(self, target, ref, offset, limit):
        def read():
            widget = self._widget(self._window(target.scope, self._record(target)), ref)
            return detail(widget, offset, limit)
        return self.gui((), read, observe=True)

    def samples(self, device, first, limit, acquisition_id):
        def read():
            record = self.control._resolve(device)
            window = self.home.open_windows.get(record.id)
            if record.kind is DeviceKind.NI_DAQ:
                controller = getattr(window, "analog_controller", None)
            elif record.kind is DeviceKind.NEWPORT_SMC100:
                controller = getattr(window, "analog", None)
            else:
                raise ValueError("请选择 NI 采集卡或带联动采集的 Newport 波片架")
            if controller is None:
                raise ValueError("该设备窗口没有模拟采集，请先开始采集")
            if controller not in self.acquisitions:
                self.acquisitions[controller] = uuid4().hex
            identity = self.acquisitions[controller]
            if acquisition_id is not None and acquisition_id != identity:
                raise ValueError("采集任务已更换，请重新读取采集 ID")
            data = controller.dataset(first=first, limit=limit)
            snap = controller.snapshot()
            return {"id": record.id, "acquisition_id": identity, **asdict(data),
                    "next_index": data.first_sample_index + data.sample_count,
                    "missed": max(0, data.first_sample_index - first) if first is not None else 0,
                    "state": snap.state.value, "total_samples": snap.total_samples, "stream_path": snap.stream_path}
        return self.gui((), read, observe=True)

    def receipt(self, request_id, offset=0, limit=2000):
        def read():
            if request_id not in self.actions:
                raise ValueError("找不到该面板请求，请核对 request_id 和设备中心会话")
            result = dict(self.actions[request_id])
            if "scpi" in result:
                scpi = result["scpi"] = dict(result["scpi"])
                if "reply" in scpi:
                    reply = scpi["reply"]
                    scpi.update(reply=reply[offset:offset + limit], reply_length=len(reply), offset=offset)
            return result
        return self.gui((), read, observe=True)

    def _submit(self, target, request_id, signature, operation, *, dialog=False, check_idle=False):
        # A button can enter Qt's nested confirmation loop. Return a receipt before
        # dispatching so a serial MCP client can read and answer the actual dialog.
        def submit():
            record = self._record(target)
            generation = self.control.access_generation

            def enqueue():
                self.control._require_write()
                if request_id in self.actions:
                    raise ValueError("该面板请求已有回执，请使用 get_panel_request 查看结果")
                if len(self.actions) >= 256:
                    completed = next((key for key, entry in self.actions.items()
                                      if entry["delivery"] in ("dispatched", "failed")
                                      and entry.get("scpi", {}).get("state") != "pending"), None)
                    if completed is None:
                        raise RuntimeError("面板请求队列已满，请等待现有请求完成")
                    del self.actions[completed]
                state = {"request_id": request_id, "scope": target.scope, "device_id": record.id if record else None,
                         "delivery": "queued"}
                def dispatch():
                    try:
                        def apply():
                            self.control._require_write()
                            if self.control.access_generation != generation:
                                raise PermissionError("接入权限已切换，请重新核对操作")
                            current = self._record(target)
                            if record and (current.id, current.kind, current.resource) != (
                                    record.id, record.kind, record.resource):
                                raise ValueError("设备绑定已变更，请重新核对 ID")
                            if not dialog and QApplication.activeModalWidget() is not None:
                                raise RuntimeError("设备中心存在模态对话框，请先处理后再操作")
                            state["delivery"] = "dispatching"
                            window = self._window(target.scope, current)
                            if dialog or window is None:
                                return operation(window, current)
                            self.dispatching_panels.add(window)
                            try:
                                return operation(window, current)
                            finally:
                                self.dispatching_panels.discard(window)
                        result = self.gui((record,) if check_idle else (), apply, observe=dialog)
                        state.update(delivery="dispatched", result=result)
                    except Exception as exc:
                        state.update(delivery="failed", error=str(exc))
                self.actions[request_id] = state
                QTimer.singleShot(0, dispatch)
                return dict(state)
            return self.gui((), enqueue, observe=dialog)
        return self.control._once(request_id, ("desktop", target.model_dump_json(), *signature), submit)

    def open_close(self, target, action, request_id):
        def change(window, record):
            if target.scope not in ("device", "linkage"):
                raise ValueError("设备中心和更新面板随主程序打开")
            if action == "close":
                if window is not None and not window.close():
                    raise RuntimeError("窗口尚有操作或清理未完成")
            elif target.scope == "device":
                self.home.open_device(record.id)
            else:
                self.home.open_linkage_tasks()
        return self._submit(target, request_id, ("panel", action), change)

    def console(self, target, command, request_id):
        def send(window, record):
            names = {DeviceKind.DG4000: ("scpi_input", "scpi_log"),
                     DeviceKind.SIGLENT_SSG: ("command", "log"),
                     DeviceKind.GENERIC_SCPI: ("generic_input", "generic_log")}
            if record.kind not in names:
                raise ValueError("该设备没有 SCPI 控制台")
            self.control.manager.assert_manual_access(record)
            if not self.control.manager.is_connected(record):
                raise ValueError("请先连接指定设备")
            if window is None:
                self.home.open_device(record.id)
                window = self.home.open_windows[record.id]
            field_name, log_name = names[record.kind]
            field = getattr(window, field_name)
            log = getattr(window, log_name)
            for i in range(window.pages.count()):
                if window.pages.widget(i).isAncestorOf(field):
                    window._select_page(i)
                    break
            if (not window.console_execute.isEnabled() or getattr(window, "_call_tasks", ())
                    or getattr(window, "_busy", False)):
                raise RuntimeError("请等待该仪器的当前操作完成")
            field.setText(command)
            result = {"command": command, "state": "pending"}
            self.actions[request_id]["scpi"] = result

            def completed(reply):
                result.update(state="completed", reply=reply)

            def failed(message):
                result.update(state="error", error=message)
                if record.kind is not DeviceKind.SIGLENT_SSG:
                    log.appendPlainText(f"> {command}\n错误：{message}")
                    window.statusBar().showMessage(message, 20000)

            try:
                window._execute_scpi(command, on_success=completed, on_error=failed)
            except Exception as exc:
                failed(str(exc))
                raise
            return {"log_ref": reference(log)}
        return self._submit(target, request_id, ("scpi", command), send)

    def operate(self, target, ref, op, value, request_id, signature):
        def apply(window, record):
            widget = self._widget(window, ref)
            if not widget.isEnabled():
                raise ValueError("当前控件不可用，请检查连接、占用和面板状态")
            if op == "set":
                set_value(widget, value)
            elif op in ("cells", "select_rows"):
                table_action(widget, op, value)
            elif not isinstance(widget, QAbstractButton):
                raise ValueError("请选择按钮，或使用 set 设置字段")
            elif widget is getattr(window, "ai_save_csv", None):
                destination = self._path(value, ".csv", new=True)
                window._save_analog_csv(path=destination)
            elif widget is getattr(window, "ai_stream_browse", None):
                window.ai_stream_path.setText(str(self._path(value, ".csv", ".txt")))
            elif widget is getattr(window, "browse_button", None) and record and record.kind is DeviceKind.NEWPORT_SMC100:
                window.directory.setText(str(self._path(value)))
            else:
                if value is not None:
                    raise ValueError("此按钮不接受 value")
                widget.click()
        return self._submit(target, request_id, ("control", ref, op, signature), apply)

    def answer(self, target, dialog_ref, button_ref, request_id):
        def answer(window, _record):
            box = self._message(window)
            if box is None or reference(box) != dialog_ref:
                raise ValueError("该面板对话框已变化")
            if not self._can_answer(window, box):
                raise PermissionError("请在实验电脑上回应本机用户发起的确认")
            for button in box.buttons():
                if button.property("mcpControlRef") == button_ref and button.isEnabled():
                    button.click()
                    return
            raise ValueError("请选择该对话框列出的可用按钮")
        return self._submit(target, request_id, ("dialog", dialog_ref, button_ref), answer, dialog=True)

    @staticmethod
    def _path(value, *extensions, new=False):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("请提供实验电脑上的完整路径")
        path = Path(value)
        if not path.is_absolute() or (extensions and path.suffix.lower() not in extensions):
            raise ValueError(f"需要完整路径和正确的文件扩展名 {extensions}")
        if new and path.exists():
            raise FileExistsError("目标文件已存在，请选择新文件名")
        return path

    def center(self, target, action, path, reconnect, request_id):
        def apply(_window, record):
            home = self.home
            if action in ("connect", "disconnect"):
                if record.id in home.connection_tasks or record.id in home._pending_connections or record.id in home.probe_tasks:
                    raise RuntimeError("设备正在探测或切换连接，请等设备中心完成")
                desired = action == "connect"
                if home.connection_manager.is_connected(record) != desired:
                    home.connection_manager.assert_manual_access(record)
                    if desired:
                        home.connect_device(record.id)
                    else:
                        home.disconnect_device(record.id)
            elif action == "probe_saved":
                home.probe_all()
            elif action == "create_virtual_lab":
                home.create_virtual_lab()
            elif action == "export_configuration":
                destination = self._path(path, ".json", new=True)
                home._flush_device_parameters()
                archive = ConfigArchiveService(home.repository.data_dir)
                bundle = archive.export_file(destination, home._connected_device_ids())
                return {"path": str(destination), "summary": bundle.summary}
            elif action == "import_configuration":
                source = self._path(path, ".json")
                bundle = ConfigArchiveService(home.repository.data_dir).read_file(source)
                home._restore_configuration(bundle, reconnect=reconnect)
        return self._submit(target, request_id, ("center", action, path, reconnect), apply,
                            check_idle=action in ("connect", "disconnect"))
