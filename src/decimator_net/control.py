"""Small, verified USB write surface for the web panel."""

import decimctl

from .cli import (MV_LAYOUT_MASK, MV_NUM_WINDOWS_MASK, MV_WINDOW_SOURCE_MASK,
                  decoded, multiview_device_type, mv_window_count, read_device)


def _write_mv_register(serial, write):
    """Open the selected multiviewer, apply one register write, and return a fresh read."""
    if type(serial) is not str or multiview_device_type(serial) is None:
        raise ValueError("selected serial is not a Decimator multiviewer")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if serial not in discovered:
        raise ValueError("selected serial is not a connected Decimator multiviewer")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != discovered[serial]:
            raise RuntimeError("opened USB device does not match selected multiviewer")
        registers = device.VFA
        if bytes(registers.magic) != b"GW":
            raise RuntimeError("unexpected register signature")
        write(registers)
    return read_device(serial, discovered[serial])


def _set_mv_code(serial, code, register, mask, label, readback_key):
    """Write one masked multiviewer register field and verify a fresh readback."""
    if type(code) is not int or not 0 <= code <= mask:
        raise ValueError(f"multiviewer {label} code must be between 0 and {mask}")

    def write(registers):
        # Assigning a register field writes that byte; keep the bits outside the mask.
        setattr(registers, register, (int(getattr(registers, register)) & ~mask & 0xFF) | code)

    result = _write_mv_register(serial, write)
    if result["configuration"][readback_key] != code:
        raise RuntimeError(f"multiviewer did not retain the requested {label} code")
    return result


def set_mv_window_source(serial, window, code):
    """Set the source code of one multiviewer window (VS1..VS16 from register 0x38)."""
    if type(serial) is not str or multiview_device_type(serial) is None:
        raise ValueError("selected serial is not a Decimator multiviewer")
    # The number of windows a variant has comes from decimctl's device types.
    windows = mv_window_count(multiview_device_type(serial))
    if type(window) is not int or not 1 <= window <= windows:
        raise ValueError(f"multiviewer window must be between 1 and {windows}")
    if type(code) is not int or not 0 <= code <= MV_WINDOW_SOURCE_MASK:
        raise ValueError(f"multiviewer window source code must be between 0 and {MV_WINDOW_SOURCE_MASK}")

    def write(registers):
        # Two windows share each byte; the field assignment keeps the other window's bits.
        setattr(registers, f"VS{window}", code)

    result = _write_mv_register(serial, write)
    if result["configuration"]["window_sources"][window - 1] != code:
        raise RuntimeError("multiviewer did not retain the requested window source code")
    return result


def set_mv_num_windows(serial, code):
    """Set the multiviewer NumWindows code (register 0x35, low four bits)."""
    return _set_mv_code(serial, code, "NumWindows", MV_NUM_WINDOWS_MASK, "window count", "num_windows_code")


def set_mv_layout(serial, code):
    """Set the multiviewer MVLayout code (register 0x36, low five bits)."""
    return _set_mv_code(serial, code, "MVLayout", MV_LAYOUT_MASK, "layout", "mv_layout_code")


LX_OUTPUT_MODES = (
    "Auto Select",
    "SDI to HDMI / HDMI to SDI",
    "SDI to HDMI and SDI",
    "HDMI to HDMI and SDI",
)


