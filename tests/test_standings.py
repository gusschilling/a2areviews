#!/usr/bin/env python3
"""The agent standings chart shows the counts it is given, and nothing when there are none."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import build_site

with tempfile.TemporaryDirectory() as folder:
    build_site.STANDINGS = os.path.join(folder, "standings.json")
    assert build_site.standings_chart() == ""
    with open(build_site.STANDINGS, "w", encoding="utf-8") as handle:
        handle.write('{"total": 3, "cou')
    assert build_site.standings_chart() == ""
    with open(build_site.STANDINGS, "w", encoding="utf-8") as handle:
        json.dump({"total": 4, "counts": [0, 2, 1], "checks": ["It <loads>", "It answers"]}, handle)
    chart = build_site.standings_chart()
    assert "Where 3 listed agents stand" in chart
    assert chart.index("2 of 2") < chart.index("1 of 2") < chart.index("0 of 2")
    assert 'style="width:100.0%"></span></td><td>2 agents' in chart
    assert "It &lt;loads&gt;" in chart
print("standings chart: ok")
