"""Collect timestamped status from MD-HX and MD-LX USB devices."""

import argparse
from datetime import datetime, timezone
import json
import sys
import time

import decimctl
from .compat import apply_decimctl_04_fixes

def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def decoded(value):
    if isinstance(value, bytes):
        return value.decode("ascii", errors="replace")
    return str(value)


def input_status(registers, number, display=None):
    status = display if display is not None else str(getattr(registers, f"Input{number}Status"))
    locked = bool(getattr(registers, f"Input{number}Locked"))
    decoded_format = status if locked and status != "Unknown" else None
    return {
        "locked": locked,
        "format": decoded_format,
        "display": status,
        "decode": "unlocked" if not locked else "known" if decoded_format else "unknown_format",
        "raw": {
            "standard": int(getattr(registers, f"Input{number}Standard")),
            "format": int(getattr(registers, f"Input{number}Format")),
            "fractional": int(getattr(registers, f"Input{number}HDFractional")),
            "three_g_b": int(getattr(registers, f"Input{number}3GB")),
        },
    }


def hx_configuration(registers, snapshot=None):
    """Return confirmed MD-HX V2 routing and scaler configuration.

    The configured scaler format is not necessarily an active output format:
    either output may bypass the scaler and use an input directly.
    """
    output_sources = {0: "sdi_input", 1: "hdmi_input", 2: "scaler"}
    input_sources = {0: "sdi_input", 1: "hdmi_input"}
    routing = (snapshot or {}).get("configured_routing", {})
    source_names = {"SDI_IN": "sdi_input", "HDMI_IN": "hdmi_input", "DUC": "scaler"}
    references = {0: "source", 1: "free_run", 2: "sdi_input", 3: "hdmi_input"}
    overlay_targets = {0: "sdi_input", 1: "hdmi_input", 2: "scaler", 3: "none"}
    sdi_source = source_names.get(routing.get("sdi_output_source"), output_sources.get(int(registers.SO_Source)))
    hdmi_source = source_names.get(routing.get("hdmi_output_source"), output_sources.get(int(registers.HO_Source)))
    return {
        # Keep a diagnostic copy of the public decimctl register structure so
        # front-panel experiments can identify currently unnamed fields.
        "raw_registers_hex": bytes(registers).hex(),
        "sdi_output_source": sdi_source,
        "hdmi_output_source": hdmi_source,
        "scaler_source": source_names.get(routing.get("scaler_source"), input_sources.get(int(registers.DUC_Source))),
        "scaler_reference": references.get((bytes(registers)[type(registers).DUC_Ref.offset] >> 1) & 3),
        "overlay_target": overlay_targets.get(int(registers.Overlay) & 3),
        "scaler_output_format": (snapshot or {}).get("configured_scaler_output_format", getattr(registers, "OutputFormat", None)),
        "scaler_output_format_options": list(getattr(decimctl.protocol, "CPA_HX_V2_OUTPUT_FORMATS", ())),
        "scaler_routed": sdi_source == "scaler" or hdmi_source == "scaler",
        "auto_save": bool(registers.AutoSave & 1),
        "loop_enable": bool(registers.Loop_Enable & 1),
        "output_3g_b": bool(registers.OUT_3G_B & 1),
        "psf_in_enable": bool(registers.PSFINEnable & 1),
        "horizontal_filter": registers.DUC_HF.name.lower(),
        "horizontal_filter_options": [value.name.lower() for value in decimctl.protocol.DUC_HF],
        "motion_detect_level": int(registers.DUC_TH1) & 0x3ff,
        "vertical_flip": bool(registers.DUC_V_FLIP_EN),
        "horizontal_flip": bool(registers.DUC_H_FLIP_EN),
        "hdmi_output_type": decimctl.protocol.HO_Type(bytes(registers)[type(registers).HO_Type.offset] & 7).name,
        "lcd_off_time": registers.LCDOffTime.name,
        "return_to_status_time_code": int(registers.ReturnToStatusTime) & 7,
        "return_to_status_time_options": ["5 seconds", "15 seconds", "30 seconds", "1 minute", "5 minutes", "10 minutes", "30 minutes", "NEVER"],
        "tpg_enabled": bool(registers.TPG_EN),
        "tpg_pattern_code": int(registers.TPG_Pattern) & 0x3f,
        "tpg_pattern_options": list(decimctl.protocol.CPA_HX_V2_TPG_PATTERNS),
        "tpg_pattern": (decimctl.protocol.CPA_HX_V2_TPG_PATTERNS[int(registers.TPG_Pattern) & 0x3f]
                        if (int(registers.TPG_Pattern) & 0x3f) < len(decimctl.protocol.CPA_HX_V2_TPG_PATTERNS)
                        else None),
        "sdi_test_audio": decimctl.protocol.CPA_HX_V2_TEST_AUDIO[int(registers.SO_Test_Audio) & 3],
        "hdmi_test_audio": decimctl.protocol.CPA_HX_V2_TEST_AUDIO[int(registers.HO_Test_Audio) & 3],
        "umd_enabled": bool(bytes(registers)[0x45] & 1),
        "umd_text": bytes(registers)[0xc0:0xd0].decode("ascii", errors="replace").rstrip(" "),
        "umd_foreground_code": bytes(registers)[0x46] & 0x1f,
        "umd_foreground_options": list(decimctl.protocol.CPA_HX_V2_UMD_FOREGROUNDS),
        "umd_background_code": bytes(registers)[0x47] & 0x1f,
        "umd_background_option_code": decimctl.protocol.CPA_HX_V2_UMD_BACKGROUND_RAW_TO_MENU.get(
            bytes(registers)[0x47] & 0x1f, -1),
        "umd_background_options": list(decimctl.protocol.CPA_HX_V2_UMD_BACKGROUNDS),
        "input_format_overlay_code": bytes(registers)[0x40] & 3,
        "input_format_overlay_options": list(decimctl.protocol.CPA_HX_V2_INPUT_FORMAT_OVERLAY_OPTIONS),
        "input_format_foreground_code": bytes(registers)[0x41] & 0x1f,
        "input_format_foreground_options": list(decimctl.protocol.CPA_HX_V2_UMD_FOREGROUNDS),
        "input_format_background_code": bytes(registers)[0x42] & 0x1f,
        "input_format_background_option_code": decimctl.protocol.CPA_HX_V2_UMD_BACKGROUND_RAW_TO_MENU.get(
            bytes(registers)[0x42] & 0x1f, -1),
        "input_format_background_options": list(decimctl.protocol.CPA_HX_V2_UMD_BACKGROUNDS),
        "no_signal_foreground_code": int(registers.NoSignalForeground) & 7,
        "no_signal_background_code": int(registers.NoSignalBackground) & 7,
        "no_signal_color_options": list(decimctl.protocol.CPA_HX_V2_NO_SIGNAL_COLORS),
        "test_audio_options": list(decimctl.protocol.CPA_HX_V2_TEST_AUDIO),
        "audio_pairs": {
            "hdmi": [getattr(registers, f"HDMI_Pair{n}").name for n in range(1, 5)],
            "sdi": [getattr(registers, f"SDI_Pair{n}").name for n in range(1, 9)],
        },
        "audio_pair_options": [value.name for value in decimctl.protocol.AudioPair],
        "aspect_codes": {
            "sdi_to_sdi": int(registers.DUC_S2S_Aspect) & 0x1f,
            "sdi_to_hdmi": int(registers.DUC_S2H_Aspect) & 0x1f,
            "hdmi_to_sdi": int(registers.DUC_H2S_Aspect) & 0x1f,
            "hdmi_to_hdmi": int(registers.DUC_H2H_Aspect) & 0x1f,
        },
        "sd_in_aspect_code": int(registers.DUC_S2S_Aspect) & 0x1f,
        "sd_in_aspect_options": list(decimctl.protocol.CPA_HX_V2_SD_IN_ASPECTS),
        "sd_out_aspect_code": int(registers.DUC_S2H_Aspect) & 0x1f,
        "sd_out_aspect_options": list(decimctl.protocol.CPA_HX_V2_SD_OUT_ASPECTS),
        "in_image_aspect_code": int(registers.DUC_H2S_Aspect) & 0x1f,
        "in_image_aspect_options": list(decimctl.protocol.CPA_HX_V2_IN_IMAGE_ASPECTS),
        "out_image_aspect_code": (int(registers.DUC_H2S_Aspect) >> 5) & 7,
        "out_image_aspect_options": list(decimctl.protocol.CPA_HX_V2_OUT_IMAGE_ASPECTS),
        "graticules": {
            "safe_action_enabled": bool(
                bytes(registers)[decimctl.protocol.CPA_HX_V2_GRATICULE_SAFE_ACTION_OFFSET]
                & decimctl.protocol.CPA_HX_V2_GRATICULE_SAFE_ACTION_MASK
            ),
            "safe_title_enabled": bool(
                bytes(registers)[decimctl.protocol.CPA_HX_V2_GRATICULE_SAFE_TITLE_OFFSET]
                & decimctl.protocol.CPA_HX_V2_GRATICULE_SAFE_TITLE_MASK
            ),
            "centre_cross_enabled": bool(
                bytes(registers)[decimctl.protocol.CPA_HX_V2_GRATICULE_CENTRE_CROSS_OFFSET]
                & decimctl.protocol.CPA_HX_V2_GRATICULE_CENTRE_CROSS_MASK
            ),
            "safe_action_color_code": (
                (bytes(registers)[decimctl.protocol.CPA_HX_V2_GRATICULE_SAFE_ACTION_OFFSET]
                 & decimctl.protocol.CPA_HX_V2_GRATICULE_COLOR_MASK) >> 1
                ) - decimctl.protocol.CPA_HX_V2_GRATICULE_COLOR_CODE_BASE,
            "safe_action_color_options": list(decimctl.protocol.CPA_HX_V2_GRATICULE_COLORS),
            "safe_title_color_code": (
                (bytes(registers)[decimctl.protocol.CPA_HX_V2_GRATICULE_SAFE_TITLE_OFFSET]
                 & decimctl.protocol.CPA_HX_V2_GRATICULE_COLOR_MASK) >> 1
                ) - decimctl.protocol.CPA_HX_V2_GRATICULE_COLOR_CODE_BASE,
            "safe_title_color_options": list(decimctl.protocol.CPA_HX_V2_GRATICULE_COLORS),
            "centre_cross_color_code": (
                (bytes(registers)[decimctl.protocol.CPA_HX_V2_GRATICULE_CENTRE_CROSS_OFFSET]
                 & decimctl.protocol.CPA_HX_V2_GRATICULE_COLOR_MASK) >> 1
                ) - decimctl.protocol.CPA_HX_V2_GRATICULE_COLOR_CODE_BASE,
            "centre_cross_color_options": list(decimctl.protocol.CPA_HX_V2_GRATICULE_COLORS),
            "outside_safe_action_color_code": (
                decimctl.protocol.CPA_HX_V2_GRATICULE_OUTSIDE_SAFE_ACTION_RAW_TO_MENU.get(
                    (bytes(registers)[decimctl.protocol.CPA_HX_V2_GRATICULE_OUTSIDE_SAFE_ACTION_COLOR_OFFSET]
                     & decimctl.protocol.CPA_HX_V2_GRATICULE_OUTSIDE_SAFE_ACTION_COLOR_MASK)
                    >> decimctl.protocol.CPA_HX_V2_GRATICULE_OUTSIDE_SAFE_ACTION_COLOR_SHIFT,
                    255,
                )
            ),
            "outside_safe_action_color_options": list(decimctl.protocol.CPA_HX_V2_GRATICULE_COLORS),
            "safe_action_vertical_start_percent": (
                bytes(registers)[decimctl.protocol.CPA_HX_V2_GRATICULE_SA_VERT_START_OFFSET] / 2
            ),
            "safe_action_horizontal_start_percent": (
                bytes(registers)[decimctl.protocol.CPA_HX_V2_GRATICULE_SA_HORZ_START_OFFSET] / 2
            ),
            "safe_action_horizontal_end_percent": (
                bytes(registers)[decimctl.protocol.CPA_HX_V2_GRATICULE_SA_HORZ_END_OFFSET] / 2
            ),
            "safe_action_vertical_end_percent": (
                bytes(registers)[decimctl.protocol.CPA_HX_V2_GRATICULE_SA_VERT_END_OFFSET] / 2
            ),
            "safe_title_horizontal_start_percent": (
                bytes(registers)[decimctl.protocol.CPA_HX_V2_GRATICULE_ST_HORZ_START_OFFSET] / 2
            ),
            "safe_title_horizontal_end_percent": (
                bytes(registers)[decimctl.protocol.CPA_HX_V2_GRATICULE_ST_HORZ_END_OFFSET] / 2
            ),
            "safe_title_vertical_start_percent": (
                bytes(registers)[decimctl.protocol.CPA_HX_V2_GRATICULE_ST_VERT_START_OFFSET] / 2
            ),
            "safe_title_vertical_end_percent": (
                bytes(registers)[decimctl.protocol.CPA_HX_V2_GRATICULE_ST_VERT_END_OFFSET] / 2
            ),
        },
        "audio_meters": {
            "groups_enabled": [bool(getattr(registers, f"AM{n}_EN")) for n in range(1, 5)],
            "scale_enabled": bool(registers.Scale_EN),
            "style_code": int(registers.AM_Style),
            "style_options": list(decimctl.protocol.CPA_HX_V2_AM_STYLES),
            "combination_code": int(registers.AM_Combination),
            "combination_options": list(decimctl.protocol.CPA_HX_V2_AM_COMBINATIONS),
            "transparency_code": int(registers.AM_Transparency),
            "transparency_options_by_code": list(decimctl.protocol.CPA_HX_V2_AM_TRANSPARENCY),
            "bar_scale_code": int(registers.AM_BarScale),
            "bar_scale_options": list(decimctl.protocol.CPA_HX_V2_AM_BAR_SCALES),
            "bar_ballistics_code": int(registers.AM_BarBallistics),
            "float_ballistics_code": int(registers.AM_FloatBallistics),
            "ballistics_options": list(decimctl.protocol.CPA_HX_V2_AM_BALLISTICS),
            "reference_level_code": int(registers.AM_ReferenceLevel),
            "reference_level_options": list(decimctl.protocol.CPA_HX_V2_AM_REFERENCE_LEVELS),
            "yellow_start_dbfs": -int(registers.AM_YellowStart) / 2,
            "green_start_dbfs": -int(registers.AM_GreenStart) / 2,
            "bar_thickness": (int(registers.AM_BarThickness) + 1) * 2,
            "margin_percent": int(registers.AM_Margin) / 2,
        },
    }


