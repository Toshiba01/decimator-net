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
                self.assertEqual(len(json.load(response)["devices"]), 2)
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
                self.assertIn(b"Remote API token", response.read())
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_api_binding_requires_strong_token_outside_loopback(self):
        validate_api_binding("127.0.0.1", None)
        validate_api_binding("localhost", "a" * 32)
        with self.assertRaisesRegex(ValueError, "required"):
            validate_api_binding("0.0.0.0", None)
        with self.assertRaisesRegex(ValueError, "at least 32"):
            validate_api_binding("127.0.0.1", "short")

    def test_observed_post_reset_profile_replays_through_mapped_controls(self):
        root = Path(__file__).parents[1]
        evidence = json.loads(
            (root / "docs/evidence/hx-load-defaults-2026-11-14.json").read_text()
        )["post_reset"]
        profile = json.loads(
            (root / "docs/profiles/md-hx-post-load-defaults-2026-11-14.json").read_text()
        )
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
                             ["MD-HX", "MD-LX"])
            with urlopen(base + "/") as response:
                page = response.read()
                self.assertIn(b"decimator-net", page)
                self.assertIn(b"UNOFFICIAL PROJECT", page)
                self.assertNotIn(b"www.decimator.com", page)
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
