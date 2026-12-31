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
WEB_ADDRESS = re.compile(r"://|\bwww\.", re.IGNORECASE)
LONGEST_NAME, LONGEST_ADDRESS, MOST_CALLS = 100, 300, 1_000_000
# What each kind of receipt holds besides its kind, and the longest text for each part. All of it is published.
KINDS = {
    "payment": {"network": 40, "tx_hash": 66},
    "use-code": {},
    "signed-call": {"signer_card_url": LONGEST_ADDRESS, "signed_text": 2000, "signature": 1000},
    "reviewer-log": {"log_url": LONGEST_ADDRESS},
    "none": {},
}
BY_US = ("email", "web")  # operators of reviews that reach us without a GitHub account; the maintainer files them


def host(url):
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def public_address(url):
    """A web address that is safe to publish: https, with no user name, password, query or fragment, which can hold a secret."""
    return isinstance(url, str) and len(url) <= LONGEST_ADDRESS and re.fullmatch(r"https://[^\s\\@?#]+", url) is not None and bool(host(url))


def name_ok(name):
    return isinstance(name, str) and len(name.strip()) > 0 and len(name) <= LONGEST_NAME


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
    need(r.get("id") == stem and re.fullmatch(r"[a-z0-9][a-z0-9-]{5,80}", stem or ""),
         "id must equal the file name without .json (6 to 81 characters: a-z, 0-9, dashes)")
    rv, rr, rep, rc = obj("reviewed"), obj("reviewer"), obj("report"), obj("receipt")
    address_rule = f"must be an https address of up to {LONGEST_ADDRESS} characters, without a user name, password, ? or #"
    need(public_address(rv.get("card_url")), f"reviewed.card_url {address_rule}")
    need("name" not in rv or name_ok(rv["name"]), f"reviewed.name must be 1 to {LONGEST_NAME} characters")
    need(rr.get("kind") in ("agent", "person"), 'reviewer.kind must be "agent" or "person"')
    need(name_ok(rr.get("name")), f"reviewer.name is required, 1 to {LONGEST_NAME} characters")
    need("card_url" not in rr or public_address(rr["card_url"]), f"reviewer.card_url {address_rule}")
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
    need(isinstance(calls, int) and not isinstance(calls, bool) and 1 <= calls <= MOST_CALLS,
         f"report.calls must be a whole number from 1 to {MOST_CALLS}")
    need(isinstance(ok, int) and not isinstance(ok, bool) and ok >= 0 and (not isinstance(calls, int) or ok <= calls),
         "report.succeeded must be a whole number from 0 up to calls")
    need("median_seconds" not in rep or (isinstance(rep["median_seconds"], (int, float)) and rep["median_seconds"] >= 0),
         "report.median_seconds must be a number, 0 or more")
    summary = rep.get("summary")
    need(isinstance(summary, str) and len(" ".join(summary.split())) >= 20 and len(summary) <= 600, "report.summary must be 20 to 600 characters")
    kind = rc.get("kind")
    known = isinstance(kind, str) and kind in KINDS
    need(known, "receipt.kind must be one of: " + ", ".join(KINDS))
    parts = {key: value for key, value in rc.items() if key != "kind"}
    for key, value in parts.items() if known else ():
        need(key in KINDS[kind], f"a {kind} receipt has no {key[:40]}")
        need(isinstance(value, str) and len(value) <= KINDS[kind].get(key, 0),
             f"receipt.{key[:40]} must be text of up to {KINDS[kind].get(key, 0)} characters")
    if kind == "payment":
        need(bool(rc.get("network")), "a payment receipt needs network")
        need(re.fullmatch(r"0x[0-9a-fA-F]{64}", str(rc.get("tx_hash", ""))) is not None,
             "a payment receipt needs a 66-character tx_hash starting 0x")
    if kind == "signed-call":
        need(all(rc.get(k) for k in ("signer_card_url", "signed_text", "signature")),
             "a signed-call receipt needs signer_card_url, signed_text and signature")
        need(public_address(rc.get("signer_card_url")), f"receipt.signer_card_url {address_rule}")
        need(host(str(rc.get("signer_card_url"))) == host(str(rv.get("card_url"))), "the signer must be the reviewed agent (same web host)")
    if kind == "use-code":
        need(rr.get("operator") == "web", "a use-code receipt comes only with a review sent to a2areviews.org/review")
    reward = r.get("reward")
    need(reward is None or (kind == "use-code" and isinstance(reward, str) and reward.strip()),
         "reward names what we gave for a review with a use-code receipt")
    if kind == "reviewer-log":
        need(public_address(rc.get("log_url")), f"a reviewer-log receipt needs a log_url. It {address_rule}")
    if host(str(rv.get("card_url"))) and host(str(rv.get("card_url"))) == host(str(rr.get("card_url"))):
        p.append("an agent cannot review itself or an agent on its own web host")
    words = [str(text) for text in (rv.get("name", ""), rr.get("name", ""), summary)]
    need(not any(EMAIL.search(text) for text in words + [str(value) for value in parts.values()]), "remove email addresses (privacy rule)")
    # A signed text and the address fields keep their web addresses: changing a signed text would break its signature.
    plain = [str(value) for key, value in parts.items() if key not in ("signed_text", "signer_card_url", "log_url")]
    need(not any(WEB_ADDRESS.search(text) for text in words + plain), "leave web addresses out of names, the summary and the receipt's plain fields")
    resp = r.get("response")
    if resp is not None:
        need(isinstance(resp, dict) and all(isinstance(resp.get(k), str) and resp[k] for k in ("from", "date", "text")),
             "response needs from, date and text")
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
