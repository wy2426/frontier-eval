#!/usr/bin/env python3
"""Local OpenAI-compatible server for pipeline verification.

This is a protocol fixture, not a model. It returns answers keyed by prompt
so the FrontierEval runner, grader, and UI can be exercised without claiming
frontier-model scores.
"""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ANSWERS = {
    "What is 17 * 19? Reply with only the number.": "323",
    "What is 3/4 + 1/8? Reply with a decimal number only.": "0.875",
    "Which planet is closest to the Sun? A) Venus B) Mercury C) Earth D) Mars. Reply with the letter only.": "B",
    "Name the process by which plants convert light into chemical energy. Reply with the term only.": "photosynthesis",
    'Return a JSON object with keys city and country for the capital of France. No extra commentary.': '{"city": "Paris", "country": "France"}',
    "Write one valid email address for a user named ada at example.com. Reply with the address only.": "ada@example.com",
    "A lab measures 2.5 liters of solution. How many milliliters is that? Reply with only the number.": "2500",
    "If all bloops are razzies and all razzies are lazzies, are all bloops lazzies? Reply yes or no only.": "yes",
    "In Python, what does len({'a': 1, 'b': 2, 'a': 3}) evaluate to? Reply with only the number.": "2",
    "A study finds ice cream sales and drowning deaths rise together in summer. Does this prove ice cream causes drowning? Reply yes or no only.": "no",
    "Extract structured fields from this note: 'Patient A. Chen, age 54, diagnosis: hypertension.' Return JSON with keys name, age, diagnosis. Age must be a number.": '{"name": "A. Chen", "age": 54, "diagnosis": "hypertension"}',
    "Say yes": "yes",
    "2+2?": "4",
}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:  # noqa: A003
        return

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length) or b"{}")
        prompt = payload.get("messages", [{}])[-1].get("content", "")
        text = ANSWERS.get(prompt, "UNMAPPED_FIXTURE_RESPONSE")
        body = json.dumps(
            {
                "id": "mock-cmpl",
                "object": "chat.completion",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": text}}],
                "usage": {"prompt_tokens": 8, "completion_tokens": 4, "total_tokens": 12},
            }
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 8765), Handler)
    print("mock OpenAI-compatible fixture listening on http://127.0.0.1:8765/v1", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
