import base64
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch

from decimator_net import setup_access


class SetupAccessTests(unittest.TestCase):
    def test_short_user_chosen_passphrase_is_accepted_and_saved_privately(self):
        with tempfile.TemporaryDirectory() as temporary:
            env_file = Path(temporary) / "config" / "service.env"

            with patch.object(setup_access.getpass, "getpass", side_effect=["x", "x"]):
                self.assertEqual(
                    setup_access.main([
                        "--host", "127.0.0.1", "--env-file", str(env_file),
                    ]),
                    0,
                )

            content = env_file.read_text(encoding="ascii")
            self.assertIn("DECIMATOR_NET_HOST=127.0.0.1\n", content)
            self.assertIn(
                "DECIMATOR_NET_API_TOKEN_B64="
                + base64.b64encode(b"x").decode("ascii")
                + "\n",
                content,
            )
            self.assertNotIn("DECIMATOR_NET_API_TOKEN=x", content)
            self.assertEqual(stat.S_IMODE(env_file.stat().st_mode), 0o600)

    def test_environment_update_preserves_other_settings_and_replaces_managed_keys(self):
        with tempfile.TemporaryDirectory() as temporary:
            env_file = Path(temporary) / "service.env"
            env_file.write_text(
                "DECIMATOR_NET_PORT=8765\n"
                "DECIMATOR_NET_HOST=old\n"
                "DECIMATOR_NET_API_TOKEN=old-plain-token\n"
                "DECIMATOR_NET_API_TOKEN_B64=old-encoded-token\n",
                encoding="ascii",
            )

            setup_access.write_environment(env_file, "0.0.0.0", "a new phrase")

            content = env_file.read_text(encoding="ascii")
            self.assertIn("DECIMATOR_NET_PORT=8765\n", content)
            self.assertIn("DECIMATOR_NET_HOST=0.0.0.0\n", content)
            self.assertNotIn("DECIMATOR_NET_HOST=old\n", content)
            self.assertNotIn("old-plain-token", content)
            self.assertNotIn("old-encoded-token", content)
            encoded = next(
                line.split("=", 1)[1]
                for line in content.splitlines()
                if line.startswith("DECIMATOR_NET_API_TOKEN_B64=")
            )
            self.assertEqual(base64.b64decode(encoded), b"a new phrase")

    def test_mismatched_confirmation_does_not_create_environment_file(self):
        with tempfile.TemporaryDirectory() as temporary:
            env_file = Path(temporary) / "service.env"
            with patch.object(setup_access.getpass, "getpass", side_effect=["first", "second"]):
                with self.assertRaises(SystemExit) as raised:
                    setup_access.main([
                        "--host", "127.0.0.1", "--env-file", str(env_file),
                    ])

            self.assertEqual(raised.exception.code, 2)
            self.assertFalse(env_file.exists())

    def test_passphrase_must_be_printable_ascii_but_has_no_length_floor(self):
        self.assertTrue(setup_access.printable_ascii("x"))
        self.assertTrue(setup_access.printable_ascii(" "))
        self.assertFalse(setup_access.printable_ascii(""))
        self.assertFalse(setup_access.printable_ascii("café"))
        self.assertFalse(setup_access.printable_ascii("line\nbreak"))


if __name__ == "__main__":
    unittest.main()
