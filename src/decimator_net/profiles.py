"""Export current mapped device settings as portable decimator-net profiles."""

import decimctl

from .control import LX_OUTPUT_MODES


SOURCE_CODES = {"sdi_input": 0, "hdmi_input": 1, "scaler": 2}
SCALER_REFERENCE_CODES = {"source": 0, "free_run": 1, "sdi_input": 2, "hdmi_input": 3}
OVERLAY_TARGET_CODES = {"sdi_input": 0, "hdmi_input": 1, "scaler": 2, "none": 3}


def _code(options, value, label):
    try:
        return list(options).index(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"cannot export unmapped {label} value: {value!r}") from exc


def _mapping_code(options, value, label):
    try:
        return options[value]
    except (KeyError, TypeError) as exc:
        raise ValueError(f"cannot export unmapped {label} value: {value!r}") from exc


def _step(steps, path, payload):
    steps.append({"control": path, "payload": payload})


def export_profile(device):
    """Build a profile from exposed decoded fields, never from raw registers."""
    model = device.get("model")
    configuration = device.get("configuration") or {}
    serial = device.get("serial")
    multiviewer = device.get("family") == "multiviewer"
    if model not in {"MD-HX", "MD-LX"} and not (multiviewer and isinstance(model, str) and model):
        raise ValueError("only MD-HX, MD-LX and multiviewer profiles are supported")

    profile = {
        "format": "decimator-net-profile",
        "version": 1,
        "model": model,
        "name": f"{model} {serial} configuration",
        "steps": [],
        "warnings": [],
    }
    steps = profile["steps"]
    warnings = profile["warnings"]

    def add(path, payload):
        _step(steps, path, payload)

    if multiviewer:
        for path, key in (("/api/mv/num-windows", "num_windows_code"), ("/api/mv/layout", "mv_layout_code")):
            code = configuration.get(key)
            if type(code) is not int:
                raise ValueError(f"cannot export unmapped multiviewer {key} value: {code!r}")
            add(path, {"code": code})
        sources = configuration.get("window_sources")
        if not isinstance(sources, list) or any(type(code) is not int for code in sources):
            raise ValueError(f"cannot export unmapped multiviewer window_sources value: {sources!r}")
        for window, code in enumerate(sources, start=1):
            add("/api/mv/window-source", {"window": window, "code": code})
        return profile

    if model == "MD-LX":
        add("/api/lx/output-mode", {"mode": _code(LX_OUTPUT_MODES, configuration.get("output_mode"), "MD-LX output mode")})
        return profile

    for key in ("sdi_output_source", "hdmi_output_source", "scaler_source"):
        add(f"/api/hx/{key.replace('_', '-')}", {"source": _mapping_code(SOURCE_CODES, configuration.get(key), key)})
    output_types = [value.name for value in decimctl.protocol.HO_Type]
    add("/api/hx/hdmi-output-type", {"code": _code(output_types, configuration.get("hdmi_output_type"), "HDMI output type")})
    add("/api/hx/scaler-reference", {"reference": _mapping_code(SCALER_REFERENCE_CODES, configuration.get("scaler_reference"), "scaler reference")})
    formats = configuration.get("scaler_output_format_options", [])
    add("/api/hx/scaler-output-format", {"code": _code(formats, configuration.get("scaler_output_format"), "scaler output format")})
    add("/api/hx/overlay-target", {"target": _mapping_code(OVERLAY_TARGET_CODES, configuration.get("overlay_target"), "overlay target")})

    for key, path, payload_key in (
        ("output_3g_b", "/api/hx/output-3g-b", "level"),
        ("loop_enable", "/api/hx/output-1-loop", "enabled"),
        ("psf_in_enable", "/api/hx/1080i-as-psf", "enabled"),
        ("tpg_enabled", "/api/hx/tpg-enabled", "enabled"),
        ("auto_save", "/api/hx/auto-save", "enabled"),
        ("horizontal_flip", "/api/hx/horizontal-flip", "enabled"),
        ("vertical_flip", "/api/hx/vertical-flip", "enabled"),
    ):
        add(path, {payload_key: int(bool(configuration[key]))})
    add("/api/hx/tpg-pattern", {"code": configuration["tpg_pattern_code"]})
    add("/api/hx/lcd-off-time", {"code": _code([value.name for value in decimctl.protocol.Time], configuration["lcd_off_time"], "LCD off time")})
    add("/api/hx/return-to-status-time", {"code": configuration["return_to_status_time_code"]})
    add("/api/hx/horizontal-filter", {"code": _code(configuration["horizontal_filter_options"], configuration["horizontal_filter"], "horizontal filter")})
    add("/api/hx/motion-detect-level", {"level": configuration["motion_detect_level"]})

    for endpoint, code_key in (
        ("aspect-sd-in", "sd_in_aspect_code"),
        ("aspect-sd-out", "sd_out_aspect_code"),
        ("aspect-image-in", "in_image_aspect_code"),
        ("aspect-image-out", "out_image_aspect_code"),
    ):
        add(f"/api/hx/{endpoint}", {"code": configuration[code_key]})

    for menu, enabled_key, color_key, geometry in (
        ("safe-action", "safe_action_enabled", "safe_action_color_code", (
            ("sa-vert-start", "safe_action_vertical_start_percent"),
            ("sa-horz-start", "safe_action_horizontal_start_percent"),
            ("sa-horz-end", "safe_action_horizontal_end_percent"),
            ("sa-vert-end", "safe_action_vertical_end_percent"),
        )),
        ("safe-title", "safe_title_enabled", "safe_title_color_code", (
            ("st-horz-start", "safe_title_horizontal_start_percent"),
            ("st-horz-end", "safe_title_horizontal_end_percent"),
            ("st-vert-start", "safe_title_vertical_start_percent"),
            ("st-vert-end", "safe_title_vertical_end_percent"),
        )),
        ("centre-cross", "centre_cross_enabled", "centre_cross_color_code", ()),
    ):
        graticules = configuration["graticules"]
        add(f"/api/hx/graticules/{menu}", {"enabled": int(bool(graticules[enabled_key]))})
        add(f"/api/hx/graticules/{menu}-color", {"code": graticules[color_key]})
        for geometry_name, value_key in geometry:
            add(f"/api/hx/graticules/{geometry_name}", {"value": graticules[value_key]})
    graticules = configuration["graticules"]
    add("/api/hx/graticules/outside-safe-action-color", {"code": graticules["outside_safe_action_color_code"]})

    meters = configuration["audio_meters"]
    for index, enabled in enumerate(meters["groups_enabled"], start=1):
        add("/api/hx/audio-meters", {"field": f"group_{index}", "value": int(bool(enabled))})
    meter_fields = (
        ("style", "style_code"), ("combination", "combination_code"),
        ("transparency", "transparency_code"), ("scale", "scale_enabled"),
        ("bar_scale", "bar_scale_code"), ("bar_ballistics", "bar_ballistics_code"),
        ("float_ballistics", "float_ballistics_code"), ("reference_level", "reference_level_code"),
        ("yellow_start_dbfs", "yellow_start_dbfs"), ("green_start_dbfs", "green_start_dbfs"),
        ("bar_thickness", "bar_thickness"), ("margin_percent", "margin_percent"),
    )
    for field, key in meter_fields:
        value = meters[key]
        if field == "scale": value = int(bool(value))
        add("/api/hx/audio-meters", {"field": field, "value": value})

    test_audio_options = configuration["test_audio_options"]
    for output in ("sdi", "hdmi"):
        add("/api/hx/test-audio", {"output": output, "code": _code(test_audio_options, configuration[f"{output}_test_audio"], f"{output.upper()} test audio")})
    audio_pair_options = configuration["audio_pair_options"]
    for output, pairs in configuration["audio_pairs"].items():
        for pair, value in enumerate(pairs, start=1):
            add("/api/hx/audio-pair", {"output": output, "pair": pair, "code": _code(audio_pair_options, value, f"{output.upper()} audio pair {pair}")})

    for path, code_key, raw_key, options_key in (
        ("umd-foreground", "umd_foreground_code", None, "umd_foreground_options"),
        ("umd-background", "umd_background_option_code", "umd_background_code", "umd_background_options"),
        ("input-format-overlay", "input_format_overlay_code", None, "input_format_overlay_options"),
        ("input-format-foreground", "input_format_foreground_code", None, "input_format_foreground_options"),
        ("input-format-background", "input_format_background_option_code", "input_format_background_code", "input_format_background_options"),
        ("no-signal-foreground", "no_signal_foreground_code", None, "no_signal_color_options"),
        ("no-signal-background", "no_signal_background_code", None, "no_signal_color_options"),
    ):
        if code_key in configuration:
            code = configuration[code_key]
        elif raw_key and raw_key in configuration:
            code = decimctl.protocol.CPA_HX_V2_UMD_BACKGROUND_RAW_TO_MENU.get(
                configuration[raw_key])
            if code is None:
                raise ValueError(f"unsupported raw palette value for {path}")
        else:
            continue
        if type(code) is not int or code not in range(len(configuration.get(options_key, []))):
            raise ValueError(f"unsupported menu choice for {path}")
        add(f"/api/hx/{path}", {"code": code})
    add("/api/hx/umd-enabled", {"enabled": int(bool(configuration["umd_enabled"]))})
    text = configuration.get("umd_text")
    if isinstance(text, str) and len(text) <= 16 and all(" " <= character <= "~" for character in text):
        add("/api/hx/umd-text", {"text": text})
    else:
        warnings.append("umd_text was omitted because it contains a byte outside the verified printable-ASCII setter repertoire")

    return profile
