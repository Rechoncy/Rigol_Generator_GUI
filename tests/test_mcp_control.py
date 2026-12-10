import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from rigol_control.connections import DeviceBusyError, DeviceConnectionManager
from rigol_control.drivers.siglent_ssg import VIRTUAL_SSG_RESOURCE
from rigol_control.drivers.vaunix_lms import VIRTUAL_VAUNIX_RESOURCE
from rigol_control.mcp_control import AccessMode, LabControl
from rigol_control.mcp_scan import ScanSpec, Setting
from rigol_control.models import DeviceKind, DeviceRecord
from rigol_control.repository import DeviceParameterRepository, DeviceRepository, DuplicateDeviceError
from rigol_control.virtual_lab import VIRTUAL_DG_RESOURCE, VIRTUAL_DG2_RESOURCE, VIRTUAL_NI_RESOURCE


class McpControlTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = DeviceRepository(temp.name)
        self.manager = DeviceConnectionManager()
        self.control = LabControl(self.repo, self.manager)
        self.addCleanup(self.manager.close_all)
        self.addCleanup(self.stop_active)
        self.a = self.add("探测光", VIRTUAL_DG_RESOURCE, DeviceKind.DG4000)
        self.b = self.add("泵浦光 B", VIRTUAL_DG2_RESOURCE, DeviceKind.DG4000)
        self.ni = self.add("实验触发", VIRTUAL_NI_RESOURCE, DeviceKind.NI_DAQ)

    def add(self, name, resource, kind):
        r = self.repo.save(DeviceRecord.create(kind=kind, name=name, resource=resource))
        self.manager.connect(r)
        return r

    def stop_active(self):
        run = self.control.status()["scan"]
        if run and run["devices_reserved"]:
            self.control.stop_scan(run["run_id"], local=True)

    def spec(self, *sources, native=False, ni=True, cartesian=False):
        return ScanSpec.model_validate({
            "axes": [{"device": r.name, "channel": 2 if r.kind is DeviceKind.DG4000 else 1,
                      "parameter": "frequency", "unit": "MHz",
                      "start": 100. if r.kind is DeviceKind.DG4000 else 1000., "step": 1., "count": 2}
                     for r in sources],
            "mode": "cartesian" if cartesian else "synchronous",
            "ni": {"device": self.ni.name} if ni else None,
            "ssg_mode": "native_external" if native else "software_step"})

    def test_names_model_collisions_offline_and_resource(self):
        self.control.set_control_mode(True)
        offline = self.repo.save(DeviceRecord.create(kind=DeviceKind.DG4000, name="待连接的源",
            resource="USB0::0x1AB1::0x0641::DG4E-12345::INSTR"))
        row = next(r for r in self.control.directory.search("DG4162") if r["id"] == offline.id)
        self.assertEqual((row["connected"], row["model"], row["serial"], row["serial_source"]),
                         (False, None, "DG4E-12345", "resource"))
        self.assertEqual(self.control.capabilities("  泵浦光 Ｂ  ")["id"], self.b.id)
        self.assertEqual(self.control.capabilities(self.a.resource)["id"], self.a.id)
        self.manager.disconnect(self.b)
        self.repo.save(self.b.updated(name=self.a.name))
        for ref in ("DG4162", self.a.name, "探测"):
            with self.subTest(ref=ref):
                with self.assertRaises(ValueError) as ctx:
                    self.control.set_output(ref, 1, True, ref)
                for r in (self.a, self.b):
                    self.assertIn(r.id, str(ctx.exception))
        self.assertEqual(self.control.set_output("id:" + self.a.id, 1, True, "one")["id"], self.a.id)
        self.assertFalse(self.manager.virtual_lab.generator_snapshot(self.b.resource).channels[0].output)

    def test_cached_readback_and_unknown_acceptance_are_not_replayed(self):
        settings = [Setting(parameter="frequency", value=10, unit="kHz")]
        self.assertEqual(self.control.status(self.b.name)["channels"]["2"]["state"], "unknown")
        with self.assertRaises(PermissionError):
            self.control.set_parameters(self.b.name, 2, settings, "write")
        self.control.read_output(self.b.name, 2)
        self.assertEqual(self.control.status(self.b.name)["channels"]["2"]["state"], "cached")
        self.control.set_control_mode(True)
        session = self.manager.session_for(self.b)
        original = session.write
        count = []
        def lost_reply(command, **kw):
            count.append(command)
            original(command, **kw)
            raise OSError("lost after acceptance")
        with patch.object(session, "write", side_effect=lost_reply):
            for _ in range(2):
                with self.assertRaisesRegex(RuntimeError, "结果未知"):
                    self.control.set_parameters(self.b.name, 2, settings, "write")
        self.assertEqual(len(count), 1)
        self.assertEqual(self.control.status(self.b.name)["channels"]["2"]["state"], "stale")
        self.assertEqual(self.control.read_output(self.b.name, 2)["reading"]["frequency_hz"], 1e4)
        self.manager.disconnect(self.b)
        self.assertEqual(self.control.status(self.b.name)["channels"]["2"]["state"], "stale")

    def test_manage_same_model_records_by_id_and_preserve_data(self):
        control = self.control
        address = "USB0::0x1AB1::0x0641::DG4E-TEST::INSTR"
        add_args = (DeviceKind.DG4000, self.b.name, address, "add", "USB VISA")
        with self.assertRaises(PermissionError):
            control.add_device(*add_args)
        with self.assertRaises(PermissionError):
            control.rename_device(self.b.id, "新名称", "rename")
        with self.assertRaises(PermissionError):
            control.delete_device(self.b.id, "delete")
        control.set_access_mode(AccessMode.DEVICE_MANAGEMENT)
        self.assertEqual(control.status()["mode"], "device_management")
        with self.assertRaises(PermissionError):
            control.set_output(self.b.id, 2, True, "no-output")
        with self.assertRaises(PermissionError):
            control.start_scan(self.spec(self.b), "no-scan")
        added = control.add_device(*add_args)
        record = self.repo.get(added["id"])
        self.assertEqual(control.add_device(*add_args), added)
        with self.assertRaises(DuplicateDeviceError):
            control.add_device(DeviceKind.GENERIC_SCPI, "重复地址", address.lower(), "duplicate")
        with self.assertRaisesRegex(ValueError, "唯一"):
            control.rename_device(self.b.name, "泵浦", "ambiguous")
        with self.assertRaises(ValueError):
            control.rename_device(record.id, "  ", "blank")
        params = DeviceParameterRepository(self.repo.data_dir)
        params.save(record.id, kind="dg4000", parameters={"controls": {"amplitude": 200}})
        log = self.repo.data_dir / "run_logs" / "test.csv"
        log.parent.mkdir()
        log.write_bytes(b"P0\n")
        renamed = control.rename_device("id:" + record.id, "  泵浦 C  ", "rename")
        self.assertEqual((renamed["id"], renamed["name"]), (record.id, "泵浦 C"))
        stored = DeviceRepository(self.repo.data_dir).get(record.id)
        self.assertEqual({**record.to_dict(), "name": "泵浦 C", "updated_at": stored.updated_at}, stored.to_dict())
        self.assertFalse(control.rename_device("泵浦 C", "泵浦 C", "unchanged")["changed"])
        with self.assertRaisesRegex(ValueError, "唯一"):
            control.delete_device("泵浦 C", "not-an-id")
        deleted = control.delete_device(record.id, "delete")
        self.assertEqual(deleted["id"], record.id)
        replacement = control.add_device(DeviceKind.DG4000, "泵浦 C", address, "replace")
        self.assertNotEqual(replacement["id"], record.id)
        self.assertEqual(control.delete_device(record.id, "delete"), deleted)
        self.assertIsNotNone(self.repo.get(replacement["id"]))
        self.assertIsNone(DeviceRepository(self.repo.data_dir).get(record.id))
        self.assertEqual(self.repo.get(self.b.id), self.b)
        self.assertTrue(self.manager.is_connected(self.b))
        self.assertEqual(params.load(record.id)["controls"]["amplitude"], 200)
        self.assertEqual(log.read_bytes(), b"P0\n")

    def test_registry_change_rechecks_target_and_permission_on_admission(self):
        control = self.control
        control.set_access_mode(AccessMode.DEVICE_MANAGEMENT)
        def swap(records, commit):
            self.repo.save(self.b.updated(name="旧泵浦"))
            self.repo.save(self.a.updated(name=self.b.name))
            return commit()
        control.admit = swap
        with self.assertRaisesRegex(ValueError, "绑定已变化"):
            control.rename_device(self.b.name, "新名称", "swap")
        self.assertEqual(self.repo.get(self.a.id).name, self.b.name)
        def downgrade(records, commit):
            control.set_control_mode(False)
            return commit()
        control.admit = downgrade
        with self.assertRaises(PermissionError):
            control.rename_device(self.b.id, "新名称", "downgrade")
        self.assertEqual(self.repo.get(self.b.id).name, "旧泵浦")

    def test_supported_registrations_use_the_same_validation_as_the_device_center(self):
        control = self.control
        control.set_access_mode(AccessMode.DEVICE_MANAGEMENT)
        for kind, address in ((DeviceKind.SIGLENT_SSG, "SIM::SIGLENT::SSG"),
                              (DeviceKind.VAUNIX_LMS, VIRTUAL_VAUNIX_RESOURCE),
                              (DeviceKind.NI_DAQ, "Dev2"), (DeviceKind.NEWPORT_SMC100, "COM3::1"),
                              (DeviceKind.GENERIC_SCPI, "SIM::OTHER")):
            with self.subTest(kind=kind):
                result = control.add_device(kind, kind.label, address, kind.value)
                self.assertFalse(control.status(result["id"])["device"]["connected"])
                self.assertEqual(self.repo.get(result["id"]).kind, kind)
        for resource in ("", "not-a-serial-port"):
            with self.assertRaises(ValueError):
                control.add_device(DeviceKind.NEWPORT_SMC100, "波片架", resource, "invalid-" + resource)

    def test_delete_refuses_connected_leased_or_transitioning_and_recovers_from_disk_error(self):
        self.control.set_control_mode(True)
        with self.assertRaisesRegex(DeviceBusyError, "断开"):
            self.control.delete_device(self.b.id, "online")
        run = self.control.start_scan(self.spec(self.b), "start")
        with self.assertRaises(DeviceBusyError):
            self.control.delete_device(self.b.id, "busy")
        self.assertEqual(self.manager.lease_owner(self.b.id), run["run_id"])
        self.control.stop_scan(run["run_id"])
        self.manager.disconnect(self.b)
        with self.manager._connection_transition(self.b, "探测"):
            with self.assertRaises(DeviceBusyError):
                self.control.delete_device(self.b.id, "probing")
        with patch.object(self.repo, "_write", side_effect=RuntimeError("disk full")):
            with self.assertRaisesRegex(RuntimeError, "disk full"):
                self.control.delete_device(self.b.id, "disk")
        self.assertEqual(self.repo.get(self.b.id), self.b)
        self.assertFalse(self.manager.active_transitions())
        self.assertEqual(self.control.delete_device(self.b.id, "retry")["id"], self.b.id)
        with self.assertRaises(DeviceBusyError):
            self.manager.acquire_devices("stale-task", (self.b.id,))

    def test_name_reassigned_before_desktop_reservation(self):
        self.control.set_control_mode(True)
        def rename_before_admission(records, action):
            self.repo.save(self.b.updated(name="新泵浦光"))
            self.repo.save(self.a.updated(name=self.b.name))
            action()
        self.control.admit = rename_before_admission
        with self.assertRaisesRegex(ValueError, "名称对应的设备已变化"):
            self.control.set_output(self.b.name, 2, True, "old-name")
        self.assertFalse(self.manager.active_leases())
        for record in (self.a, self.b):
            self.assertFalse(self.manager.virtual_lab.generator_snapshot(record.resource).channels[1].output)

    def test_scan_binds_ids_and_preserves_first_edge_and_local_stop(self):
        from copy import deepcopy
        spec = self.spec(self.b)
        self.assertEqual(self.control.preview_scan(spec)["source_ids"], [self.b.id])
        with self.assertRaises(PermissionError):
            self.control.start_scan(spec, "scan1")
        self.control.set_control_mode(True)
        before = [deepcopy(self.manager.virtual_lab.generator_snapshot(r.resource).channels) for r in (self.a, self.b)]
        run = self.control.start_scan(spec, "scan1")
        self.addCleanup(self.stop_active)
        self.assertEqual(run["software_points_applied"], 0)
        for r, expected in zip((self.a, self.b), before):
            self.assertEqual(self.manager.virtual_lab.generator_snapshot(r.resource).channels, expected)
        self.repo.save(self.b.updated(name="新名称"))
        self.repo.save(self.a.updated(name=self.b.name))
        self.manager.virtual_lab.emit_trigger(self.ni.resource, 1)
        deadline = time.monotonic() + 4
        while self.control.status()["scan"]["software_points_applied"] != 1 and time.monotonic() < deadline:
            time.sleep(.01)
        self.assertEqual(self.control.status()["scan"]["software_point_index"], 0)
        self.assertEqual(self.manager.virtual_lab.generator_snapshot(self.a.resource).channels, before[0])
        changed = self.manager.virtual_lab.generator_snapshot(self.b.resource).channels
        self.assertEqual(changed[0], before[1][0])
        self.assertEqual(changed[1].frequency_hz, 100e6)
        with self.assertRaises(DeviceBusyError):
            self.control.set_output("新名称", 2, False, "busy")
        self.control.set_control_mode(False)
        with self.assertRaises(PermissionError):
            self.control.stop_scan(run["run_id"])
        self.assertFalse(self.control.stop_scan(run["run_id"], local=True)["devices_reserved"])

    def test_rf_sources_and_native_stop_failure(self):
        self.control.set_control_mode(True)
        ssg = self.add("微波", VIRTUAL_SSG_RESOURCE, DeviceKind.SIGLENT_SSG)
        lms = self.add("本振", VIRTUAL_VAUNIX_RESOURCE, DeviceKind.VAUNIX_LMS)
        for r in [ssg, lms]:
            power = [Setting(parameter="rf_power", value=-16, unit="dBm")]
            self.assertEqual(self.control.set_parameters(r.name, 1, power, r.id)["confirmation"], "confirmed")
            self.assertEqual(self.control.set_output(r.name, 1, True, "out" + r.id)["confirmation"], "confirmed")
        mixed = self.spec(self.a, lms, ssg, cartesian=True)
        self.assertEqual(self.control.preview_scan(mixed)["point_count"], 8)
        run = self.control.start_scan(mixed, "mixed")
        self.manager.virtual_lab.emit_trigger(self.ni.resource)
        deadline = time.monotonic() + 4
        while self.control.status()["scan"]["software_points_applied"] != 1 and time.monotonic() < deadline:
            time.sleep(.01)
        self.assertEqual(self.control.status()["scan"]["software_point_index"], 0)
        self.control.stop_scan(run["run_id"])
        run = self.control.start_scan(self.spec(ssg, native=True, ni=False), "native")
        self.assertIsNone(run["ni_edges"])
        self.assertIsNone(run["native"][ssg.id]["point"])
        with patch("rigol_control.siglent_linkage.SsgNativeLinkageParticipant.stop", side_effect=TimeoutError("timeout")):
            with self.assertRaises(TimeoutError):
                self.control.stop_scan(run["run_id"])
        self.assertEqual(self.manager.lease_owner(ssg.id), run["run_id"])
        self.assertFalse(self.control.stop_scan(run["run_id"])["devices_reserved"])


