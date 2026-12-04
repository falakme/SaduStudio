import unittest

from locales import DESIGN_ERRORS, HTTP_ERRORS, translate_error, translate_http_title


class LocaleErrorTests(unittest.TestCase):
    def test_known_static_server_errors_have_arabic_translations(self):
        for message in (*DESIGN_ERRORS, *HTTP_ERRORS):
            with self.subTest(message=message):
                translated = translate_error(message, "ar")
                self.assertNotEqual(translated, message)
                self.assertTrue(any("\u0600" <= char <= "\u06ff" for char in translated))

    def test_band_number_and_repeat_limit_are_translated_dynamically(self):
        self.assertEqual(translate_error("Use 1 to 8 bands.", "ar"), "استخدم من 1 إلى 8 أشرطة.")
        cases = {
            "Band 3 is invalid.": "الشريط 3 غير صالح.",
            "Band 3 uses an unavailable motif.": "يستخدم الشريط 3 زخرفة غير متاحة.",
            "Band 3 has too many repeats.": "تجاوز الشريط 3 الحد المسموح للتكرار.",
            "Band 3 needs a contrast yarn.": "يحتاج الشريط 3 إلى خيط بلون متباين.",
            "Band 3 cannot use that transformation.": "لا يمكن تطبيق هذا التحويل على الشريط 3.",
        }
        for english, arabic in cases.items():
            with self.subTest(message=english):
                self.assertEqual(translate_error(english, "ar"), arabic)

    def test_http_custom_and_standard_errors_are_localized(self):
        self.assertEqual(
            translate_error("The offer changed or expired.", "ar", 409),
            "تغيّر العرض أو انتهت صلاحيته.",
        )
        self.assertEqual(
            translate_error("Werkzeug default text", "ar", 404),
            "لم نعثر على الصفحة أو العنصر المطلوب.",
        )
        self.assertEqual(translate_http_title("Not Found", "ar", 404), "الصفحة غير موجودة")

    def test_english_messages_remain_unchanged(self):
        message = "Use Arabic or Latin letters, digits, spaces and simple date separators."
        self.assertEqual(translate_error(message, "en"), message)


if __name__ == "__main__":
    unittest.main()
