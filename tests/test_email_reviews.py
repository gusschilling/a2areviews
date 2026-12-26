#!/usr/bin/env python3
"""Only the maintainer may file a review marked as sent by email."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import validate  # noqa: E402

with open(os.path.join(ROOT, "examples", "example-not-a-real-review.json"), encoding="utf-8") as example:
    review = json.load(example)
review["reviewer"]["operator"] = "email"
assert validate.problems(review, review["id"], validate.MAINTAINER) == []
assert any("pull request author" in p for p in validate.problems(review, review["id"], "a-stranger"))
print("ok   reviews sent by email")