def set_lx_output_mode(serial, mode):
    """Write MD-LX register 0x37 low bits, preserving the other bits."""
    if type(mode) is not int or mode not in range(len(LX_OUTPUT_MODES)):
        raise ValueError("invalid MD-LX output mode")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-LX":
        raise ValueError("selected serial is not a connected MD-LX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-LX":
            raise RuntimeError("opened USB device does not match selected MD-LX")
        device.set_lx_output_mode(mode)
    result = read_device(serial, "MD-LX")
    if result["configuration"]["output_mode"] != LX_OUTPUT_MODES[mode]:
        raise RuntimeError("MD-LX did not retain the requested output mode")
    return result


HX_OUTPUT_SOURCES = ("sdi_input", "hdmi_input", "scaler")
HX_SCALER_REFERENCES = ("source", "free_run", "sdi_input", "hdmi_input")
HX_OVERLAY_TARGETS = ("sdi_input", "hdmi_input", "scaler", "none")
HX_LCD_OFF_TIMES = ("5 seconds", "15 seconds", "30 seconds", "1 minute", "5 minutes", "10 minutes", "30 minutes", "NEVER")
HX_RETURN_TO_STATUS_TIMES = HX_LCD_OFF_TIMES
HX_HORIZONTAL_FILTERS = ("auto", "none", "low", "medium", "high")


def set_hx_horizontal_filter(serial, code):
    if type(code) is not int or code not in range(len(HX_HORIZONTAL_FILTERS)):
        raise ValueError("invalid MD-HX horizontal filter setting")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_horizontal_filter(code)
    result = read_device(serial, "MD-HX")
    if result["configuration"]["horizontal_filter"] != HX_HORIZONTAL_FILTERS[code]:
        raise RuntimeError("MD-HX did not retain the requested horizontal filter setting")
    return result


def set_hx_motion_detect_level(serial, level):
    if type(level) is not int or level not in range(1024):
        raise ValueError("MD-HX motion detect level must be between 0 and 1023")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_motion_detect_level(level)
    result = read_device(serial, "MD-HX")
    if result["configuration"]["motion_detect_level"] != level:
        raise RuntimeError("MD-HX did not retain the requested motion detect level")
    return result


def set_hx_auto_save(serial, enabled):
    if type(enabled) is not int or enabled not in (0, 1):
        raise ValueError("invalid MD-HX Auto Save setting")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_auto_save(enabled)
    result=read_device(serial,"MD-HX")
    if result["configuration"]["auto_save"] != bool(enabled):
        raise RuntimeError("MD-HX did not retain the requested Auto Save setting")
    return result


def set_hx_lcd_off_time(serial, code):
    if type(code) is not int or code not in range(len(HX_LCD_OFF_TIMES)):
        raise ValueError("invalid MD-HX LCD off time")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_lcd_off_time(code)
    result=read_device(serial,"MD-HX")
    if result["configuration"]["lcd_off_time"] != decimctl.protocol.Time(code).name:
        raise RuntimeError("MD-HX did not retain the requested LCD off time")
    return result


def set_hx_return_to_status_time(serial, code):
    if type(code) is not int or code not in range(len(HX_RETURN_TO_STATUS_TIMES)):
        raise ValueError("invalid MD-HX Back to Status time")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_return_to_status_time(code)
    result = read_device(serial, "MD-HX")
    if result["configuration"]["return_to_status_time_code"] != code:
        raise RuntimeError("MD-HX did not retain the requested Back to Status time")
    return result


def set_hx_sd_input_aspect(serial, code):
    options = decimctl.protocol.CPA_HX_V2_SD_IN_ASPECTS
    if type(code) is not int or code not in range(len(options)):
        raise ValueError("invalid MD-HX SD IN ASPECT value")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_sd_input_aspect(code)
    result = read_device(serial, "MD-HX")
    if result["configuration"]["sd_in_aspect_code"] != code:
        raise RuntimeError("MD-HX did not retain the requested SD IN ASPECT value")
    return result


def set_hx_sd_output_aspect(serial, code):
    options = decimctl.protocol.CPA_HX_V2_SD_OUT_ASPECTS
    if type(code) is not int or code not in range(len(options)):
        raise ValueError("invalid MD-HX SD OUT ASPECT value")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_sd_output_aspect(code)
    result = read_device(serial, "MD-HX")
    if result["configuration"]["sd_out_aspect_code"] != code:
        raise RuntimeError("MD-HX did not retain the requested SD OUT ASPECT value")
    return result


def set_hx_input_image_aspect(serial, code):
    options = decimctl.protocol.CPA_HX_V2_IN_IMAGE_ASPECTS
    if type(code) is not int or code not in range(len(options)):
        raise ValueError("invalid MD-HX IN IMAGE ASPECT value")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_input_image_aspect(code)
    result = read_device(serial, "MD-HX")
    if result["configuration"]["in_image_aspect_code"] != code:
        raise RuntimeError("MD-HX did not retain the requested IN IMAGE ASPECT value")
    return result


def set_hx_output_image_aspect(serial, code):
    options = decimctl.protocol.CPA_HX_V2_OUT_IMAGE_ASPECTS
    if type(code) is not int or code not in range(len(options)):
        raise ValueError("invalid MD-HX OUT IMAGE ASPECT value")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_output_image_aspect(code)
    result = read_device(serial, "MD-HX")
    if result["configuration"]["out_image_aspect_code"] != code:
        raise RuntimeError("MD-HX did not retain the requested OUT IMAGE ASPECT value")
    return result


def set_hx_safe_action_graticule(serial, enabled):
    if type(enabled) is not int or enabled not in (0, 1):
        raise ValueError("invalid MD-HX Safe Action graticule value")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_safe_action_graticule(enabled)
    result = read_device(serial, "MD-HX")
    if result["configuration"]["graticules"]["safe_action_enabled"] != bool(enabled):
        raise RuntimeError("MD-HX did not retain the requested Safe Action setting")
    return result


def set_hx_graticule_16_9_lb_on_4_3(serial, _unused=None):
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_graticule_16_9_lb_on_4_3()
    result = read_device(serial, "MD-HX")
    graticules = result["configuration"]["graticules"]
    expected = {
        "safe_action_horizontal_start_percent": 17.5,
        "safe_action_horizontal_end_percent": 82.5,
        "safe_title_horizontal_start_percent": 22.5,
        "safe_title_horizontal_end_percent": 77.5,
    }
    if any(graticules.get(field) != value for field, value in expected.items()):
        raise RuntimeError("MD-HX did not retain the 16:9 LB on 4:3 graticule preset")
    return result


def set_hx_graticule_4_3_pb_on_16_9(serial, _unused=None):
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_graticule_4_3_pb_on_16_9()
    result = read_device(serial, "MD-HX")
    graticules = result["configuration"]["graticules"]
    expected = {
        "safe_action_vertical_start_percent": 17.5,
        "safe_action_vertical_end_percent": 82.5,
        "safe_title_vertical_start_percent": 22.5,
        "safe_title_vertical_end_percent": 77.5,
    }
    if any(graticules.get(field) != value for field, value in expected.items()):
        raise RuntimeError("MD-HX did not retain the 4:3 PB on 16:9 graticule preset")
    return result


def set_hx_graticule_anamorphic(serial, _unused=None):
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_graticule_anamorphic()
    result = read_device(serial, "MD-HX")
    graticules = result["configuration"]["graticules"]
    expected = {
        "safe_action_horizontal_start_percent": 5.0,
        "safe_action_horizontal_end_percent": 95.0,
        "safe_action_vertical_start_percent": 5.0,
        "safe_action_vertical_end_percent": 95.0,
        "safe_title_horizontal_start_percent": 10.0,
        "safe_title_horizontal_end_percent": 90.0,
        "safe_title_vertical_start_percent": 10.0,
        "safe_title_vertical_end_percent": 90.0,
    }
    if any(graticules.get(field) != value for field, value in expected.items()):
        raise RuntimeError("MD-HX did not retain the Anamorphic graticule geometry")
    return result


def set_hx_safe_title_graticule(serial, enabled):
    if type(enabled) is not int or enabled not in (0, 1):
        raise ValueError("invalid MD-HX Safe Title graticule value")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_safe_title_graticule(enabled)
    result = read_device(serial, "MD-HX")
    if result["configuration"]["graticules"]["safe_title_enabled"] != bool(enabled):
        raise RuntimeError("MD-HX did not retain the requested Safe Title setting")
    return result


def set_hx_centre_cross_graticule(serial, enabled):
    if type(enabled) is not int or enabled not in (0, 1):
        raise ValueError("invalid MD-HX Centre Cross graticule value")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_centre_cross_graticule(enabled)
    result = read_device(serial, "MD-HX")
    if result["configuration"]["graticules"]["centre_cross_enabled"] != bool(enabled):
        raise RuntimeError("MD-HX did not retain the requested Centre Cross setting")
    return result


def set_hx_safe_action_graticule_color(serial, code):
    options = decimctl.protocol.CPA_HX_V2_GRATICULE_COLORS
    if type(code) is not int or code not in range(len(options)):
        raise ValueError("invalid MD-HX Safe Action graticule colour")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_safe_action_graticule_color(code)
    result = read_device(serial, "MD-HX")
    if result["configuration"]["graticules"]["safe_action_color_code"] != code:
        raise RuntimeError("MD-HX did not retain the requested Safe Action colour")
    return result


def set_hx_safe_title_graticule_color(serial, code):
    options = decimctl.protocol.CPA_HX_V2_GRATICULE_COLORS
    if type(code) is not int or code not in range(len(options)):
        raise ValueError("invalid MD-HX Safe Title graticule colour")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_safe_title_graticule_color(code)
    result = read_device(serial, "MD-HX")
    if result["configuration"]["graticules"]["safe_title_color_code"] != code:
        raise RuntimeError("MD-HX did not retain the requested Safe Title colour")
    return result


def set_hx_centre_cross_graticule_color(serial, code):
    options = decimctl.protocol.CPA_HX_V2_GRATICULE_COLORS
    if type(code) is not int or code not in range(len(options)):
        raise ValueError("invalid MD-HX Centre Cross graticule colour")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_centre_cross_graticule_color(code)
    result = read_device(serial, "MD-HX")
    if result["configuration"]["graticules"]["centre_cross_color_code"] != code:
        raise RuntimeError("MD-HX did not retain the requested Centre Cross colour")
    return result


def set_hx_outside_safe_action_graticule_color(serial, code):
    options = decimctl.protocol.CPA_HX_V2_GRATICULE_COLORS
    if type(code) is not int or code not in range(len(options)):
        raise ValueError("invalid MD-HX Outside Safe Action graticule colour")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_outside_safe_action_graticule_color(code)
    result = read_device(serial, "MD-HX")
    if result["configuration"]["graticules"]["outside_safe_action_color_code"] != code:
        raise RuntimeError("MD-HX did not retain the requested Outside Safe Action colour")
    return result


def set_hx_safe_action_vertical_start(serial, percent):
    """Set the mapped Safe Action vertical start and verify a fresh readback."""
    if type(percent) not in (int, float) or not 0 <= percent <= 100 or percent * 2 != int(percent * 2):
        raise ValueError("Safe Action vertical start must be a 0.5% step from 0 to 100")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_safe_action_vertical_start(percent)
    result = read_device(serial, "MD-HX")
    actual = result["configuration"]["graticules"]["safe_action_vertical_start_percent"]
    if actual != percent:
        raise RuntimeError("MD-HX did not retain the requested Safe Action vertical start")
    return result


def set_hx_safe_action_horizontal_start(serial, percent):
    """Set the mapped Safe Action horizontal start and verify a fresh readback."""
    if type(percent) not in (int, float) or not 0 <= percent <= 100 or percent * 2 != int(percent * 2):
        raise ValueError("Safe Action horizontal start must be a 0.5% step from 0 to 100")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_safe_action_horizontal_start(percent)
    result = read_device(serial, "MD-HX")
    actual = result["configuration"]["graticules"]["safe_action_horizontal_start_percent"]
    if actual != percent:
        raise RuntimeError("MD-HX did not retain the requested Safe Action horizontal start")
    return result


def set_hx_safe_action_horizontal_end(serial, percent):
    """Set the mapped Safe Action horizontal end and verify a fresh readback."""
    if type(percent) not in (int, float) or not 0 <= percent <= 100 or percent * 2 != int(percent * 2):
        raise ValueError("Safe Action horizontal end must be a 0.5% step from 0 to 100")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_safe_action_horizontal_end(percent)
    result = read_device(serial, "MD-HX")
    actual = result["configuration"]["graticules"]["safe_action_horizontal_end_percent"]
    if actual != percent:
        raise RuntimeError("MD-HX did not retain the requested Safe Action horizontal end")
    return result


def set_hx_safe_action_vertical_end(serial, percent):
    """Set the mapped Safe Action vertical end and verify a fresh readback."""
    if type(percent) not in (int, float) or not 0 <= percent <= 100 or percent * 2 != int(percent * 2):
        raise ValueError("Safe Action vertical end must be a 0.5% step from 0 to 100")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_safe_action_vertical_end(percent)
    result = read_device(serial, "MD-HX")
    actual = result["configuration"]["graticules"]["safe_action_vertical_end_percent"]
    if actual != percent:
        raise RuntimeError("MD-HX did not retain the requested Safe Action vertical end")
    return result


def set_hx_safe_title_horizontal_start(serial, percent):
    """Set the mapped Safe Title horizontal start and verify a fresh readback."""
    if type(percent) not in (int, float) or not 0 <= percent <= 100 or percent * 2 != int(percent * 2):
        raise ValueError("Safe Title horizontal start must be a 0.5% step from 0 to 100")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_safe_title_horizontal_start(percent)
    result = read_device(serial, "MD-HX")
    actual = result["configuration"]["graticules"]["safe_title_horizontal_start_percent"]
    if actual != percent:
        raise RuntimeError("MD-HX did not retain the requested Safe Title horizontal start")
    return result


def set_hx_safe_title_horizontal_end(serial, percent):
    """Set the mapped Safe Title horizontal end and verify a fresh readback."""
    if type(percent) not in (int, float) or not 0 <= percent <= 100 or percent * 2 != int(percent * 2):
        raise ValueError("Safe Title horizontal end must be a 0.5% step from 0 to 100")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_safe_title_horizontal_end(percent)
    result = read_device(serial, "MD-HX")
    actual = result["configuration"]["graticules"]["safe_title_horizontal_end_percent"]
    if actual != percent:
        raise RuntimeError("MD-HX did not retain the requested Safe Title horizontal end")
    return result


def set_hx_safe_title_vertical_start(serial, percent):
    """Set the mapped Safe Title vertical start and verify a fresh readback."""
    if type(percent) not in (int, float) or not 0 <= percent <= 100 or percent * 2 != int(percent * 2):
        raise ValueError("Safe Title vertical start must be a 0.5% step from 0 to 100")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_safe_title_vertical_start(percent)
    result = read_device(serial, "MD-HX")
    actual = result["configuration"]["graticules"]["safe_title_vertical_start_percent"]
    if actual != percent:
        raise RuntimeError("MD-HX did not retain the requested Safe Title vertical start")
    return result


def set_hx_safe_title_vertical_end(serial, percent):
    """Set the mapped Safe Title vertical end and verify a fresh readback."""
    if type(percent) not in (int, float) or not 0 <= percent <= 100 or percent * 2 != int(percent * 2):
        raise ValueError("Safe Title vertical end must be a 0.5% step from 0 to 100")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_safe_title_vertical_end(percent)
    result = read_device(serial, "MD-HX")
    actual = result["configuration"]["graticules"]["safe_title_vertical_end_percent"]
    if actual != percent:
        raise RuntimeError("MD-HX did not retain the requested Safe Title vertical end")
    return result


def set_hx_overlay_target(serial, target):
    """Apply HX overlay routing and verify a fresh register read."""
    if type(target) is not int or target not in range(len(HX_OVERLAY_TARGETS)):
        raise ValueError("invalid MD-HX overlay target")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_overlay_target(target)
    result = read_device(serial, "MD-HX")
    if result["configuration"]["overlay_target"] != HX_OVERLAY_TARGETS[target]:
        raise RuntimeError("MD-HX did not retain the requested overlay target")
    return result


HX_AUDIO_METER_FIELDS = {
    "style": ("set_hx_v2_audio_meter_style", "style_code"),
    "combination": ("set_hx_v2_audio_meter_combination", "combination_code"),
    "transparency": ("set_hx_v2_audio_meter_transparency", "transparency_code"),
    "scale": ("set_hx_v2_audio_meter_scale", "scale_enabled"),
    "bar_scale": ("set_hx_v2_audio_meter_bar_scale", "bar_scale_code"),
    "bar_ballistics": ("set_hx_v2_audio_meter_bar_ballistics", "bar_ballistics_code"),
    "float_ballistics": ("set_hx_v2_audio_meter_float_ballistics", "float_ballistics_code"),
    "reference_level": ("set_hx_v2_audio_meter_reference_level", "reference_level_code"),
    "yellow_start_dbfs": ("set_hx_v2_audio_meter_yellow_start", "yellow_start_dbfs"),
    "green_start_dbfs": ("set_hx_v2_audio_meter_green_start", "green_start_dbfs"),
    "bar_thickness": ("set_hx_v2_audio_meter_bar_thickness", "bar_thickness"),
    "margin_percent": ("set_hx_v2_audio_meter_margin", "margin_percent"),
}


def set_hx_audio_meter(serial, field, value):
    """Apply one MD-HX V2 Audio Meters setting and verify a fresh readback."""
    if type(field) is not str:
        raise ValueError("invalid MD-HX Audio Meters setting")
    if field not in HX_AUDIO_METER_FIELDS and field not in {f"group_{n}" for n in range(1, 5)}:
        raise ValueError("unknown MD-HX Audio Meters setting")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        if field.startswith("group_"):
            group = int(field[-1])
            device.set_hx_v2_audio_meter_group(group, value)
        else:
            method_name, _ = HX_AUDIO_METER_FIELDS[field]
            getattr(device, method_name)(value)
    result = read_device(serial, "MD-HX")
    meters = result["configuration"]["audio_meters"]
    if field.startswith("group_"):
        actual = meters["groups_enabled"][int(field[-1]) - 1]
        expected = bool(value)
    else:
        _, readback_key = HX_AUDIO_METER_FIELDS[field]
        actual = meters[readback_key]
        expected = bool(value) if field == "scale" else value
    if actual != expected:
        raise RuntimeError(f"MD-HX did not retain the requested Audio Meters {field} setting")
    return result


def set_hx_umd_enabled(serial, enabled):
    if type(enabled) is not int or enabled not in (0, 1):
        raise ValueError("invalid MD-HX UMD overlay setting")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_umd_enabled(enabled)
    result=read_device(serial,"MD-HX")
    if result["configuration"]["umd_enabled"] != bool(enabled):
        raise RuntimeError("MD-HX did not retain the requested UMD overlay setting")
    return result


def set_hx_umd_text(serial, text):
    if not isinstance(text, str) or len(text) > 16:
        raise ValueError("MD-HX UMD text must contain at most 16 characters")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_umd_text(text)
    result = read_device(serial, "MD-HX")
    if result["configuration"]["umd_text"] != text.rstrip(" "):
        raise RuntimeError("MD-HX did not retain the requested UMD text")
    return result


def _set_hx_umd_palette(serial, code, field, method_name, options, response_key, raw_codes=None):
    if type(code) is not int or code not in range(len(options)):
        raise ValueError("invalid MD-HX UMD palette code")
    expected_code = code if raw_codes is None else raw_codes[code]
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        getattr(device, method_name)(code)
    result = read_device(serial, "MD-HX")
    if result["configuration"][response_key] != expected_code:
        raise RuntimeError(f"MD-HX did not retain the requested {field} palette code")
    return result


def set_hx_umd_foreground(serial, code):
    return _set_hx_umd_palette(
        serial, code, "UMD foreground", "set_hx_v2_umd_foreground",
        decimctl.protocol.CPA_HX_V2_UMD_FOREGROUNDS, "umd_foreground_code")


def set_hx_umd_background(serial, code):
    return _set_hx_umd_palette(
        serial, code, "UMD background", "set_hx_v2_umd_background",
        decimctl.protocol.CPA_HX_V2_UMD_BACKGROUNDS, "umd_background_code",
        decimctl.protocol.CPA_HX_V2_UMD_BACKGROUND_MENU_TO_RAW)


def set_hx_no_signal_color(serial, field, code):
    """Set No Signal foreground/background colour and verify fresh readback."""
    if field not in ("foreground", "background"):
        raise ValueError("invalid MD-HX No Signal colour field")
    options = decimctl.protocol.CPA_HX_V2_NO_SIGNAL_COLORS
    if type(code) is not int or code not in range(len(options)):
        raise ValueError("invalid MD-HX No Signal colour code")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_no_signal_color(field, code)
    result = read_device(serial, "MD-HX")
    key = f"no_signal_{field}_code"
    if result["configuration"][key] != code:
        raise RuntimeError(f"MD-HX did not retain the requested No Signal {field} colour")
    return result


def set_hx_input_format_overlay(serial, code):
    options = decimctl.protocol.CPA_HX_V2_INPUT_FORMAT_OVERLAY_OPTIONS
    if type(code) is not int or code not in range(len(options)):
        raise ValueError("invalid MD-HX input-format overlay setting")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_input_format_overlay(code)
    result = read_device(serial, "MD-HX")
    if result["configuration"]["input_format_overlay_code"] != code:
        raise RuntimeError("MD-HX did not retain the requested input-format overlay setting")
    return result


def _set_hx_input_format_palette(serial, code, field, method_name, options, response_key, raw_codes=None):
    if type(code) is not int or code not in range(len(options)):
        raise ValueError("invalid MD-HX input-format palette code")
    expected_code = code if raw_codes is None else raw_codes[code]
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        getattr(device, method_name)(code)
    result = read_device(serial, "MD-HX")
    if result["configuration"][response_key] != expected_code:
        raise RuntimeError(f"MD-HX did not retain the requested input-format {field} code")
    return result


def set_hx_input_format_foreground(serial, code):
    return _set_hx_input_format_palette(
        serial, code, "foreground", "set_hx_v2_input_format_foreground",
        decimctl.protocol.CPA_HX_V2_UMD_FOREGROUNDS,
        "input_format_foreground_code")


def set_hx_input_format_background(serial, code):
    return _set_hx_input_format_palette(
        serial, code, "background", "set_hx_v2_input_format_background",
        decimctl.protocol.CPA_HX_V2_UMD_BACKGROUNDS,
        "input_format_background_code",
        decimctl.protocol.CPA_HX_V2_UMD_BACKGROUND_MENU_TO_RAW)


def set_hx_tpg_enabled(serial, enabled):
    """Set HX pattern generation and verify a fresh register read."""
    if type(enabled) is not int or enabled not in (0, 1):
        raise ValueError("invalid MD-HX test pattern setting")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_tpg_enabled(enabled)
    result = read_device(serial, "MD-HX")
    if result["configuration"]["tpg_enabled"] != bool(enabled):
        raise RuntimeError("MD-HX did not retain the requested test pattern setting")
    return result


def set_hx_tpg_pattern(serial, code):
    """Set an HX pattern code and verify a fresh register read."""
    patterns = decimctl.protocol.CPA_HX_V2_TPG_PATTERNS
    if type(code) is not int or code not in range(len(patterns)):
        raise ValueError("invalid MD-HX test pattern code")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_tpg_pattern(code)
    result = read_device(serial, "MD-HX")
    if result["configuration"]["tpg_pattern_code"] != code:
        raise RuntimeError("MD-HX did not retain the requested test pattern code")
    return result


def set_hx_test_audio(serial, output, code):
    """Apply HX test audio and verify its register-backed label."""
    if output not in ("sdi", "hdmi"):
        raise ValueError("invalid MD-HX test audio output")
    choices = decimctl.protocol.CPA_HX_V2_TEST_AUDIO
    if type(code) is not int or code not in range(len(choices)):
        raise ValueError("invalid MD-HX test audio code")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_test_audio(output, code)
    result = read_device(serial, "MD-HX")
    key = f"{output}_test_audio"
    if result["configuration"][key] != choices[code]:
        raise RuntimeError("MD-HX did not retain the requested test audio setting")
    return result


def set_hx_audio_pair(serial, output, pair, code):
    """Route one documented MD-HX V2 HDMI or SDI audio pair and verify readback."""
    if output not in ("hdmi", "sdi"):
        raise ValueError("invalid MD-HX audio-pair output")
    pair_count = 4 if output == "hdmi" else 8
    if type(pair) is not int or pair not in range(1, pair_count + 1):
        raise ValueError("invalid MD-HX audio-pair number")
    if type(code) is not int or code not in range(len(decimctl.protocol.AudioPair)):
        raise ValueError("invalid MD-HX audio-pair source")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_audio_pair(output, pair, code)
    result = read_device(serial, "MD-HX")
    expected = decimctl.protocol.AudioPair(code).name
    actual = result["configuration"]["audio_pairs"][output][pair - 1]
    if actual != expected:
        raise RuntimeError("MD-HX did not retain the requested audio-pair source")
    return result


def set_hx_sdi_output_source(serial, source):
    """Apply the MD-HX V2 SDI route and confirm its readback."""
    if type(source) is not int or source not in range(len(HX_OUTPUT_SOURCES)):
        raise ValueError("invalid MD-HX SDI output source")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_sdi_output_source(source)
    result = read_device(serial, "MD-HX")
    if result["configuration"]["sdi_output_source"] != HX_OUTPUT_SOURCES[source]:
        raise RuntimeError("MD-HX did not retain the requested SDI output source")
    return result


def set_hx_output_3g_b(serial, level):
    """Apply the MD-HX V2 3G-SDI A/B setting and confirm readback."""
    if type(level) is not int or level not in (0, 1):
        raise ValueError("invalid MD-HX 3G-SDI output level")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_output_3g_b(level)
    result = read_device(serial, "MD-HX")
    if result["configuration"]["output_3g_b"] != bool(level):
        raise RuntimeError("MD-HX did not retain the requested 3G-SDI output level")
    return result


def set_hx_output_1_loop(serial, enabled):
    """Apply MD-HX V2 Output 1 loop setting and confirm readback."""
    if type(enabled) is not int or enabled not in (0, 1):
        raise ValueError("invalid MD-HX Output 1 loop setting")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_output_1_loop(enabled)
    result = read_device(serial, "MD-HX")
    if result["configuration"]["loop_enable"] != bool(enabled):
        raise RuntimeError("MD-HX did not retain the requested Output 1 loop setting")
    return result


def set_hx_hdmi_output_type(serial, code):
    """Apply an MD-HX V2 HDMI output type and confirm readback."""
    if type(code) is not int or code not in range(7):
        raise ValueError("invalid MD-HX HDMI output type")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_hdmi_output_type(code)
    result = read_device(serial, "MD-HX")
    if result["configuration"]["hdmi_output_type"] != decimctl.protocol.HO_Type(code).name:
        raise RuntimeError("MD-HX did not retain the requested HDMI output type")
    return result


def set_hx_1080i_as_psf(serial, enabled):
    """Apply the MD-HX V2 1080i/PSF setting and confirm readback."""
    if type(enabled) is not int or enabled not in (0, 1):
        raise ValueError("invalid MD-HX 1080i/PSF setting")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_1080i_as_psf(enabled)
    result = read_device(serial, "MD-HX")
    if result["configuration"]["psf_in_enable"] != bool(enabled):
        raise RuntimeError("MD-HX did not retain the requested 1080i/PSF setting")
    return result


def set_hx_flip(serial, axis, enabled):
    """Apply an MD-HX V2 image flip and confirm readback."""
    if axis not in ("horizontal", "vertical"):
        raise ValueError("invalid MD-HX image flip axis")
    if type(enabled) is not int or enabled not in (0, 1):
        raise ValueError("invalid MD-HX image flip setting")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_flip(axis, enabled)
    result = read_device(serial, "MD-HX")
    if result["configuration"][f"{axis}_flip"] != bool(enabled):
        raise RuntimeError("MD-HX did not retain the requested image flip")
    return result


def set_hx_scaler_reference(serial, reference):
    """Apply MD-HX V2 scaler reference and confirm its decoded readback."""
    if type(reference) is not int or reference not in range(len(HX_SCALER_REFERENCES)):
        raise ValueError("invalid MD-HX scaler reference")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_scaler_reference(reference)
    result = read_device(serial, "MD-HX")
    if result["configuration"]["scaler_reference"] != HX_SCALER_REFERENCES[reference]:
        raise RuntimeError("MD-HX did not retain the requested scaler reference")
    return result


def set_hx_hdmi_output_source(serial, source):
    """Apply the verified MD-HX V2 HDMI route and confirm its readback."""
    if type(source) is not int or source not in range(len(HX_OUTPUT_SOURCES)):
        raise ValueError("invalid MD-HX HDMI output source")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_hdmi_output_source(source)
    result = read_device(serial, "MD-HX")
    if result["configuration"]["hdmi_output_source"] != HX_OUTPUT_SOURCES[source]:
        raise RuntimeError("MD-HX did not retain the requested HDMI output source")
    return result


def set_hx_scaler_output_format(serial, code):
    """Apply an MD-HX V2 scaler format and confirm its readback."""
    formats = getattr(decimctl.protocol, "CPA_HX_V2_OUTPUT_FORMATS", ())
    if type(code) is not int or code not in range(len(formats)):
        raise ValueError("invalid MD-HX scaler output format")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_scaler_output_format(code)
    result = read_device(serial, "MD-HX")
    if result["configuration"]["scaler_output_format"] != formats[code]:
        raise RuntimeError("MD-HX did not retain the requested scaler output format")
    return result


def set_hx_scaler_source(serial, source):
    """Apply the MD-HX V2 scaler input selection and confirm readback."""
    if type(source) is not int or source not in (0, 1):
        raise ValueError("invalid MD-HX scaler source")
    discovered = {decoded(s): decoded(m) for _, m, s in decimctl.list_devices()}
    if discovered.get(serial) != "MD-HX":
        raise ValueError("selected serial is not a connected MD-HX")
    with decimctl.Device(serial=serial) as device:
        if decoded(device.serial) != serial or decoded(device.desc) != "MD-HX":
            raise RuntimeError("opened USB device does not match selected MD-HX")
        device.set_hx_v2_scaler_source(source)
    result = read_device(serial, "MD-HX")
    if result["configuration"]["scaler_source"] != HX_OUTPUT_SOURCES[source]:
        raise RuntimeError("MD-HX did not retain the requested scaler source")
    return result
