import unittest
from unittest.mock import patch

import decimctl

from decimator_net.cli import device_family, multiview_device_type, mv_configuration, poll, read_device
from decimator_net.control import set_mv_layout, set_mv_num_windows, set_mv_window_source


def blank_registers():
    raw = bytearray(0x200)
    raw[0:2] = b"GW"
    raw[2:4] = (1).to_bytes(2, "big")
    raw[4:6] = (2).to_bytes(2, "big")
    return raw


class FakeMultiviewer:
    """Stand-in for decimctl.Device backed by decimctl's real VFA register layout."""

    serial = b"MQD12345"
    desc = b"DMON-QUAD"
    custom_name = None
    raw = blank_registers()
    writes = []
    retain_writes = True

    def __init__(self, serial=None):
        self.requested_serial = serial

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    @property
    def device_type(self):
        return decimctl._SERIAL_PREFIX_TO_TYPE.get(self.serial[:3])

    @property
    def VFA(self):
        registers = decimctl.protocol.VFA_Registers.from_buffer_copy(bytes(type(self).raw))
        registers._device = self
        return registers

    registers = VFA

    def fpga_write_bytes(self, register, value):
        type(self).writes.append((register, bytes(value)))
        if type(self).retain_writes:
            type(self).raw[register:register + len(value)] = value


def reset_fake(serial=b"MQD12345", desc=b"DMON-QUAD"):
    FakeMultiviewer.serial = serial
    FakeMultiviewer.desc = desc
    FakeMultiviewer.raw = blank_registers()
    FakeMultiviewer.writes = []
    FakeMultiviewer.retain_writes = True


class MultiviewRecognitionTests(unittest.TestCase):
    def test_only_vfa_serial_prefixes_are_multiviewers(self):
        self.assertEqual(multiview_device_type("MQD12345"), decimctl.DeviceType.VFA_MQD)
        self.assertIsNotNone(multiview_device_type("VFB00001"))
        self.assertIsNone(multiview_device_type("CLD07151"))
        self.assertIsNone(multiview_device_type("LXAEG554"))
        self.assertIsNone(multiview_device_type("KPA00001"))
        self.assertIsNone(multiview_device_type("ZZZ00001"))
        self.assertIsNone(multiview_device_type(""))

    def test_family_keeps_converters_and_rejects_unknown_devices(self):
        self.assertEqual(device_family("MD-HX", "CLD07151"), "converter")
        self.assertEqual(device_family("MD-LX", "LXAEG554"), "converter")
        self.assertEqual(device_family("DMON-QUAD", "MQD12345"), "multiviewer")
        self.assertIsNone(device_family("12G-CROSS", "KPA00001"))


class MultiviewDecodeTests(unittest.TestCase):
    def test_codes_are_masked_and_variant_is_reported(self):
        raw = blank_registers()
        raw[0x35] = 0xA3
        raw[0x36] = 0xE5
        registers = decimctl.protocol.VFA_Registers.from_buffer_copy(bytes(raw))

        configuration = mv_configuration(registers, decimctl.DeviceType.VFA_MQD)

        self.assertEqual(configuration["num_windows_code"], 3)
        self.assertEqual(configuration["num_windows_code_max"], 15)
        self.assertEqual(configuration["mv_layout_code"], 5)
        self.assertEqual(configuration["mv_layout_code_max"], 31)
        self.assertEqual(configuration["device_type"], "VFA_MQD")
        self.assertEqual(configuration["max_windows"], 4)
        self.assertEqual(configuration["raw_registers_hex"], bytes(raw).hex())
        self.assertEqual(len(configuration["mv_layout_options"]), 32)
        self.assertEqual(configuration["mv_layout_options"][0], "100%")
        self.assertEqual(configuration["mv_layout_options"][8], "Custom 9")
        self.assertEqual(configuration["mv_layout_options"][29], "Custom 30")
        self.assertEqual(configuration["mv_layout_options"][30:], ["Top to Bottom", "Left to Right"])

    def test_window_sources_decode_two_windows_per_byte_low_nibble_first(self):
        raw = blank_registers()
        raw[0x38] = 0x21  # window 2 in the high nibble, window 1 in the low nibble
        raw[0x39] = 0x43
        raw[0x3F] = 0xFE
        registers = decimctl.protocol.VFA_Registers.from_buffer_copy(bytes(raw))

        quad = mv_configuration(registers, decimctl.DeviceType.VFA_MQD)
        self.assertEqual(quad["window_sources"], [1, 2, 3, 4])
        self.assertEqual(quad["window_source_code_max"], 15)

        sixteen = mv_configuration(registers, multiview_device_type("VPB00001"))
        self.assertEqual(len(sixteen["window_sources"]), 16)
        self.assertEqual(sixteen["window_sources"][:4], [1, 2, 3, 4])
        self.assertEqual(sixteen["window_sources"][14:], [14, 15])

    def test_variant_with_sector_flag_reports_its_window_limit(self):
        registers = decimctl.protocol.VFA_Registers.from_buffer_copy(bytes(blank_registers()))
        configuration = mv_configuration(registers, multiview_device_type("VLB00001"))
        self.assertEqual(configuration["device_type"], "VFA_VLA")
        self.assertEqual(configuration["max_windows"], 12)


