"""Temporary compatibility fixes for released decimctl versions."""

import decimctl


def apply_decimctl_04_fixes():
    """Recognize the observed CLD MD-HX V2 without changing an upstream mapping."""
    # decimctl 0.4 documents CLD as CPA_HX_V2 but omits the lookup entry.
    # Remove this shim once an upstream release includes the mapping.
    decimctl._SERIAL_PREFIX_TO_TYPE.setdefault(b"CLD", decimctl.DeviceType.CPA_HX_V2)