def lx_configuration(registers, snapshot=None):
    """Return the MD-LX output mode when the decoder supports it."""
    return {"output_mode": (snapshot or {}).get("output_mode", getattr(registers, "OutputMode", None))}


def read_device(serial, model):
    with decimctl.Device(serial=serial) as device:
        registers = device.registers
        if decoded(device.serial) != serial:
            raise RuntimeError("opened USB device does not match requested serial")
        if bytes(registers.magic) != b"GW":
            raise RuntimeError("unexpected register signature")
        snapshot = (decimctl.status_snapshot(device, registers)
                    if hasattr(decimctl, "status_snapshot") else None)
        observed_at = utc_now()
        custom_name = getattr(device, "custom_name", None)
        return {
            "serial": serial,
            "model": (snapshot or {}).get("model", decoded(device.desc) or model),
            # Older released decimctl versions do not expose the USB EEPROM
            # custom name; keep status compatible while newer versions do.
            "custom_name": decoded(custom_name) if custom_name else "",
            "firmware": (snapshot or {}).get("firmware_version", f"{registers.version_major}.{registers.version_minor}"),
            "register_version": f"{registers.version_major}.{registers.version_minor}",
            "online": True,
            "observed_at": observed_at,
            "last_seen_at": observed_at,
            "inputs": {
                "sdi": input_status(registers, 1, (snapshot or {}).get("inputs", {}).get("1")),
                "hdmi": input_status(registers, 2, (snapshot or {}).get("inputs", {}).get("2")),
            },
            "configuration": (hx_configuration(registers, snapshot) if model == "MD-HX"
                              else lx_configuration(registers, snapshot) if model == "MD-LX"
                              else None),
            "error": None,
        }


