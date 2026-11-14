import unittest

import decimctl

from decimator_net.cli import hx_configuration


class HXAudioMeterDecodeTests(unittest.TestCase):
    def test_audio_meter_bits_do_not_change_graticule_flags(self):
        raw = bytearray(0x200)
        raw[0x60] = 0x05  # Group 1 and Group 3 enabled.
        raw[0x61] = 0x80 | 0x40 | 0x08 | 0x05  # Scale, transparency, combination, style.
        registers = decimctl.protocol.CPA_HX_V2_Registers.from_buffer_copy(raw)

        configuration = hx_configuration(registers)

        meters = configuration["audio_meters"]
        self.assertEqual(meters["groups_enabled"], [True, False, True, False])
        self.assertTrue(meters["scale_enabled"])
        self.assertEqual(meters["style_code"], 5)
        self.assertEqual(meters["combination_code"], 1)
        self.assertEqual(meters["transparency_code"], 2)
        self.assertEqual(meters["transparency_options_by_code"][2], "25%")
        self.assertEqual(meters["bar_scale_options"][0], "AES/EBU")
        self.assertEqual(meters["bar_thickness"], 2)
        self.assertEqual(meters["margin_percent"], 0)
        self.assertFalse(configuration["graticules"]["safe_action_enabled"])
        self.assertFalse(configuration["graticules"]["safe_title_enabled"])
        self.assertFalse(configuration["graticules"]["centre_cross_enabled"])


if __name__ == "__main__":
    unittest.main()
