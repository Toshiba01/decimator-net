# Project TODOs

- [x] Rebrand the web interface as unofficial: remove the Decimator logo and
  `www.decimator.com` URL, add a placeholder picture of a squashed spider, and
  label the interface as unofficial.
- [x] Protect the HTTP API with a configurable bearer token before allowing a
  non-loopback bind; pass the token through the web panel and Companion secret
  configuration. Pi/VPN deployment validation remains pending.
- [ ] Validate the service on a Raspberry Pi Zero 2 W with both converters,
  including USB reconnects, Companion over a protected network connection, and
  a sustained polling run. See [the deployment design](pi-zero-design.md).
- [ ] Implement a confirmed HX Load Defaults workflow when a public or otherwise
  authorized reset command source is available and audit resulting state. The
  separate profile export/import/apply path is implemented; see
  [config-profile-format.md](config-profile-format.md). Current
  reset-effect evidence is in
  [the Load Defaults record](evidence/hx-load-defaults-2026-11-14.json).
