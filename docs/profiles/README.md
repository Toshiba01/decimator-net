# Observed configuration profiles

`md-hx-post-load-defaults-2026-11-14.json` records the mapped MD-HX settings
read after the visible **Load Defaults** operation in UCP 3.0.6 ARM. It was
generated from the `post_reset` snapshot in
[`../evidence/hx-load-defaults-2026-11-14.json`](../evidence/hx-load-defaults-2026-11-14.json)
using the same profile exporter as the web panel.

The profile applies 77 mapped setting steps through the normal validated
setters. It does not invoke the device's native reset, restore unmapped or
unknown fields, update firmware, or guarantee that every included value is a
factory default. Treat it as a reproducible record of this unit's observed
post-reset mapped state. Review the steps before applying; routing changes can
alter the video signal path.

For the profile schema and apply behavior, see
[`../config-profile-format.md`](../config-profile-format.md).
