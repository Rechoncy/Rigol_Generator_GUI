"""Local-only mode selection and emergency access to an MCP-owned scan."""
from __future__ import annotations

from concurrent.futures import Future

from PyQt6.QtCore import QObject, QSignalBlocker, QThread, QTimer, Qt, pyqtSignal
from PyQt6.QtWidgets import QApplication, QComboBox, QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from ..mcp_control import AccessMode, LabControl
from ..mcp_service import McpListener, registration_command, user_token
from .widgets import CallTask


class DesktopAdmission(QObject):
    requested = pyqtSignal(object, object, object, bool)

    def __init__(self, home):
        super().__init__(home)
        self.home = home
        self.requested.connect(self.run, Qt.ConnectionType.QueuedConnection)

    def __call__(self, records, action, *, observe=False):
        done = Future()
        if QThread.currentThread() == self.thread():
            self.run(records, action, done, observe)
        else:
            self.requested.emit(records, action, done, observe)
        try:
            return done.result(timeout=5)
        except TimeoutError:
            if done.cancel():
                raise RuntimeError("设备中心尚未受理请求，请待界面空闲后重试")
            return done.result()

    def run(self, records, action, done, observe=False):
        if not done.set_running_or_notify_cancel():
            return
        try:
            home = self.home
            if not observe and (home._transfer_task is not None or home.installation_controller.preparing
                    or home._configuration_recovery_failed or home._mcp_closing):
                raise RuntimeError("设备中心正在关闭、更新或处理配置")
            resources = {home.connection_manager.physical_resource(r) for r in records}
            for child in home.open_windows.values():
                if home.connection_manager.physical_resource(child.record) in resources:
                    busy = getattr(child, "_busy", False)
                    if (getattr(child, "_call_tasks", None) or getattr(child, "_manual_busy", False)
                            or getattr(child, "_manual_cleanup_pending", False) or (busy() if callable(busy) else busy)):
                        raise RuntimeError(f"设备“{child.record.name}”的界面操作尚未完成")
            done.set_result(action())
        except Exception as exc:
            done.set_exception(exc)


class McpPanel(QDialog):
    def __init__(self, home):
        super().__init__(home)
        self.setWindowTitle("Codex 接入")
        self.setMinimumWidth(520)
        self.admission = DesktopAdmission(home)
        self.control = LabControl(home.repository, home.connection_manager, admit=self.admission,
                                  registry_guard=home.check_registry_change,
                                  registry_changed=home.apply_registry_change)
        from .mcp_workspace import DesktopWorkspace
        self.control.workspace = DesktopWorkspace(home, self.control, self.admission)
        self.listener = McpListener(self.control)
        self.pool = home.thread_pool
        self.entry_button = home.mcp_button
        self._stop_task = None
        layout = QVBoxLayout(self)
        self.status_label = QLabel()
        layout.addWidget(self.status_label)
        buttons = QHBoxLayout()
        self.listen = QPushButton("启动本机服务")
        self.listen.clicked.connect(self.toggle_listening)
        buttons.addWidget(self.listen)
        self.copy = QPushButton("复制 Codex 接入命令")
        self.copy.clicked.connect(lambda: QApplication.clipboard().setText(registration_command(self.listener.port)))
        buttons.addWidget(self.copy)
        layout.addLayout(buttons)
        access = QHBoxLayout()
        access.addWidget(QLabel("接入权限"))
        self.mode_selector = QComboBox()
        self.mode_selector.addItem("只读", AccessMode.READ_ONLY.value)
        self.mode_selector.addItem("设备管理", AccessMode.DEVICE_MANAGEMENT.value)
        self.mode_selector.addItem("实机控制（含设备管理）", AccessMode.CONTROL.value)
        self.mode_selector.currentIndexChanged.connect(
            lambda _: self.control.set_access_mode(self.mode_selector.currentData()))
        access.addWidget(self.mode_selector, 1)
        layout.addLayout(access)
        hint = QLabel("首次启动后，在新开的终端运行接入命令，并完全重启 Codex 以加载当前用户令牌。"
                      "可直接使用设备中心的自定义名称。同名设备请使用设备 ID。")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.scan_label = QLabel()
        self.scan_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.scan_label)
        self.stop_button = QPushButton("停止当前 MCP 扫描")
        self.stop_button.clicked.connect(self.stop_scan)
        layout.addWidget(self.stop_button)
        self.message = QLabel()
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(400)
        self.refresh()

    def toggle_listening(self):
        try:
            if self.listener.active:
                self.listener.stop()
            else:
                self.listener.start(user_token())
            self.message.clear()
        except Exception as exc:
            self.message.setText(str(exc))
        self.refresh()

    def refresh(self):
        active = self.listener.active
        serving = active and self.listener.server.started and not self.listener.server.should_exit
        self.mode_selector.setEnabled(bool(serving))
        with QSignalBlocker(self.mode_selector):
            self.mode_selector.setCurrentIndex(self.mode_selector.findData(self.control.mode.value))
        self.copy.setEnabled(bool(serving))
        self.listen.setText("停止本机服务" if active else "启动本机服务")
        mode = self.mode_selector.currentText()
        self.entry_button.setText(f"Codex 接入 · {mode}" if serving else "Codex 接入")
        if serving:
            self.status_label.setText(f"http://127.0.0.1:{self.listener.port}/mcp  ·  {mode}")
        else:
            self.status_label.setText("服务切换中" if active else "本机 MCP 服务已关闭")
        if self.listener.error:
            self.message.setText(self.listener.error)
        run = self.control.status()["scan"]
        self.stop_button.setEnabled(bool(run and run["devices_reserved"] and self._stop_task is None))
        self.scan_label.setText(f"{run['run_id']}  ·  {run['state']}" if run else "当前没有 MCP 扫描")

    def stop_scan(self):
        run = self.control.status()["scan"]
        if not run or self._stop_task is not None:
            return
        self._stop_task = CallTask(lambda: self.control.stop_scan(run["run_id"], local=True))
        self._stop_task.signals.failed.connect(self.message.setText)
        self._stop_task.signals.finished.connect(self._stop_finished)
        self.pool.start(self._stop_task)
        self.refresh()

    def _stop_finished(self):
        self._stop_task = None
        self.refresh()
