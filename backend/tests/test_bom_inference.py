import json
from unittest import TestCase

import httpx

from services.ai_status import SUMMARY_MODEL, VISION_MODEL
from services.bom_inference import chat
from services.plan_validation import DrawingError


class BomInferenceTest(TestCase):
    def request(self, events, model=VISION_MODEL, images=None):
        images = images or ["encoded"]
        def respond(request):
            payload = json.loads(request.content)
            self.assertIs(payload["stream"], True)
            timeout = request.extensions["timeout"]
            self.assertEqual(timeout["connect"], 5)
            if model == VISION_MODEL:
                self.assertGreater(timeout["read"], 600)
                self.assertEqual(request.url.path, "/api/generate")
                self.assertIs(payload["raw"], True)
                self.assertEqual(payload["images"], images)
                for index in range(len(images)):
                    self.assertEqual(payload["prompt"].count(f"[img-{index}]"), 1)
            else:
                self.assertLess(timeout["read"], 600)
                self.assertEqual(request.url.path, "/api/chat")
            return httpx.Response(200, text="\n".join(json.dumps(event) for event in events))
        with httpx.Client(transport=httpx.MockTransport(respond)) as client:
            messages = [{"role": "system", "content": "Extract materials"},
                        {"role": "user", "content": "Check sheet", "images": images}]
            return chat(client, model, messages, format={"type": "object"})

    def test_includes_overview_and_enlarged_key(self):
        self.assertEqual(self.request([{"response": "{}", "done": True}], images=["sheet", "key"]), "{}")

    def test_collects_only_answer_tokens_until_completion(self):
        events = [{"message": {"content": "", "thinking": "progress"}, "done": False},
                  {"message": {"content": "{"}, "done": False},
                  {"message": {"content": "}"}, "done": True, "done_reason": "stop"}]
        self.assertEqual(self.request(events, SUMMARY_MODEL), "{}")
        self.assertEqual(self.request([{"response": "{", "done": False},
                                       {"response": "}", "done": True, "done_reason": "stop"}]), "{}")

    def test_rejects_partial_failed_and_truncated_results(self):
        partial = {"response": "{}", "done": False}
        for end in ([], [{"error": "runner failed"}], [{**partial, "done": True, "done_reason": "length"}]):
            with self.subTest(end=end), self.assertRaises(DrawingError):
                self.request([partial, *end])