class McpTransportTests(unittest.TestCase):
    def test_registry_edits_update_open_windows_without_probing_or_rebinding_an_axis(self):
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt6.QtCore import QEvent
        from PyQt6.QtWidgets import QApplication
        from rigol_control.app import create_application
        from rigol_control.ui.main_window import DeviceCenterWindow

        app = QApplication.instance() or create_application(["mcp-registry-test"])
        with tempfile.TemporaryDirectory() as tmp, patch.object(DeviceCenterWindow, "probe_all") as probe:
            repo = DeviceRepository(tmp)
            first = repo.save(DeviceRecord.create(kind=DeviceKind.DG4000, name="DG4162", resource=VIRTUAL_DG_RESOURCE))
            home = DeviceCenterWindow(repo)
            home.update_panel.automatic.setChecked(False)
            home.open_mcp()
            control = home.mcp_panel.control
            home.open_linkage_tasks()
            linkage = home.linkage_window
            try:
                control.set_access_mode(AccessMode.DEVICE_MANAGEMENT)
                probe.reset_mock()
                second = control.add_device(DeviceKind.DG4000, "DG4162", VIRTUAL_DG2_RESOURCE, "add")["id"]
                axis = linkage.axis_editors[0]
                self.assertEqual(axis.device.currentData(), first.id)
                axis.device.setCurrentIndex(axis.device.findData(second))
                axis.channel.setCurrentIndex(axis.channel.findData(2))
                linkage._generate_table(show_message=False)
                linkage.point_table.item(0, 1).setText("3.25")
                first_card = home.cards[first.id]
                home.open_device(second)
                window = home.open_windows[second]
                control.rename_device(second, "泵浦光", "rename")
                self.assertIs(home.cards[first.id], first_card)
                self.assertEqual(home.cards[second].name_label.text(), "泵浦光")
                self.assertEqual(window.record.name, "泵浦光")
                self.assertIn("泵浦光", window.windowTitle())
                self.assertEqual(axis.device.currentData(), second)
                self.assertIn("泵浦光", axis.device.currentText())
                self.assertIn("泵浦光", linkage.point_table.horizontalHeaderItem(1).text())
                self.assertEqual(linkage.point_table.item(0, 1).text(), "3.25")
                ni = control.add_device(DeviceKind.NI_DAQ, "计数器", VIRTUAL_NI_RESOURCE, "ni")["id"]
                other = control.add_device(DeviceKind.NI_DAQ, "备用计数器", "SIM::NI_DAQ::2", "ni-2")["id"]
                window.ni_source.setCurrentIndex(window.ni_source.findData(ni))
                linkage.ni_source.setCurrentIndex(linkage.ni_source.findData(ni))
                control.delete_device(ni, "remove-ni")
                self.assertEqual(window.ni_source.currentData(), ni)
                self.assertIn("已删除", window.ni_source.currentText())
                self.assertIsNone(linkage.ni_source.currentData())
                with self.assertRaisesRegex(RuntimeError, "关闭"):
                    control.delete_device(second, "still-open")
                window.close()
                app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
                home.open_device(second)
                reopened = home.open_windows[second]
                self.assertEqual(reopened.ni_source.currentData(), ni)
                self.assertIn("已删除", reopened.ni_source.currentText())
                reopened.close()
                app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
                control.delete_device(other, "remove-ni-2")
                control.delete_device(second, "remove")
                self.assertNotIn(second, home.cards)
                self.assertEqual(home.count_label.text(), "1 台设备")
                self.assertIsNone(axis.device.currentData())
                self.assertIn("缺失设备", linkage.point_table.horizontalHeaderItem(1).text())
                self.assertFalse(linkage.generate_button.isEnabled())
                self.assertEqual(repo.list(), [first])
                probe.assert_not_called()
            finally:
                linkage.close()
                home.close()
                app.processEvents()

    def test_desktop_local_stop_after_listener_closed(self):
        import os
        from concurrent.futures import ThreadPoolExecutor

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt6.QtWidgets import QApplication
        from rigol_control.app import create_application
        from rigol_control.ui.main_window import DeviceCenterWindow

        app = QApplication.instance() or create_application(["mcp-ui-test"])
        def wait(predicate):
            deadline = time.monotonic() + 7
            while time.monotonic() < deadline:
                app.processEvents()
                if predicate():
                    return
                time.sleep(.005)
            self.fail("timed out waiting for the desktop")

        with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(1) as executor:
            repo = DeviceRepository(tmp)
            manager = DeviceConnectionManager()
            for kind, name, resource in ((DeviceKind.DG4000, "探测光", VIRTUAL_DG_RESOURCE),
                                         (DeviceKind.NI_DAQ, "计数卡", VIRTUAL_NI_RESOURCE)):
                manager.connect(repo.save(DeviceRecord.create(kind=kind, name=name, resource=resource)))
            home = DeviceCenterWindow(repo, manager)
            home.update_panel.automatic.setChecked(False)
            home.open_mcp()
            panel = home.mcp_panel
            try:
                panel.listener.start("temporary-test-credential", 0)
                wait(lambda: panel.listener.server.started and not home.probe_tasks)
                panel.refresh()
                self.assertEqual(panel.mode_selector.currentData(), "read_only")
                panel.mode_selector.setCurrentIndex(panel.mode_selector.findData("control"))
                self.assertTrue(panel.control.writable)
                spec = ScanSpec.model_validate({"axes": [{"device": "探测光", "channel": 2,
                    "parameter": "frequency", "unit": "Hz", "start": 200, "step": 5, "count": 2}],
                    "ni": {"device": "计数卡"}})
                started = executor.submit(panel.control.start_scan, spec, "from-client")
                wait(started.done)
                self.assertTrue(started.result()["devices_reserved"])
                self.assertFalse(home.close())
                panel.listen.click()
                wait(lambda: not panel.listener.active)
                panel.refresh()
                self.assertFalse(panel.control.writable)
                panel.stop_button.click()
                wait(lambda: not manager.active_leases() and panel._stop_task is None)
                self.assertTrue(home.close())
            finally:
                run = panel.control.status()["scan"]
                if run and run["devices_reserved"]:
                    panel.control.stop_scan(run["run_id"], local=True)
                panel.listener.stop()
                home.close()
                app.processEvents()

    def test_official_client_loopback(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
        try:
            from mcp_smoke import run
            self.assertTrue(run()["channel_2_verified"])
        finally:
            sys.path.pop(0)