@patch("decimctl.Device", FakeMultiviewer)
class MultiviewReadTests(unittest.TestCase):
    def test_read_device_reports_multiviewer_without_converter_inputs(self):
        reset_fake()
        FakeMultiviewer.raw[0x35] = 4
        FakeMultiviewer.raw[0x36] = 2

        device = read_device("MQD12345", "DMON-QUAD")

        self.assertEqual(device["family"], "multiviewer")
        self.assertEqual(device["model"], "DMON-QUAD")
        self.assertEqual(device["firmware"], "1.2")
        self.assertIsNone(device["inputs"])
        self.assertTrue(device["online"])
        self.assertEqual(device["configuration"]["num_windows_code"], 4)
        self.assertEqual(device["configuration"]["mv_layout_code"], 2)
        self.assertEqual(FakeMultiviewer.writes, [])

    def test_poll_includes_multiviewers_and_skips_unsupported_devices(self):
        reset_fake()
        discovered = [(b"Decimator", b"DMON-QUAD", b"MQD12345"), (b"Decimator", b"12G-CROSS", b"KPA00001")]
        with patch("decimator_net.cli.decimctl.list_devices", return_value=discovered):
            snapshot = poll({})
        self.assertEqual([device["serial"] for device in snapshot["devices"]], ["MQD12345"])
        self.assertEqual(snapshot["devices"][0]["family"], "multiviewer")

    def test_poll_marks_unreadable_multiviewer_offline_with_family(self):
        reset_fake()
        discovered = [(b"Decimator", b"DMON-QUAD", b"MQD12345")]
        with patch("decimator_net.cli.decimctl.list_devices", return_value=discovered), \
                patch("decimator_net.cli.read_device", side_effect=RuntimeError("usb busy")):
            snapshot = poll({})
        device = snapshot["devices"][0]
        self.assertFalse(device["online"])
        self.assertEqual(device["family"], "multiviewer")
        self.assertIn("usb busy", device["error"])


@patch("decimctl.Device", FakeMultiviewer)
@patch("decimator_net.control.decimctl.list_devices",
       return_value=[(b"Decimator", b"DMON-QUAD", b"MQD12345")])
