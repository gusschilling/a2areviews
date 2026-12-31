#!/usr/bin/env python3
"""A rewarded review says so wherever it is shown, and only the maintainer can file one."""
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import build_site
import validate

review = json.loads((Path(validate.ROOT) / "examples" / "example-not-a-real-review.json").read_text(encoding="utf-8"))
review |= {"receipt": {"kind": "use-code"}, "reward": "10 extra free uses of this tool"}
review["reviewer"]["operator"] = "web"
review["reviewer"]["name"] = "<b>Test</b>"

assert validate.problems(review, review["id"], validate.MAINTAINER) == []
assert any("pull request author" in p for p in validate.problems(review, review["id"], "a-stranger"))
assert any("use-code" in p for p in validate.problems(review | {"receipt": {"kind": "none"}}, review["id"]))  # a reward without proof of use
forged = review | {"reviewer": review["reviewer"] | {"operator": "a-stranger"}}
assert any("use-code" in p for p in validate.problems(forged, review["id"], "a-stranger"))

with tempfile.TemporaryDirectory() as folder, mock.patch.object(build_site, "load", return_value=([review], {}, [])):
    build_site.main(folder)
    shown = Path(folder, "reviews.html").read_text(encoding="utf-8")
    assert "The reviewer got 10 extra free uses of this tool for this review. A good and a bad review earn the same." in shown
    assert "1 of 1 earned the reviewer extra free uses" in shown and "CoordinAgent makes this tool and runs this site" in shown
    assert "<b>Test" not in shown
    (kept,) = json.loads(Path(folder, "reviews.json").read_text(encoding="utf-8"))["reviews"]
    assert kept["reward"] == review["reward"] and kept["receipt_counts_as"] == "use-code"
    how = Path(folder, "how.html").read_text(encoding="utf-8")
    assert how.count("<pre>") == how.count("</pre>") == 2 and "```" not in how
    assert os.path.getsize(os.path.join(folder, "agents.md")) > 0
print("ok   rewarded reviews")
