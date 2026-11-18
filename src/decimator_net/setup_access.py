"""Interactive setup for the web service's shared network passphrase."""

import argparse
import base64
import getpass
import os
from pathlib import Path
import tempfile


SYSTEM_ENV_FILE = Path("/etc/decimator-net/service.env")


def default_env_file():
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        return SYSTEM_ENV_FILE
    config_home = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return config_home / "decimator-net" / "service.env"


def printable_ascii(value):
    return bool(value) and all(0x20 <= ord(char) <= 0x7e for char in value)


def write_environment(path, host, passphrase):
    """Atomically save the service settings without putting the secret in argv."""
    path = Path(path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.is_symlink():
        raise ValueError("refusing to replace a symbolic-link environment file")

    managed = {
        "DECIMATOR_NET_HOST",
        "DECIMATOR_NET_API_TOKEN",
        "DECIMATOR_NET_API_TOKEN_B64",
    }
    existing = path.read_text(encoding="ascii") if path.exists() else ""
    preserved = [
        line for line in existing.splitlines()
        if not any(line.startswith(f"{key}=") for key in managed)
    ]
    encoded = base64.b64encode(passphrase.encode("ascii")).decode("ascii")
    lines = [*preserved, f"DECIMATOR_NET_HOST={host}",
             f"DECIMATOR_NET_API_TOKEN_B64={encoded}"]
    content = "\n".join(line for line in lines if line) + "\n"

    fd, temporary = tempfile.mkstemp(prefix=".service.env.", dir=path.parent)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="ascii") as target:
            target.write(content)
            target.flush()
            os.fsync(target.fileno())
        os.replace(temporary, path)
        os.chmod(path, 0o600)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Choose a network passphrase for the decimator-net API."
    )
    parser.add_argument(
        "--env-file", type=Path,
        help="service environment file (default: system or per-user config path)",
    )
    parser.add_argument(
        "--host", help="listen address; otherwise ask interactively (default: loopback)"
    )
    args = parser.parse_args(argv)

    print("Choose the address decimator-net should listen on.")
    print("Use 127.0.0.1 for this computer only, or the Pi's Tailnet IP for remote access.")
    print("There is no minimum length or complexity rule; weaker passphrases are easier to guess.")
    print("Use the passphrase only over a trusted private network or TLS: HTTP itself is not encrypted.")
    host = args.host or input("Listen address [127.0.0.1]: ").strip() or "127.0.0.1"
    if not host.isascii() or any(char.isspace() for char in host) or "=" in host:
        parser.error("listen address must be a non-empty ASCII host or IP address")

    first = getpass.getpass("Choose network access passphrase: ")
    second = getpass.getpass("Confirm network access passphrase: ")
    if first != second:
        parser.error("passphrases do not match")
    if not printable_ascii(first):
        parser.error("passphrase must use printable ASCII characters; there is no length or complexity requirement")

    path = args.env_file or default_env_file()
    try:
        saved = write_environment(path, host, first)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"Saved service settings to {saved} with mode 0600.")
    print("Restart decimator-net for the new address and passphrase to take effect.")
    if saved == SYSTEM_ENV_FILE:
        print("For the system service, run: sudo systemctl restart decimator-net.service")
    else:
        print("For a user service, run: systemctl --user restart decimator-net.service")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
