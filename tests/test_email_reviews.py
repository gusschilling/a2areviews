#!/usr/bin/env python3
"""Only the maintainer may file a review marked as sent by email."""
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import validate

with open(os.path.join(ROOT, "examples", "example-not-a-real-review.json"), encoding="utf-8") as example:
    review = json.load(example)
review["reviewer"]["operator"] = "email"
assert validate.problems(review, review["id"], validate.MAINTAINER) == []
assert any("pull request author" in p for p in validate.problems(review, review["id"], "a-stranger"))
assert any("pull request author" in p for p in validate.problems(review, review["id"], "email"))  # an account named "email" gains nothing

# A merged review by someone else must not fail a later author's pull request; their own new file is still checked.
review["reviewer"]["operator"] = "earlier-author"
with tempfile.TemporaryDirectory() as folder:
    path = os.path.join(folder, review["id"] + ".json")
    with open(path, "w", encoding="utf-8") as merged:
        json.dump(review, merged)
    os.environ.update({"PR_AUTHOR": "later-author", "CHANGED": ""})
    assert validate.main([path]) == 0
    os.environ["CHANGED"] = "reviews/" + os.path.basename(path)
    assert validate.main([path]) == 1
print("ok   reviews sent by email")
