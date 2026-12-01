import json
from pathlib import Path
import threading
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import unittest
from unittest.mock import patch

from decimator_net.profiles import export_profile
from decimator_net.web import SnapshotStore, handler_for, validate_api_binding


MULTIVIEWER = {
    "serial": "MQD12345", "model": "DMON-QUAD", "family": "multiviewer", "custom_name": "",
    "firmware": "1.2", "register_version": "1.2", "online": True, "inputs": None,
    "configuration": {"raw_registers_hex": "4757", "device_type": "VFA_MQD", "max_windows": 4,
                      "num_windows_code": 3, "num_windows_code_max": 15,
                      "mv_layout_code": 1, "mv_layout_code_max": 31,
                      "window_sources": [0, 1, 3, 2], "window_source_code_max": 15},
    "error": None,
}


class WebPanelTests(unittest.TestCase):
    def test_api_token_protects_reads_and_writes_and_allows_authenticated_cors(self):
        fixture = Path(__file__).with_name("fixtures") / "status.json"
        store = SnapshotStore(fixture)
        store.refresh()
        token = "a" * 32
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(store, token))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            for headers in ({}, {"Authorization": "Bearer " + "b" * 32}):
                request = Request(base + "/api/status", headers=headers)
                with self.assertRaises(HTTPError) as rejected:
                    urlopen(request)
                self.assertEqual(rejected.exception.code, 401)
                rejected.exception.close()

            request = Request(base + "/api/hx/hdmi-output-source",
                              json.dumps({"serial": "CLD07151", "source": 1}).encode(),
                              {"Content-Type": "application/json"}, method="POST")
            with patch.object(store, "apply_control") as write:
                with self.assertRaises(HTTPError) as rejected:
                    urlopen(request)
                self.assertEqual(rejected.exception.code, 401)
                rejected.exception.close()
                write.assert_not_called()

            request = Request(base + "/api/status", headers={"Authorization": f"Bearer {token}"})
            with urlopen(request) as response:
                self.assertEqual(len(json.load(response)["devices"]), 9)
                self.assertEqual(response.headers["Access-Control-Allow-Origin"], "*")

            request = Request(base + "/api/hx/hdmi-output-source", method="OPTIONS",
                              headers={"Origin": "http://companion.example",
                                       "Access-Control-Request-Method": "POST",
                                       "Access-Control-Request-Headers": "authorization,content-type"})
            with urlopen(request) as response:
                self.assertEqual(response.status, 204)
                self.assertIn("Authorization", response.headers["Access-Control-Allow-Headers"])

            body = json.dumps({"serial": "CLD07151", "source": 1}).encode()
            request = Request(base + "/api/hx/hdmi-output-source", body,
                              {"Authorization": f"Bearer {token}",
                               "Content-Type": "application/json", "Origin": "http://companion.example"},
                              method="POST")
            with patch.object(store, "apply_control", return_value={"serial": "CLD07151"}) as write:
                with urlopen(request) as response:
                    self.assertEqual(json.load(response)["serial"], "CLD07151")
                write.assert_called_once_with("/api/hx/hdmi-output-source", "CLD07151", 1)

            with urlopen(base + "/") as response:
                self.assertIn(b"Network access passphrase", response.read())
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_api_binding_accepts_user_chosen_passphrase_strength(self):
        validate_api_binding("127.0.0.1", None)
        validate_api_binding("localhost", "short")
        validate_api_binding("0.0.0.0", "short")
        with self.assertRaisesRegex(ValueError, "required"):
            validate_api_binding("0.0.0.0", None)

    def test_observed_post_reset_profile_replays_through_mapped_controls(self):
        root = Path(__file__).parents[1]
        evidence = json.loads(
            (root / "docs/evidence/hx-load-defaults-2026-11-14.json").read_text()
        )["post_reset"]
        profile = json.loads(
            (root / "docs/profiles/md-hx-post-load-defaults-2026-11-14.json").read_text()
        )
        bundled = json.loads(
            (root / "src/decimator_net/static/md-hx-observed-defaults.json").read_text()
        )
        self.assertEqual(bundled, profile)
        expected = export_profile({
            "model": evidence["model"],
            "serial": evidence["serial"],
            "configuration": evidence["configuration"],
        })
        expected["name"] = profile["name"]
        self.assertEqual(profile, expected)

        store = SnapshotStore()
        store.snapshot = {"devices": [evidence]}
        with patch.object(store, "apply_control", return_value={"serial": evidence["serial"]}) as write:
            result, status = store.apply_profile(evidence["serial"], profile)

        self.assertEqual(status, 200)
        self.assertTrue(result["ok"])
        self.assertEqual(len(result["applied"]), 77)
        self.assertEqual(write.call_count, 77)

    def test_observed_lx_defaults_profile_is_bundled_and_replays(self):
        root = Path(__file__).parents[1]
        evidence = json.loads(
            (root / "docs/evidence/lx-post-load-defaults-2026-11-18.json").read_text()
        )
        profile = json.loads(
            (root / "docs/profiles/md-lx-post-load-defaults-2026-11-18.json").read_text()
        )
        bundled = json.loads(
            (root / "src/decimator_net/static/md-lx-observed-defaults.json").read_text()
        )
        expected = dict(evidence)
        expected["name"] = profile["name"]
        self.assertEqual(profile, expected)
        self.assertEqual(bundled, profile)

        store = SnapshotStore()
        store.snapshot = {"devices": [{"model": "MD-LX", "serial": "LXAEG554", "online": True}]}
        with patch.object(store, "apply_control", return_value={"serial": "LXAEG554"}) as write:
            result, status = store.apply_profile("LXAEG554", profile)

        self.assertEqual(status, 200)
        self.assertTrue(result["ok"])
        self.assertEqual(result["applied"], [{"control": "/api/lx/output-mode", "ok": True}])
        write.assert_called_once_with("/api/lx/output-mode", "LXAEG554", 0)

    def test_malformed_later_profile_step_prevents_all_writes(self):
        store = SnapshotStore()
        serial = "CLD07151"
        store.snapshot = {"devices": [{"model": "MD-HX", "serial": serial, "online": True}]}
        profile = {
            "format": "decimator-net-profile",
            "version": 1,
            "model": "MD-HX",
            "steps": [
                {"control": "/api/hx/umd-enabled", "payload": {"enabled": 1}},
                {"control": "/api/hx/audio-pair", "payload": {"output": "hdmi", "pair": []}},
            ],
        }
        with patch.object(store, "apply_control") as write:
            with self.assertRaisesRegex(ValueError, "audio pair must be an integer"):
                store.apply_profile(serial, profile)
            write.assert_not_called()

    def test_multiview_routes_dispatch_integer_code_and_reject_bad_code(self):
        serial = "MQD12345"
        store = SnapshotStore()
        store.snapshot = {"devices": [dict(MULTIVIEWER)]}
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(store))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            for path, setter, code in (("/api/mv/num-windows", "set_mv_num_windows", 3),
                                       ("/api/mv/layout", "set_mv_layout", 17)):
                fresh = dict(MULTIVIEWER, firmware=f"after {path}")
                request = Request(base + path, json.dumps({"serial": serial, "code": code}).encode(),
                                  {"Content-Type": "application/json"}, method="POST")
                with patch("decimator_net.web.set_mv_num_windows") as num_windows, \
                        patch("decimator_net.web.set_mv_layout") as layout:
                    called = {"set_mv_num_windows": num_windows, "set_mv_layout": layout}[setter]
                    called.return_value = fresh
                    with urlopen(request) as response:
                        self.assertEqual(json.load(response), fresh)
                    called.assert_called_once_with(serial, code)
                    self.assertEqual(num_windows.call_count + layout.call_count, 1)
                self.assertEqual(store.get()["devices"], [fresh])

                # The real setter rejects a non-integer or missing code before any USB access.
                for body in ({"serial": serial, "code": "3"}, {"serial": serial, "code": 1.0},
                             {"serial": serial, "code": True}, {"serial": serial},
                             {"serial": serial, "source": 1}, {"serial": serial, "code": 32}):
                    request = Request(base + path, json.dumps(body).encode(),
                                      {"Content-Type": "application/json"}, method="POST")
                    with patch("decimator_net.control.decimctl") as usb:
                        with self.assertRaises(HTTPError) as rejected:
                            urlopen(request)
                        self.assertEqual(rejected.exception.code, 400)
                        self.assertIn("code must be between 0 and", json.load(rejected.exception)["error"])
                        rejected.exception.close()
                        self.assertEqual(usb.mock_calls, [])
                self.assertEqual(store.get()["devices"], [fresh])

            with patch("decimator_net.web.set_mv_layout", side_effect=ValueError("bad code")) as layout:
                request = Request(base + "/api/mv/layout", json.dumps({"serial": serial, "source": 1}).encode(),
                                  {"Content-Type": "application/json"}, method="POST")
                with self.assertRaises(HTTPError) as rejected:
                    urlopen(request)
                self.assertEqual(rejected.exception.code, 400)
                self.assertEqual(json.load(rejected.exception)["error"], "bad code")
                rejected.exception.close()
                layout.assert_called_once_with(serial, None)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_multiviewer_profile_applies_both_steps_in_order(self):
        serial = "MQD12345"
        store = SnapshotStore()
        store.snapshot = {"devices": [dict(MULTIVIEWER)]}
        profile = {
            "format": "decimator-net-profile",
            "version": 1,
            "model": "DMON-QUAD",
            "steps": [
                {"control": "/api/mv/num-windows", "payload": {"code": 2}},
                {"control": "/api/mv/layout", "payload": {"code": 5}},
            ],
        }
        calls = []
        with patch("decimator_net.web.set_mv_num_windows",
                   side_effect=lambda serial, code: calls.append(("num-windows", serial, code)) or dict(MULTIVIEWER)), \
                patch("decimator_net.web.set_mv_layout",
                      side_effect=lambda serial, code: calls.append(("layout", serial, code)) or dict(MULTIVIEWER)):
            result, status = store.apply_profile(serial, profile)

        self.assertEqual(status, 200)
        self.assertEqual(result, {"ok": True, "model": "DMON-QUAD", "serial": serial, "applied": [
            {"control": "/api/mv/num-windows", "ok": True}, {"control": "/api/mv/layout", "ok": True}]})
        self.assertEqual(calls, [("num-windows", serial, 2), ("layout", serial, 5)])

        profile["steps"].append({"control": "/api/mv/layout", "payload": {"code": 6}})
        with patch.object(store, "apply_control") as write:
            with self.assertRaisesRegex(ValueError, "duplicate control in profile: /api/mv/layout"):
                store.apply_profile(serial, profile)
            write.assert_not_called()

    def test_profile_controls_and_model_must_match_selected_device_family(self):
        store = SnapshotStore()
        store.snapshot = {"devices": [
            dict(MULTIVIEWER),
            {"model": "MD-HX", "family": "converter", "serial": "CLD07151", "online": True},
            {"model": "MD-LX", "family": "converter", "serial": "LXAEG554", "online": True},
            {"model": "MD-QUAD", "family": None, "serial": "XYZ00001", "online": True},
        ]}
        mv_step = {"control": "/api/mv/num-windows", "payload": {"code": 2}}
        hx_step = {"control": "/api/hx/umd-enabled", "payload": {"enabled": 1}}
        lx_step = {"control": "/api/lx/output-mode", "payload": {"mode": 0}}
        for serial, model, steps, message in (
            ("MQD12345", "DMON-QUAD", [mv_step, hx_step], "'/api/hx/umd-enabled' is not available for profile model DMON-QUAD"),
            ("MQD12345", "DMON-QUAD", [mv_step, lx_step], "'/api/lx/output-mode' is not available for profile model DMON-QUAD"),
            ("CLD07151", "MD-HX", [hx_step, mv_step], "'/api/mv/num-windows' is not available for profile model MD-HX"),
            ("LXAEG554", "MD-LX", [lx_step, mv_step], "'/api/mv/num-windows' is not available for profile model MD-LX"),
            ("MQD12345", "DMON-4S", [mv_step], "profile model DMON-4S does not match selected DMON-QUAD"),
            ("MQD12345", "MD-HX", [hx_step], "profile model MD-HX does not match selected DMON-QUAD"),
            ("CLD07151", "MD-LX", [lx_step], "profile model MD-LX does not match selected MD-HX"),
            ("CLD07151", "DMON-QUAD", [mv_step], "profile model must be MD-HX or MD-LX"),
            ("XYZ00001", "MD-QUAD", [mv_step], "profile model must be MD-HX or MD-LX"),
            ("MQD12345", None, [mv_step], "profile model must be MD-HX or MD-LX"),
        ):
            profile = {"format": "decimator-net-profile", "version": 1, "model": model, "steps": steps}
            with patch.object(store, "apply_control") as write:
                with self.assertRaisesRegex(ValueError, message):
                    store.apply_profile(serial, profile)
                write.assert_not_called()

    def test_multiviewer_export_contains_only_mapped_codes(self):
        store = SnapshotStore()
        store.snapshot = {"devices": [dict(MULTIVIEWER)]}
        profile = store.export_profile("MQD12345")
        self.assertEqual(profile, {
            "format": "decimator-net-profile",
            "version": 1,
            "model": "DMON-QUAD",
            "name": "DMON-QUAD MQD12345 configuration",
            "steps": [
                {"control": "/api/mv/num-windows", "payload": {"code": 3}},
                {"control": "/api/mv/layout", "payload": {"code": 1}},
                {"control": "/api/mv/window-source", "payload": {"window": 1, "code": 0}},
                {"control": "/api/mv/window-source", "payload": {"window": 2, "code": 1}},
                {"control": "/api/mv/window-source", "payload": {"window": 3, "code": 3}},
                {"control": "/api/mv/window-source", "payload": {"window": 4, "code": 2}},
            ],
            "warnings": [],
        })
        self.assertNotIn("raw_registers_hex", json.dumps(profile))

        with patch.object(store, "apply_control", return_value=dict(MULTIVIEWER)) as write:
            result, status = store.apply_profile("MQD12345", profile)
        self.assertEqual(status, 200)
        self.assertEqual([call.args for call in write.call_args_list],
                         [("/api/mv/num-windows", "MQD12345", 3), ("/api/mv/layout", "MQD12345", 1),
                          ("/api/mv/window-source", "MQD12345", {"window": 1, "code": 0}),
                          ("/api/mv/window-source", "MQD12345", {"window": 2, "code": 1}),
                          ("/api/mv/window-source", "MQD12345", {"window": 3, "code": 3}),
                          ("/api/mv/window-source", "MQD12345", {"window": 4, "code": 2})])

        duplicate = dict(profile, steps=profile["steps"] + [
            {"control": "/api/mv/window-source", "payload": {"window": 2, "code": 0}}])
        with patch.object(store, "apply_control") as write:
            with self.assertRaisesRegex(ValueError, "duplicate control in profile"):
                store.apply_profile("MQD12345", duplicate)
            write.assert_not_called()
        with self.assertRaisesRegex(ValueError, "cannot export unmapped multiviewer window_sources"):
            export_profile(dict(MULTIVIEWER, configuration={"num_windows_code": 3, "mv_layout_code": 1}))

        with self.assertRaisesRegex(ValueError, "only MD-HX, MD-LX and multiviewer profiles are supported"):
            export_profile({"model": "DMON-QUAD", "family": None, "serial": "XYZ00001"})
        with self.assertRaisesRegex(ValueError, "cannot export unmapped multiviewer mv_layout_code"):
            export_profile(dict(MULTIVIEWER, configuration={"num_windows_code": 3}))

    def test_serves_fixture_status_and_packaged_page(self):
        fixture = Path(__file__).with_name("fixtures") / "status.json"
        store = SnapshotStore(fixture)
        store.refresh()
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(store))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            with urlopen(base + "/api/status") as response:
                data = json.load(response)
                self.assertEqual(response.headers["Cache-Control"], "no-store")
            self.assertEqual([item["model"] for item in data["devices"]],
                             ["MD-HX", "MD-LX", "DMON-QUAD", "DMON-QUAD", "DMON-6S",
                              "MC-DMON-9S", "DMON-12S", "DMON-16S", "DMON-6S"])
            self.assertEqual([item["family"] for item in data["devices"]],
                             ["converter", "converter"] + ["multiviewer"] * 7)
            for item in data["devices"][2:]:
                configuration = item["configuration"]
                self.assertEqual(len(configuration["window_sources"]), configuration["max_windows"])
                self.assertEqual(len(configuration["mv_layout_options"]), 32)
            with urlopen(base + "/api/profile/export?serial=MQD00001") as response:
                self.assertEqual(json.load(response)["steps"], [
                    {"control": "/api/mv/num-windows", "payload": {"code": 3}},
                    {"control": "/api/mv/layout", "payload": {"code": 1}},
                    {"control": "/api/mv/window-source", "payload": {"window": 1, "code": 0}},
                    {"control": "/api/mv/window-source", "payload": {"window": 2, "code": 1}},
                    {"control": "/api/mv/window-source", "payload": {"window": 3, "code": 2}},
                    {"control": "/api/mv/window-source", "payload": {"window": 4, "code": 3}}])
            with urlopen(base + "/") as response:
                page = response.read()
                self.assertIn(b"decimator-net", page)
                self.assertIn(b"UNOFFICIAL PROJECT", page)
                self.assertNotIn(b"www.decimator.com", page)
            with urlopen(base + "/md-hx-observed-defaults.json") as response:
                self.assertEqual(response.headers["Content-Type"], "application/json; charset=utf-8")
                profile = json.load(response)
                self.assertEqual(profile["model"], "MD-HX")
                self.assertEqual(len(profile["steps"]), 77)
            with urlopen(base + "/md-lx-observed-defaults.json") as response:
                self.assertEqual(response.headers["Content-Type"], "application/json; charset=utf-8")
                profile = json.load(response)
                self.assertEqual(profile["model"], "MD-LX")
                self.assertEqual(profile["steps"], [{"control": "/api/lx/output-mode", "payload": {"mode": 0}}])
            request = Request(base + "/api/lx/output-mode",
                              json.dumps({"serial": "LXAEG554", "mode": 3}).encode(),
                              {"Content-Type": "application/json"}, method="POST")
            with self.assertRaises(HTTPError) as rejected:
                urlopen(request)
            self.assertEqual(rejected.exception.code, 400)
            self.assertEqual(json.load(rejected.exception)["error"],
                             "fixture preview cannot write to hardware")
            rejected.exception.close()
            with patch.object(store, "apply_control", return_value={"serial": "CLD07151"}) as write:
                request = Request(base + "/api/hx/hdmi-output-source",
                                  json.dumps({"serial": "CLD07151", "source": 1}).encode(),
                                  {"Content-Type": "application/json"}, method="POST")
                with urlopen(request) as response:
                    self.assertEqual(json.load(response)["serial"], "CLD07151")
                write.assert_called_once_with("/api/hx/hdmi-output-source", "CLD07151", 1)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
