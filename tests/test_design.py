import unittest

from design import BASE_RULES, PRODUCTS, DesignError, starter, validate, worksheet


class DesignTests(unittest.TestCase):
    def test_short_lettering_limits(self):
        for placement, limit in (({}, 16), ({"inscription_band": 1}, 32)):
            recipe = {**starter(BASE_RULES), **placement}
            for letter in ("A", "بِ"):
                text = letter * limit
                self.assertEqual(validate({**recipe, "inscription": text}, BASE_RULES)["inscription"], text)
                with self.assertRaises(DesignError):
                    validate({**recipe, "inscription": text + letter}, BASE_RULES)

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

    def test_full_band_lettering_marks_only_the_selected_worksheet_row(self):
        text = "Together in the dunes of Liwa"
        for product in PRODUCTS:
            with self.subTest(product=product):
                raw = {**starter(BASE_RULES, product), "inscription": text, "inscription_band": 1}
                canonical = validate(raw, BASE_RULES)
                self.assertEqual(canonical["inscription_band"], 1)
                self.assertEqual(canonical["inscription"], text)
                entries = worksheet(canonical)
                self.assertEqual([band.get("lettering") for band in entries],
                                 [None, text] + [None] * (len(entries) - 2))
                self.assertEqual(sum(band["picks"] for band in entries), PRODUCTS[product]["body_picks"])

    def test_empty_and_invalid_full_band_placements(self):
        raw = starter(BASE_RULES)
        self.assertNotIn("inscription_band", validate({**raw, "inscription_band": 0}, BASE_RULES))
        for index in (-1, len(raw["bands"]), True, "1"):
            with self.subTest(index=index), self.assertRaisesRegex(DesignError, "Choose an existing band"):
                validate({**raw, "inscription": "Amna", "inscription_band": index}, BASE_RULES)
        with self.assertRaisesRegex(DesignError, "Inscriptions are paused"):
            validate({**raw, "inscription": "آمنة", "inscription_band": 0}, {**BASE_RULES, "allow_text": False})
        with self.assertRaisesRegex(DesignError, "Shorten"):
            validate({**raw, "inscription": "A" * 41, "inscription_band": 0}, BASE_RULES)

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
