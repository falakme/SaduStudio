import unittest

from design import BASE_RULES, PRODUCTS, DesignError, starter, validate, worksheet


class DesignTests(unittest.TestCase):
    def test_all_products_preserve_supported_lettering(self):
        for product_key, product in PRODUCTS.items():
            for inscription in ("Amna-12", "آمنة", "آمنة Ali"):
                with self.subTest(product=product_key, inscription=inscription):
                    raw = starter(BASE_RULES, product_key)
                    raw["inscription"] = inscription
                    canonical = validate(raw, BASE_RULES)
                    bands = worksheet(canonical)
                    self.assertEqual(canonical["product"], product_key)
                    self.assertEqual(canonical["inscription"], inscription)
                    self.assertEqual(sum(band["picks"] for band in bands), product["body_picks"])
                    self.assertEqual(bands[0]["start"], product["edge_picks"] + 1)
                    self.assertEqual(bands[-1]["end"], product["edge_picks"] + product["body_picks"])

    def test_invalid_product_bands_palette_and_revision(self):
        raw = starter(BASE_RULES)
        variants = (
            {"product": "unknown"},
            {"product_version": 999},
            {"rules_version": 999},
            {"palette": ["madder", "madder"]},
            {"bands": []},
            {"bands": [{**raw["bands"][0], "repeat": BASE_RULES["max_repeat"] + 1}]},
            {"bands": [{**raw["bands"][0], "color": 0}]},
        )
        for variant in variants:
            with self.subTest(variant=variant), self.assertRaises(DesignError):
                validate({**raw, **variant}, BASE_RULES)

    def test_unsupported_or_oversized_inscription_is_rejected(self):
        for inscription in ("Amna ✨", "W" * 23, "——"):
            with self.subTest(inscription=inscription), self.assertRaises(DesignError):
                validate({**starter(BASE_RULES), "inscription": inscription}, BASE_RULES)