class MultiviewWriteTests(unittest.TestCase):
    def test_layout_writes_one_byte_and_preserves_bits_outside_mask(self, _list_devices):
        reset_fake()
        FakeMultiviewer.raw[0x36] = 0xE1

        result = set_mv_layout("MQD12345", 7)

        self.assertEqual(FakeMultiviewer.writes, [(0x36, bytes([0xE7]))])
        self.assertEqual(result["configuration"]["mv_layout_code"], 7)
        self.assertEqual(result["family"], "multiviewer")

    def test_num_windows_writes_one_byte_and_preserves_bits_outside_mask(self, _list_devices):
        reset_fake()
        FakeMultiviewer.raw[0x35] = 0x52

        result = set_mv_num_windows("MQD12345", 4)

        self.assertEqual(FakeMultiviewer.writes, [(0x35, bytes([0x54]))])
        self.assertEqual(result["configuration"]["num_windows_code"], 4)

    def test_boundary_codes_are_accepted(self, _list_devices):
        reset_fake()
        self.assertEqual(set_mv_num_windows("MQD12345", 15)["configuration"]["num_windows_code"], 15)
        self.assertEqual(set_mv_num_windows("MQD12345", 0)["configuration"]["num_windows_code"], 0)
        self.assertEqual(set_mv_layout("MQD12345", 31)["configuration"]["mv_layout_code"], 31)
        self.assertEqual(set_mv_layout("MQD12345", 0)["configuration"]["mv_layout_code"], 0)

    def test_invalid_codes_are_rejected_before_usb(self, list_devices):
        reset_fake()
        for setter, bad in ((set_mv_num_windows, 16), (set_mv_layout, 32)):
            for value in (bad, -1, True, "3", 2.0, None):
                with self.subTest(setter=setter.__name__, value=value):
                    with self.assertRaises(ValueError):
                        setter("MQD12345", value)
        list_devices.assert_not_called()
        self.assertEqual(FakeMultiviewer.writes, [])

    def test_converter_and_unknown_serials_are_rejected_before_usb(self, list_devices):
        reset_fake()
        for serial in ("CLD07151", "LXAEG554", "KPA00001", "", None):
            with self.subTest(serial=serial):
                with self.assertRaisesRegex(ValueError, "not a Decimator multiviewer"):
                    set_mv_layout(serial, 1)
        list_devices.assert_not_called()
        self.assertEqual(FakeMultiviewer.writes, [])

    def test_disconnected_multiviewer_is_rejected_without_write(self, _list_devices):
        reset_fake()
        with self.assertRaisesRegex(ValueError, "not a connected"):
            set_mv_layout("MQD99999", 1)
        self.assertEqual(FakeMultiviewer.writes, [])

    def test_mismatched_opened_device_is_rejected_without_write(self, _list_devices):
        reset_fake(serial=b"MQD00002")
        with self.assertRaisesRegex(RuntimeError, "does not match"):
            set_mv_layout("MQD12345", 1)
        self.assertEqual(FakeMultiviewer.writes, [])

    def test_opened_device_with_different_model_is_rejected_without_write(self, _list_devices):
        reset_fake(desc=b"MD-HX")
        with self.assertRaisesRegex(RuntimeError, "does not match"):
            set_mv_layout("MQD12345", 1)
        self.assertEqual(FakeMultiviewer.writes, [])

    def test_store_route_writes_device_and_updates_snapshot(self, _list_devices):
        from decimator_net.web import SnapshotStore
        reset_fake()
        FakeMultiviewer.raw[0x36] = 0x40
        store = SnapshotStore()
        with patch("decimator_net.cli.decimctl.list_devices",
                   return_value=[(b"Decimator", b"DMON-QUAD", b"MQD12345")]):
            store.refresh()
        self.assertEqual(store.get()["devices"][0]["configuration"]["mv_layout_code"], 0)

        result = store.apply_control("/api/mv/layout", "MQD12345", 5)

        self.assertEqual(FakeMultiviewer.writes, [(0x36, bytes([0x45]))])
        self.assertEqual(result["configuration"]["mv_layout_code"], 5)
        self.assertEqual(store.get()["devices"][0]["configuration"]["mv_layout_code"], 5)

    def test_unexpected_register_signature_is_rejected_without_write(self, _list_devices):
        reset_fake()
        FakeMultiviewer.raw[0:2] = b"XX"
        with self.assertRaisesRegex(RuntimeError, "register signature"):
            set_mv_num_windows("MQD12345", 2)
        self.assertEqual(FakeMultiviewer.writes, [])

    def test_window_source_writes_one_byte_and_keeps_the_neighbouring_window(self, _list_devices):
        reset_fake()
        FakeMultiviewer.raw[0x38] = 0x10  # window 2 -> code 1, window 1 -> code 0
        FakeMultiviewer.raw[0x39] = 0x32

        result = set_mv_window_source("MQD12345", 1, 3)
        self.assertEqual(FakeMultiviewer.writes, [(0x38, bytes([0x13]))])
        self.assertEqual(result["configuration"]["window_sources"], [3, 1, 2, 3])

        FakeMultiviewer.writes = []
        result = set_mv_window_source("MQD12345", 4, 0)
        self.assertEqual(FakeMultiviewer.writes, [(0x39, bytes([0x02]))])
        self.assertEqual(result["configuration"]["window_sources"], [3, 1, 2, 0])

    def test_window_source_rejects_bad_window_or_code_before_usb(self, list_devices):
        reset_fake()
        for window, code in ((0, 1), (5, 1), (True, 1), ("1", 1), (None, 1), (1.0, 1),
                             (1, 16), (1, -1), (1, True), (1, "2"), (1, None)):
            with self.subTest(window=window, code=code):
                with self.assertRaises(ValueError):
                    set_mv_window_source("MQD12345", window, code)
        with self.assertRaisesRegex(ValueError, "not a Decimator multiviewer"):
            set_mv_window_source("CLD07151", 1, 1)
        list_devices.assert_not_called()
        self.assertEqual(FakeMultiviewer.writes, [])

    def test_window_source_limit_follows_the_device_variant(self, _list_devices):
        reset_fake(serial=b"VPB00001", desc=b"DMON-16S")
        with patch("decimator_net.control.decimctl.list_devices",
                   return_value=[(b"Decimator", b"DMON-16S", b"VPB00001")]):
            result = set_mv_window_source("VPB00001", 16, 15)
            self.assertEqual(FakeMultiviewer.writes, [(0x3F, bytes([0xF0]))])
            self.assertEqual(result["configuration"]["window_sources"][15], 15)
            with self.assertRaises(ValueError):
                set_mv_window_source("VPB00001", 17, 0)

    def test_http_window_source_route_reaches_the_device_and_rejects_bad_requests(self, _list_devices):
        import json
        import threading
        from http.server import ThreadingHTTPServer
        from urllib.error import HTTPError
        from urllib.request import Request, urlopen
        from decimator_net.web import SnapshotStore, handler_for

        reset_fake()
        store = SnapshotStore()
        with patch("decimator_net.cli.decimctl.list_devices",
                   return_value=[(b"Decimator", b"DMON-QUAD", b"MQD12345")]):
            store.refresh()
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(store))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/api/mv/window-source"

            def post(body):
                return urlopen(Request(url, json.dumps(body).encode(),
                                       {"Content-Type": "application/json"}, method="POST"))

            with post({"serial": "MQD12345", "window": 2, "code": 3}) as response:
                device = json.load(response)
            self.assertEqual(device["configuration"]["window_sources"], [0, 3, 0, 0])
            self.assertEqual(FakeMultiviewer.writes, [(0x38, bytes([0x30]))])
            self.assertEqual(store.get()["devices"][0]["configuration"]["window_sources"], [0, 3, 0, 0])

            for body in ({"serial": "MQD12345", "code": 1}, {"serial": "MQD12345", "window": 5, "code": 1},
                         {"serial": "MQD12345", "window": 1}, {"serial": "MQD12345", "window": 1, "code": 16}):
                with self.subTest(body=body):
                    with self.assertRaises(HTTPError) as rejected:
                        post(body)
                    self.assertEqual(rejected.exception.code, 400)
                    rejected.exception.close()
            self.assertEqual(len(FakeMultiviewer.writes), 1)
        finally:
            server.shutdown()
            server.server_close()

    def test_window_source_unretained_write_fails_readback(self, _list_devices):
        reset_fake()
        FakeMultiviewer.retain_writes = False
        with self.assertRaisesRegex(RuntimeError, "did not retain"):
            set_mv_window_source("MQD12345", 2, 3)

    def test_unretained_write_fails_readback(self, _list_devices):
        reset_fake()
        FakeMultiviewer.retain_writes = False
        with self.assertRaisesRegex(RuntimeError, "did not retain"):
            set_mv_layout("MQD12345", 9)
        self.assertEqual(FakeMultiviewer.writes, [(0x36, bytes([9]))])


if __name__ == "__main__":
    unittest.main()