def poll(known):
    sampled_at = utc_now()
    try:
        discovered = decimctl.list_devices()
    except Exception as exc:
        return {
            "sampled_at": sampled_at,
            "discovery_error": f"{type(exc).__name__}: {exc}",
            "devices": [dict(device, online=False, error="USB discovery failed") for device in known.values()],
        }

    current = {}
    for _manufacturer, model_bytes, serial_bytes in discovered:
        serial = decoded(serial_bytes)
        model = decoded(model_bytes)
        if model not in {"MD-HX", "MD-LX"}:
            continue
        try:
            current[serial] = read_device(serial, model)
        except Exception as exc:
            previous = known.get(serial, {"serial": serial, "model": model, "last_seen_at": None, "inputs": None, "firmware": None, "register_version": None})
            current[serial] = dict(previous, online=False, error=f"{type(exc).__name__}: {exc}")

    for serial, previous in known.items():
        if serial not in current:
            current[serial] = dict(previous, online=False, error="USB device not found")

    return {"sampled_at": sampled_at, "discovery_error": None, "devices": [current[key] for key in sorted(current)]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="print one JSON snapshot and exit")
    parser.add_argument("--interval", type=float, default=2.0, help="poll interval in seconds (default: 2)")
    args = parser.parse_args(argv)
    if args.interval <= 0:
        parser.error("--interval must be positive")
    apply_decimctl_04_fixes()
    known = {}
    try:
        while True:
            snapshot = poll(known)
            print(json.dumps(snapshot, separators=(",", ":")), flush=True)
            known = {device["serial"]: device for device in snapshot["devices"]}
            if args.once:
                return 0 if snapshot["discovery_error"] is None and snapshot["devices"] and all(d["online"] for d in snapshot["devices"]) else 1
            time.sleep(args.interval)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
