#!/usr/bin/env bash
set -euo pipefail

readonly app_dir=/opt/decimator-net
readonly env_dir=/etc/decimator-net
readonly service_name=decimator-net
readonly script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

fail() {
  printf 'decimator-net installer: %s\n' "$*" >&2
  exit 1
}

if [[ "$(id -u)" -ne 0 ]]; then
  fail "run with sudo: sudo $0 /path/to/wheelhouse"
fi

if [[ "$#" -ne 1 || ! -d "$1" ]]; then
  fail "provide a directory containing the decimator-net, decimctl, and dependency wheels"
fi

wheelhouse="$(cd -- "$1" && pwd)"
compgen -G "$wheelhouse/decimator_net-*.whl" >/dev/null || fail "no decimator-net wheel found in $wheelhouse"
compgen -G "$wheelhouse/decimctl-*.whl" >/dev/null || fail "no decimctl wheel found in $wheelhouse"

for command_name in getent groupadd id install python3 systemctl udevadm useradd; do
  command -v "$command_name" >/dev/null || fail "required command not found: $command_name"
done

printf 'Ensure no user-owned decimator-net service is using the converter USB devices.\n'

if ! getent group "$service_name" >/dev/null; then
  groupadd --system "$service_name"
fi

if ! id -u "$service_name" >/dev/null 2>&1; then
  useradd --system --gid "$service_name" --no-create-home \
    --home-dir /nonexistent --shell /usr/sbin/nologin "$service_name"
elif [[ "$(id -gn "$service_name")" != "$service_name" ]]; then
  fail "existing $service_name account must use the $service_name primary group"
fi

install -d -o root -g root -m 0755 "$app_dir"
install -d -o root -g root -m 0700 "$env_dir"

if [[ ! -x "$app_dir/venv/bin/python" ]]; then
  python3 -m venv "$app_dir/venv"
fi

"$app_dir/venv/bin/python" -m pip install \
  --no-index --find-links "$wheelhouse" --upgrade decimator-net

install -o root -g root -m 0644 \
  "$script_dir/decimator-net.service" \
  /etc/systemd/system/decimator-net.service
install -o root -g root -m 0644 \
  "$script_dir/99-decimator-net.rules" \
  /etc/udev/rules.d/99-decimator-net.rules

udevadm control --reload-rules
systemctl daemon-reload
systemctl enable decimator-net.service
if systemctl is-active --quiet decimator-net.service; then
  systemctl restart decimator-net.service
else
  systemctl start decimator-net.service
fi

printf '\nInstalled and enabled decimator-net at boot.\n'
printf 'On first install the service listens on loopback. Existing network settings are preserved.\n'
printf 'Reconnect the converters if their USB permissions do not update.\n'
printf 'To configure remote access, run: sudo %s/venv/bin/decimator-net-setup-access\n' "$app_dir"
