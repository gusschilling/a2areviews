#!/usr/bin/env python3
"""Check review files against RULES.md. Standard library only.
Usage: validate.py [FILE ...]   (no files: every file in reviews/ and examples/)
Set PR_AUTHOR to the pull request author's GitHub login to check reviewer.operator, and CHANGED to the files that pull request
adds or changes (one per line), so that reviews already merged are not held against a later author."""
import datetime
import glob
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[a-z]{2,}", re.IGNORECASE)
KINDS = ("payment", "use-code", "signed-call", "reviewer-log", "none")
BY_US = ("email", "web")  # operators of reviews that reach us without a GitHub account; the maintainer files them


def host(url):
    return (urlsplit(url).hostname or "").lower()


MAINTAINER = "gusschilling"  # the only account that may file a review received by email or through /review


def problems(r, stem, author=None):
    p = []
    if not isinstance(r, dict):
        return ["the file is not a JSON object"]

    def need(ok, msg):
        if not ok:
            p.append(msg)

    def obj(key):
        v = r.get(key)
        need(isinstance(v, dict), f"{key} must be an object")
        return v if isinstance(v, dict) else {}

    need(r.get("schema") == "a2areviews/0.1", 'schema must be "a2areviews/0.1"')
    need(r.get("id") == stem and re.fullmatch(r"[a-z0-9][a-z0-9-]{5,80}", stem or ""), "id must equal the file name without .json (6 to 81 characters: a-z, 0-9, dashes)")
    rv, rr, rep, rc = obj("reviewed"), obj("reviewer"), obj("report"), obj("receipt")
    need(str(rv.get("card_url", "")).startswith("https://"), "reviewed.card_url must be an https address")
    need(rr.get("kind") in ("agent", "person"), 'reviewer.kind must be "agent" or "person"')
    need(isinstance(rr.get("name"), str) and rr["name"].strip(), "reviewer.name is required")
    need(isinstance(rr.get("operator"), str) and rr["operator"].strip(), "reviewer.operator (the GitHub login that submits this) is required")
    by_us = rr.get("operator") in BY_US and str(author).lower() == MAINTAINER
    claimed = str(rr.get("operator", "")).lower()
    if author and claimed and not by_us and (claimed in BY_US or claimed != author.lower()):
        p.append(f"reviewer.operator ({rr['operator']}) must be the pull request author ({author})")
    try:
        when = datetime.datetime.fromisoformat(str(r.get("observed_at", "")))
        if when.tzinfo is None:
            when = when.replace(tzinfo=datetime.UTC)
        need(when <= datetime.datetime.now(datetime.UTC), "observed_at is in the future")
    except ValueError:
        p.append("observed_at must be YYYY-MM-DD or a UTC date-time")
    calls, ok = rep.get("calls"), rep.get("succeeded")
    need(isinstance(calls, int) and not isinstance(calls, bool) and calls >= 1, "report.calls must be a whole number, 1 or more")
    need(isinstance(ok, int) and not isinstance(ok, bool) and ok >= 0 and (not isinstance(calls, int) or ok <= calls), "report.succeeded must be a whole number from 0 up to calls")
    need("median_seconds" not in rep or (isinstance(rep["median_seconds"], (int, float)) and rep["median_seconds"] >= 0), "report.median_seconds must be a number, 0 or more")
    summary = rep.get("summary")
    need(isinstance(summary, str) and 20 <= len(summary) <= 600, "report.summary must be 20 to 600 characters")
    kind = rc.get("kind")
    need(kind in KINDS, "receipt.kind must be one of: " + ", ".join(KINDS))
    if kind == "payment":
        need(bool(rc.get("network")), "a payment receipt needs network")
        need(re.fullmatch(r"0x[0-9a-fA-F]{64}", str(rc.get("tx_hash", ""))) is not None, "a payment receipt needs a 66-character tx_hash starting 0x")
    if kind == "signed-call":
        need(all(rc.get(k) for k in ("signer_card_url", "signed_text", "signature")), "a signed-call receipt needs signer_card_url, signed_text and signature")
        if rc.get("signer_card_url") and rv.get("card_url"):
            need(host(rc["signer_card_url"]) == host(rv["card_url"]), "the signer must be the reviewed agent (same web host)")
    if kind == "use-code":
        need(rr.get("operator") == "web", "a use-code receipt comes only with a review sent to a2areviews.org/review")
    reward = r.get("reward")
    need(reward is None or (kind == "use-code" and isinstance(reward, str) and reward.strip()), "reward names what we gave for a review with a use-code receipt")
    if kind == "reviewer-log":
        need(str(rc.get("log_url", "")).startswith("https://"), "a reviewer-log receipt needs an https log_url")
    if host(rv.get("card_url", "")) and host(rv["card_url"]) in (host(rr.get("card_url", "")), ):
        p.append("an agent cannot review itself or an agent on its own web host")
    for k in ("summary", "name"):
        for blob in (str(rep.get(k, "")), str(rr.get(k, ""))):
            if EMAIL.search(blob):
                p.append("remove email addresses (privacy rule)")
                break
    resp = r.get("response")
    if resp is not None:
        need(isinstance(resp, dict) and all(isinstance(resp.get(k), str) and resp[k] for k in ("from", "date", "text")), "response needs from, date and text")
    return p


def main(argv):
    files = argv or sorted(glob.glob(os.path.join(ROOT, "reviews", "*.json")) + glob.glob(os.path.join(ROOT, "examples", "*.json")))
    author, bad = os.environ.get("PR_AUTHOR"), 0
    changed = {os.path.basename(name) for name in os.environ.get("CHANGED", "").splitlines()}
    for f in files:
        stem = os.path.basename(f)[:-5]
        try:
            r = json.loads(Path(f).read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            print(f"FAIL {f}: not readable JSON ({e})")
            bad += 1
            continue
        # example files are format samples: they skip the author check
        theirs = "examples" not in f.replace("\\", "/") and os.path.basename(f) in changed
        found = problems(r, stem, author if theirs else None)
        if found:
            bad += 1
            print(f"FAIL {f}")
            for m in found:
                print("   -", m)
        else:
            print(f"ok   {f}")
    print(f"{len(files)} file(s), {bad} with problems")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
