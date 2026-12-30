#!/usr/bin/env python3
"""Every page in the sitemap is one the build writes, and Google's ownership file says its own name."""
import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import build_site

with tempfile.TemporaryDirectory() as folder:
    build_site.main(folder)
    with open(os.path.join(folder, "sitemap.xml"), encoding="utf-8") as handle:
        pages = re.findall(r"<loc>https://a2areviews.org/([^<]*)</loc>", handle.read())
    assert len(pages) == 4
    for name in pages:
        assert os.path.getsize(os.path.join(folder, name or "index.html")) > 0
    with open(os.path.join(folder, "robots.txt"), encoding="utf-8") as handle:
        assert "Sitemap: https://a2areviews.org/sitemap.xml" in handle.read()
    with open(os.path.join(folder, build_site.GOOGLE_OWNER_FILE), encoding="utf-8") as handle:
        assert handle.read() == f"google-site-verification: {build_site.GOOGLE_OWNER_FILE}"
print("search files: ok")
