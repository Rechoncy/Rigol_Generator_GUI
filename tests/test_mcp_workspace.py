from contextlib import ExitStack
import itertools
import os
from pathlib import Path
import tempfile
from threading import Event
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QEvent, QTimer
from PyQt6.QtWidgets import QApplication, QMessageBox

from rigol_control.app import create_application
from rigol_control.connections import DeviceConnectionManager
from rigol_control.drivers.ni_analog import AnalogInputBlock
from rigol_control.drivers.newport_smc100 import VIRTUAL_SMC100_RESOURCE
from rigol_control.drivers.scpi import scpi_message_io
from rigol_control.drivers.siglent_ssg import VIRTUAL_SSG_RESOURCE
from rigol_control.drivers.vaunix_lms import VIRTUAL_VAUNIX_RESOURCE
from rigol_control.mcp_control import AccessMode
from rigol_control.mcp_panel_tools import Panel
from rigol_control.mcp_scan import ScanSpec, Setting
from rigol_control.models import DeviceKind, DeviceRecord
from rigol_control.repository import DeviceRepository
from rigol_control.services import ProbeResult, ProbeState
from rigol_control.ui.main_window import DeviceCenterWindow
from rigol_control.virtual_lab import VIRTUAL_DG_RESOURCE, VIRTUAL_DG2_RESOURCE, VIRTUAL_NI_RESOURCE


class WorkspaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or create_application(["virtual-mcp"])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.dict(os.environ, {"RIGOL_GUI_DATA_DIR": str(self.data)}))
        stack.enter_context(patch.object(DeviceCenterWindow, "probe_all"))
        repo = DeviceRepository(self.data)
        manager = DeviceConnectionManager()
        self.targets = {}
        for key, kind, resource in (
                ("dg", DeviceKind.DG4000, VIRTUAL_DG_RESOURCE), ("dg2", DeviceKind.DG4000, VIRTUAL_DG2_RESOURCE),
                ("ni", DeviceKind.NI_DAQ, VIRTUAL_NI_RESOURCE), ("newport", DeviceKind.NEWPORT_SMC100, VIRTUAL_SMC100_RESOURCE),
                ("ssg", DeviceKind.SIGLENT_SSG, VIRTUAL_SSG_RESOURCE),
                ("vaunix", DeviceKind.VAUNIX_LMS, VIRTUAL_VAUNIX_RESOURCE),
                ("scpi", DeviceKind.GENERIC_SCPI, "SIM::DG4000::console")):
            r = repo.save(DeviceRecord.create(kind=kind, name=key, resource=resource))
            manager.connect(r)
            self.targets[key] = Panel(scope="device", device="id:" + r.id)
        self.home = DeviceCenterWindow(repo, manager)
        self.home.update_panel.automatic.setChecked(False)
        self.home.show()
        self.home.open_mcp()
        self.control = self.home.mcp_panel.control
        self.ws = self.control.workspace
        self.ids = itertools.count()
        self.control.set_control_mode(True)
        self.addCleanup(self.shutdown)

    def shutdown(self):
        self.home.close()
        self.app.processEvents()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def wait(self, predicate):
        deadline = time.monotonic() + 6
        while time.monotonic() < deadline:
            self.app.processEvents()
            result = predicate()
            if result:
                return result
            time.sleep(.005)
        self.fail("虚拟设备操作超时")

    def done(self, receipt, *, expected="dispatched"):
        key = receipt["request_id"]
        self.wait(lambda: self.ws.receipt(key)["delivery"] in ("dispatched", "failed"))
        result = self.ws.receipt(key)
        self.assertEqual(result["delivery"], expected, result)
        return result.get("result") if expected == "dispatched" else result["error"]

    def key(self):
        return "virtual-" + str(next(self.ids))

    def open(self, name):
        target = self.targets[name]
        self.done(self.ws.open_close(target, "open", self.key()))
        return target

    def field(self, target, text):
        view = self.ws.inspect(target, limit=256)
        matches = [f for f in view["controls"] if f["key"] == text or f.get("label") == text]
        self.assertEqual(len(matches), 1, (text, [f.get("label") or f["key"] for f in view["controls"]]))
        return matches[0]

    def apply(self, target, text, op="click", value=None):
        ref = self.field(target, text)["ref"]
        return self.done(self.ws.operate(target, ref, op, value, self.key(), repr(value)))

    def test_scope_permissions_stale_controls_and_revocation(self):
        a = self.open("dg")
        b = self.open("dg2")
        self.apply(a, "通道与波形")
        tab = next(f for f in self.ws.inspect(a)["controls"] if f["kind"] == "tabs")
        self.done(self.ws.operate(a, tab["ref"], "set", "CH2", self.key(), "CH2"))
        self.apply(a, "dg4000.channel.2.phase", "set", {"value": 70, "unit": "deg"})
        ref = self.field(a, "应用到 CH2")["ref"]
        error = self.done(self.ws.operate(b, ref, "click", None, self.key(), ""), expected="failed")
        self.assertIn("失效", error)
        request_id = self.key()
        pending = self.ws.operate(a, ref, "click", None, request_id, "")
        self.control.set_control_mode(False)
        self.control.set_control_mode(True)
        self.assertIn("权限", self.done(pending, expected="failed"))
        self.assertEqual(self.ws.operate(a, ref, "click", None, request_id, ""), pending)
        lab = self.control.manager.virtual_lab
        self.assertEqual(lab.generator_snapshot(VIRTUAL_DG_RESOURCE).channels[1].phase_deg, 0)
        self.apply(a, "应用到 CH2")
        self.wait(lambda: lab.generator_snapshot(VIRTUAL_DG_RESOURCE).channels[1].phase_deg == 70)
        self.assertEqual(lab.generator_snapshot(VIRTUAL_DG_RESOURCE).channels[0].phase_deg, 0)
        self.assertEqual(lab.generator_snapshot(VIRTUAL_DG2_RESOURCE).channels[1].phase_deg, 0)
        self.control.set_access_mode(AccessMode.DEVICE_MANAGEMENT)
        with self.assertRaises(PermissionError):
            self.ws.operate(a, ref, "click", None, self.key(), "")
        self.assertTrue(self.ws.inspect(a)["open"])

    def test_analog_stream_and_csv_are_readable(self):
        t = self.open("ni")
        self.apply(t, "模拟输入")
        self.apply(t, "ai_start")
        window = self.home.open_windows[t.device[3:]]
        try:
            self.wait(lambda: window.analog_controller and window.analog_controller.snapshot().total_samples >= 4)
            self.control.set_control_mode(False)
            result = self.ws.samples(t.device, 0, 3, None)
            self.assertEqual(len(result["samples"][0]), 3)
            follow = self.ws.samples(t.device, result["next_index"], 1, result["acquisition_id"])
            self.assertEqual(follow["first_sample_index"], result["next_index"])
            self.assertGreater(result["sample_rate_hz"], 0)
            with self.assertRaisesRegex(ValueError, "更换"):
                self.ws.samples(t.device, 0, 1, "previous")
        finally:
            self.control.set_control_mode(True)
            self.apply(t, "ai_stop")
            self.wait(lambda: window.analog_controller.is_quiescent and window.ai_save_csv.isEnabled())
        plot = self.field(t, "ai_plot")
        self.assertEqual(plot["kind"], "waveform")
        self.assertGreater(plot["visible_samples"], 0)
        trace = self.ws.read_detail(t, plot["ref"], 0, 4)
        raw = self.ws.samples(t.device, trace["first_sample_index"], trace["sample_count"], result["acquisition_id"])
        self.assertEqual(trace["samples"], raw["samples"])
        out = self.data / "result.csv"
        self.apply(t, "ai_save_csv", value=str(out))
        self.wait(lambda: out.is_file() and not window._call_tasks)
        self.assertIn("sample_index", out.read_text(encoding="utf-8-sig"))
        stream = Path(result["stream_path"])
        self.assertTrue(stream.is_file())
        self.assertTrue(stream.parent.samefile(self.data / "acquisitions"))
        error = self.done(self.ws.operate(t, self.field(t, "ai_save_csv")["ref"], "click",
                                         str(out), self.key(), str(out)), expected="failed")
        self.assertIn("已存在", error)

    def test_waveform_window_scale_paging_gaps_and_clear(self):
        t = self.open("newport")
        self.apply(t, "联动连续采集")
        window = self.home.open_windows[t.device[3:]]
        plot = window.plot
        plot.set_time_scale(.1)
        plot.set_voltage_scale(.25, center_v=.5)
        names = ("ai0", "ai1")
        plot.append_block(AnalogInputBlock(names, 10, 30, (tuple(range(10)), tuple(range(10, 20)))))
        self.control.set_control_mode(False)
        info = self.field(t, "plot")
        self.assertEqual((info["visible_samples"], info["retained_samples"], info["first_visible_index"]), (5, 10, 35))
        self.assertEqual((info["seconds_per_division"], info["volts_per_division"], info["voltage_center_v"]), (.1, .25, .5))
        page = self.ws.read_detail(t, info["ref"], 1, 2)
        self.assertEqual((page["first_sample_index"], page["samples"]), (36, ((6, 7), (16, 17))))
        plot.append_block(AnalogInputBlock(names, 10, 55, ((1., 2.), (3., 4.))))
        page = self.ws.read_detail(t, info["ref"], 0, 5)
        self.assertEqual((page["first_sample_index"], page["sample_count"]), (55, 2))
        self.assertEqual(self.ws.read_detail(t, info["ref"], 10**25, 4)["sample_count"], 0)
        plot.clear()
        self.assertEqual(self.ws.read_detail(t, info["ref"], 0, 4)["samples"], ())

    def test_clearing_selected_rows_prevents_deleting_the_previous_dg_point(self):
        t = self.open("dg")
        w = self.home.open_windows[t.device[3:]]
        page = next(i for i in range(w.pages.count()) if w.pages.widget(i).isAncestorOf(w.step_table))
        self.apply(t, w.nav_buttons[page].text())
        rows = w.step_table.rowCount()
        self.assertGreaterEqual(rows, 3)
        self.apply(t, "step_table", "select_rows", [1, 2])
        ref = self.field(t, "step_table")["ref"]
        self.assertEqual(self.ws.read_detail(t, ref, 2, 1)["selected_rows"], [2])
        self.assertEqual(self.field(t, "step_table")["current_cell"], {"row": 1, "column": 0})
        self.apply(t, "step_table", "select_rows", [])
        self.assertIsNone(self.field(t, "step_table")["current_cell"])
        self.assertEqual(self.ws.read_detail(t, ref, 0, rows)["selected_rows"], [])
        self.apply(t, "remove_scan_point_button")
        self.assertEqual(w.step_table.rowCount(), rows)
        self.apply(t, "step_table", "select_rows", [2])
        self.apply(t, "remove_scan_point_button")
        self.assertEqual(w.step_table.rowCount(), rows - 1)

    def test_center_reports_details_on_the_correct_device_without_probing(self):
        target = self.targets["dg2"]
        card = self.home.cards[target.device[3:]]
        card.set_probe_result(ProbeResult(ProbeState.OFFLINE, "模拟 USB 通信超时", "DG4162-second"))
        self.control.set_control_mode(False)
        with patch.object(self.home, "probe") as probe:
            rows = {r["id"]: r for r in self.ws.inspect(Panel(scope="center"))["devices"]}
            probe.assert_not_called()
        self.assertEqual(rows[card.record.id]["detail"], "模拟 USB 通信超时\nDG4162-second")
        self.assertEqual(rows[card.record.id]["name"], card.record.name)
        self.assertNotIn("超时", rows[self.targets["dg"].device[3:]]["detail"])

    def test_vaunix_chirp_and_ni_hardware_counter(self):
        v = self.open("vaunix")
        self.apply(v, "扫频与 Chirp")
        self.apply(v, "Chirp 长度", "set", {"value": 65, "unit": "us"})
        self.apply(v, "启用 Chirp 模式", "set", True)
        self.apply(v, "应用 Chirp 参数")
        device = self.home.open_windows[v.device[3:]].device
        self.wait(lambda: abs(device.chirp_length_seconds - 65e-6) < 1e-12)
        ni = self.open("ni")
        self.apply(ni, "计数器")
        self.apply(ni, "ni_counter_start")
        try:
            self.wait(lambda: self.field(ni, "ni_counter_stop")["enabled"])
            self.control.manager.virtual_lab.emit_trigger(VIRTUAL_NI_RESOURCE, 3)
            self.wait(lambda: self.ws.inspect(ni)["counter"]["displayed_count"] == "3")
        finally:
            self.apply(ni, "ni_counter_stop")
            self.wait(lambda: not self.ws.inspect(ni)["counter"]["active"])

    def test_ssg_list_and_modulation_reach_virtual_source(self):
        t = self.open("ssg")
        window = self.home.open_windows[t.device[3:]]
        self.wait(lambda: window.driver.caps and not window._busy and not window._call_tasks)
        self.apply(t, "列表扫描")
        item = self.field(t, "table")
        self.done(self.ws.operate(t, item["ref"], "cells", [{"row": 1, "column": 0, "value": "1200000000"}],
                                  self.key(), "change frequency"))
        row = self.ws.read_detail(t, item["ref"], 1, 1)["rows"][0]
        self.assertEqual(float(row[0]["text"]), 1.2e9)
        self.apply(t, "应用配置（保持停止）")
        self.wait(lambda: window.driver.prepared is not None and not window._busy)
        self.assertEqual(window.driver.read_list()[1].frequency_hz, 1.2e9)
        self.apply(t, "模拟调制")
        self.apply(t, "ssg.mod.master", "set", True)
        self.apply(t, "ssg.mod.am", "set", True)
        self.apply(t, "ssg.mod.am_depth", "set", 42)
        self.apply(t, "应用调制配置")
        self.wait(lambda: not window._busy and not window._call_tasks)
        self.assertAlmostEqual(float(window.session.query("AM:DEPTh?")), .42)

    def test_all_device_pages_linkage_axes_and_updates(self):
        for name, count in (("dg", 6), ("ni", 6), ("ssg", 5), ("newport", 3), ("vaunix", 7), ("scpi", 1)):
            with self.subTest(name=name):
                t = self.open(name)
                pages = self.ws.inspect(t)["pages"]
                self.assertEqual(len(pages), count)
                for index, title in enumerate(pages):
                    nav = self.home.open_windows[t.device[3:]].nav_buttons[index]
                    nav_item = next(f for f in self.ws.inspect(t, limit=256)["controls"]
                                    if f["ref"] == nav.property("mcpControlRef"))
                    self.done(self.ws.operate(t, nav_item["ref"], "click", None, self.key(), ""))
                    view = self.ws.inspect(t)
                    self.assertEqual(view["page"], index, title)
                    self.assertGreater(view["total_controls"], count)
        linkage = Panel(scope="linkage")
        self.done(self.ws.open_close(linkage, "open", self.key()))
        self.assertEqual(self.field(linkage, "axes[0].device")["kind"], "choice")
        self.assertIn("value", self.field(linkage, "axes[0].start"))
        updates = Panel(scope="updates")
        self.assertEqual(self.field(updates, "check_button")["label"], "检查更新")

    def test_motion_native_units_and_explicit_point_lists(self):
        stage = self.open("newport")
        self.control.set_control_mode(False)
        self.assertTrue(self.control.read_motion_state(stage.device)["ready"])
        self.control.set_control_mode(True)
        self.apply(stage, "newport.manual_angle", "set", 0.3)
        self.apply(stage, "move_button")
        window = self.home.open_windows[stage.device[3:]]
        self.wait(lambda: not window._busy() and not window._call_tasks)
        self.assertAlmostEqual(self.control.read_motion_state(stage.device)["position_deg"], .3)
        target = self.targets["dg"]
        for unit, number, stored in (("mVrms", 200, .2), ("dBm", -12, -12)):
            answer = self.control.set_parameters(target.device, 2, [Setting(parameter="amplitude", unit=unit,
                                                                            value=number)], self.key())
            self.assertEqual(answer["confirmation"], "confirmed", answer)
            self.assertAlmostEqual(answer["reading"]["amplitude"], stored)
        self.assertEqual(self.control.read_output(target.device, 1)["reading"]["amplitude_unit"], "VPP")
        driver = self.control.manager.dg_driver_for(self.control._resolve(target.device))
        driver.set_output_load(2, None)
        with patch.object(driver.session, "write", wraps=driver.session.write) as writes:
            with self.assertRaisesRegex(RuntimeError, "负载"):
                self.control.set_parameters(target.device, 2, [Setting(parameter="amplitude", unit="dBm", value=0)],
                                            self.key())
            writes.assert_not_called()
        axis = dict(device="dg", channel=2, parameter="phase", unit="deg", values=[30, 173, 10])
        spec = ScanSpec.model_validate({"axes": [axis], "ni": {"device": "ni"}})
        self.assertEqual([p[0]["value"] for p in self.control.preview_scan(spec)["first_points"]], axis["values"])
        run = self.control.start_scan(spec, self.key())
        try:
            self.control.manager.virtual_lab.emit_trigger(VIRTUAL_NI_RESOURCE, 2)
            self.wait(lambda: self.control.status()["scan"]["software_points_applied"] == 2)
            self.assertEqual(self.control.manager.virtual_lab.generator_snapshot(VIRTUAL_DG_RESOURCE).channels[1].phase_deg, 173)
        finally:
            self.control.stop_scan(run["run_id"])

    def test_scpi_receipts_follow_the_command_across_pages_and_close(self):
        dg = self.open("dg")
        w = self.home.open_windows[dg.device[3:]]
        self.wait(lambda: not w._call_tasks)
        first = self.key()
        self.done(self.ws.console(dg, "*IDN?", first))
        self.wait(lambda: self.ws.receipt(first)["scpi"]["state"] == "completed" and not w._call_tasks)
        self.apply(dg, w.nav_buttons[0].text())
        self.assertIn("RIGOL", self.ws.receipt(first)["scpi"]["reply"])
        target = self.open("scpi")
        generic = self.home.open_windows[target.device[3:]]
        pending = Event()
        second = self.key()
        text = "1234567890" * 260

        def read(_command):
            if not pending.wait(5):
                raise TimeoutError("test query did not finish")
            return text

        with patch.object(generic.session, "query", side_effect=read) as query:
            try:
                original = self.ws.console(target, "*IDN?", second)
                self.done(original)
                self.assertEqual(self.ws.receipt(second)["scpi"]["state"], "pending")
                self.assertEqual(self.ws.console(target, "*IDN?", second), original)
            finally:
                pending.set()
            self.wait(lambda: not generic._call_tasks)
            query.assert_called_once_with("*IDN?")
        self.done(self.ws.open_close(target, "close", self.key()))
        self.control.set_control_mode(False)
        first_page = self.ws.receipt(second)["scpi"]
        self.assertEqual((first_page["reply_length"], len(first_page["reply"])), (2600, 2000))
        self.assertEqual(first_page["reply"] + self.ws.receipt(second, 2000, 1000)["scpi"]["reply"], text)
        self.assertIn("RIGOL", self.ws.receipt(first)["scpi"]["reply"])

    def test_scpi_timeout_and_ssg_followup_have_separate_results(self):
        target = self.open("scpi")
        generic = self.home.open_windows[target.device[3:]]
        key = self.key()
        with patch.object(generic.session, "write", side_effect=TimeoutError("模拟响应超时")) as write:
            original = self.ws.console(target, "*TRG", key)
            self.done(original)
            self.wait(lambda: self.ws.receipt(key)["scpi"]["state"] == "error")
            self.assertIn("模拟响应超时", self.ws.receipt(key)["scpi"]["error"])
            self.assertEqual(self.ws.console(target, "*TRG", key), original)
            write.assert_called_once_with("*TRG")
        ssg = self.open("ssg")
        window = self.home.open_windows[ssg.device[3:]]
        self.wait(lambda: window.driver.caps and not window._busy and not window._call_tasks)
        key = self.key()
        with patch.object(window.driver, "snapshot", side_effect=ValueError("模拟后续状态回读失败")):
            self.done(self.ws.console(ssg, "*IDN?", key))
            self.wait(lambda: not window._busy and not window._call_tasks)
        self.assertIn("SIGLENT", self.ws.receipt(key)["scpi"]["reply"].upper())
        self.assertIn("模拟后续状态回读失败", window.log.toPlainText())
        key = self.key()
        self.done(self.ws.console(ssg, "*IDN?;*IDN?", key))
        self.wait(lambda: self.ws.receipt(key)["scpi"]["state"] == "error")
        self.assertIn("复合命令", self.ws.receipt(key)["scpi"]["error"])

    def test_console_connection_and_configuration(self):
        dg = self.open("dg")
        window = self.home.open_windows[dg.device[3:]]
        self.wait(lambda: not window._call_tasks)
        with patch.object(window.driver.session, "query", wraps=window.driver.session.query) as query:
            reply = self.done(self.ws.console(dg, "*IDN?", self.key()))
            self.wait(lambda: "RIGOL" in self.ws.read_detail(dg, reply["log_ref"], 0, 4000)["text"])
            query.assert_any_call("*IDN?", recover=False)
        target = self.targets["scpi"]
        result = self.done(self.ws.console(target, "*IDN?", self.key()))
        generic = self.home.open_windows[target.device[3:]]
        # Connecting already logs the instrument identity. Wait for this query's
        # own reply and for the worker to release the console before sending again.
        self.wait(lambda: not generic._call_tasks and
                  "> *IDN?\nRIGOL" in self.ws.read_detail(target, result["log_ref"], 0, 1000)["text"].upper())
        command = ":SOUR1:VOLT? MAX"
        with patch.object(generic.session, "query", wraps=generic.session.query) as query:
            self.done(self.ws.console(target, command, self.key()))
            self.wait(lambda: not generic._call_tasks and
                      command in self.ws.read_detail(target, result["log_ref"], 0, 2000)["text"])
            query.assert_any_call(command)
        self.done(self.ws.center(target, "disconnect", None, False, self.key()))
        self.wait(lambda: not self.control.capabilities(target.device)["connected"] and not self.home.connection_tasks)
        self.done(self.ws.open_close(target, "close", self.key()))
        self.wait(lambda: target.device[3:] not in self.home.open_windows)
        self.control.set_access_mode(AccessMode.DEVICE_MANAGEMENT)
        edited = self.control.edit_device(target.device, DeviceKind.GENERIC_SCPI, "SIM::DG4000::new",
                                          "virtual only", self.key())
        self.assertEqual(edited["id"], target.device[3:])
        self.assertEqual(self.home.cards[edited["id"]].record.resource, "SIM::DG4000::new")
        self.control.set_control_mode(True)
        home = Panel(scope="center")
        archive = str(self.data.parent / (self.data.name + "-backup.json"))
        self.addCleanup(Path(archive).unlink, missing_ok=True)
        self.done(self.ws.center(home, "export_configuration", archive, False, self.key()))
        self.control.rename_device(target.device, "temporary alias", self.key())
        self.done(self.ws.center(home, "import_configuration", archive, False, self.key()))
        self.wait(lambda: self.home._transfer_task is None)
        self.assertEqual(self.control.capabilities(target.device)["name"], "scpi")

    def test_raw_console_classifies_query_headers_not_arguments(self):
        for message, expected in (
                (":VOLT? MAX", (True, False)), (":SET 1;:READ? (@1)", (True, True)),
                (":READ?;:SET 2", (True, True)), (':TEXT "a"";:READ?;b"', (False, True)),
                (":DATA #17;:READ?;:FREQ? MIN", (True, True)), (":DATA #0;*IDN?", (False, True))):
            with self.subTest(message=message):
                self.assertEqual(scpi_message_io(message), expected)

    def test_vaunix_question_is_answerable_by_serial_client(self):
        t = self.open("vaunix")
        self.apply(t, "状态与存储")
        candidates = [f for f in self.ws.inspect(t)["controls"]
                      if f["kind"] == "button" and "保存" in f.get("label","") and f["enabled"]]
        self.assertEqual(len(candidates), 1, candidates)
        response = []
        def answer():
            try:
                dialog = self.ws.inspect(t)["dialog"]
                negative = QApplication.activeModalWidget().button(QMessageBox.StandardButton.No)
                button = next(b for b in dialog["buttons"] if b["label"] == negative.text())
                response.append(self.ws.answer(t, dialog["ref"], button["ref"], self.key()))
            except Exception as exc:
                response.append(exc)
                if QApplication.activeModalWidget():
                    QApplication.activeModalWidget().reject()
        QTimer.singleShot(100, answer)
        self.done(self.ws.operate(t, candidates[0]["ref"], "click", None, self.key(), ""))
        self.assertIsInstance(response[0], dict)
        self.done(response[0])
