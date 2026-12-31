from __future__ import annotations

import unittest

from uim_engine_v2.cinematic.geo_map_engine import resolve_geo_spec_from_text


class NaturalEarthCountryResolutionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.geo = {
            "features": [
                {
                    "properties": {
                        "ADMIN": "Cyprus",
                        "NAME": "Cyprus",
                        "NAME_LONG": "Republic of Cyprus",
                        "SOVEREIGNT": "Cyprus",
                    },
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[
                            [32.25, 34.55], [34.60, 34.55],
                            [34.60, 35.75], [32.25, 35.75],
                            [32.25, 34.55],
                        ]],
                    },
                }
            ]
        }

    def test_resolves_country_not_in_static_gazetteer(self) -> None:
        spec = resolve_geo_spec_from_text(
            "The Forgotten Island At The Heart of The Greek World",
            topic="Cyprus",
            geo_data=self.geo,
        )
        self.assertTrue(spec["resolved"])
        self.assertEqual(spec["countries"], ["Cyprus"])
        self.assertEqual(spec["resolution_method"], "natural_earth_country_name")
        self.assertGreater(spec["bbox"][0], 25.0)
        self.assertLess(spec["bbox"][2], 42.0)
        self.assertEqual(spec["pins"][0]["label"], "CYPRUS")

    def test_does_not_claim_resolution_for_unmatched_place(self) -> None:
        spec = resolve_geo_spec_from_text(
            "A mysterious island beyond the known world",
            topic="Imaginary Archipelago",
            geo_data=self.geo,
        )
        self.assertFalse(spec["resolved"])
        self.assertEqual(spec["countries"], [])
        self.assertEqual(spec["region_label"], "UNRESOLVED COORDINATES · GLOBAL CONTEXT")


if __name__ == "__main__":
    unittest.main()
