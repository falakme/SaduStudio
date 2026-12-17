"""Offline contract tests for the OpenAI comparison. No accounts or network required."""
import json
import os
import unittest
from unittest.mock import patch

import inspection
from design import BASE_RULES, starter


def completed(checks):
    return {"status": "completed", "output": [{"type": "message", "content": [
        {"type": "output_text", "text": json.dumps(checks)}
    ]}]}


class InspectionTests(unittest.TestCase):
    def setUp(self):
        self.recipe = starter(BASE_RULES, "pillow")
        self.checks = {key: dict(status="consistent", en="", ar="") for key in inspection.CHECKS}

    @patch.dict(os.environ, {"OPENAI_API_KEY": "test-only", "SADU_INSPECTION_MODEL": ""})
    @patch("inspection.HTTPSConnection")
    def test_request_uses_only_design_fields_and_separates_reference_and_photo(self, connect):
        self.recipe.update(inscription="مريم", inscription_band=1, buyer="private@example.test")
        self.checks["edges"] = dict(status="review", en="Check the edge.", ar="تحققي من الحافة.")
        connection = connect.return_value
        response = connection.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps(completed(self.checks)).encode()
        self.assertEqual(inspection.compare(self.recipe, b"finished", b"reference"), self.checks)
        connect.assert_called_once_with("api.openai.com", timeout=inspection.TIMEOUT)
        self.assertEqual(connection.request.call_args.args, ("POST", "/v1/responses"))
        request = connection.request.call_args.kwargs
        self.assertEqual(request["headers"]["Authorization"], "Bearer test-only")
        self.assertNotIn(b"private@example.test", request["body"])
        self.assertNotIn(b"test-only", request["body"])
        body = json.loads(request["body"])
        self.assertEqual(body["model"], "gpt-4.1-mini")
        self.assertNotIn("reasoning", body)
        self.assertFalse(body["store"])
        self.assertTrue(body["text"]["format"]["strict"])
        content = body["input"][0]["content"]
        spec = json.loads(content[0]["text"].removeprefix("Approved design: "))
        self.assertEqual((spec["inscription"], spec["placement"]), ("مريم", "band 2"))
        self.assertEqual(spec["bands"][1]["motif"], "lettering")
        self.assertEqual([part for part in content if part["type"] == "input_image"],
                         [inspection.image_part(b"reference"), inspection.image_part(b"finished")])
        connection.close.assert_called_once()

    @patch.dict(os.environ, {"SADU_INSPECTION_MODEL": "  configured-vision-model  "})
    def test_configured_model_overrides_default(self):
        body = inspection.request_body(self.recipe, b"finished", None)
        self.assertEqual(body["model"], "configured-vision-model")

    @patch("inspection.responses")
    def test_no_lettering_or_rendered_reference(self, responses):
        self.checks.pop("inscription")
        responses.return_value = completed(self.checks)
        result = inspection.compare(self.recipe, b"finished")
        self.assertEqual(result["inscription"]["status"], "not_requested")
        body = responses.call_args.args[0]
        self.assertNotIn("inscription", body["text"]["format"]["schema"]["properties"])
        self.assertEqual(body["input"][0]["content"][-1], inspection.image_part(b"finished"))

    @patch("inspection.responses")
    def test_incomplete_refused_or_invalid_output_is_never_a_report(self, responses):
        self.recipe["inscription"] = "Hana"
        refusal = {"type": "message", "content": [{"type": "refusal"}]}
        for response in ({"status": "incomplete"}, {"status": "completed", "output": [refusal]},
                         completed({}), completed({**self.checks, "decision": "reject"}),
                         completed({**self.checks, "edges": dict(status="approved", en="", ar="")})):
            with self.subTest(response=response), self.assertRaises(ValueError):
                responses.return_value = response
                inspection.compare(self.recipe, b"finished")

    def test_stalled_check_expires(self):
        with patch("inspection.store.now", return_value=1000):
            self.assertEqual(inspection.current_status({"started": 0, "status": "pending"}), "unavailable")
