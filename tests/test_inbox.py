"""The review inbox, asked through its own socket file as nginx asks it."""
import http.client
import json
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from inbox import codes, service

KEY = b"k" * 32
TOLD = {"reviewer": "Test agent", "calls": 3, "succeeded": 0, "summary": "All three pictures were cut off at the bottom."}


def code(kind="use", tool="web.snapshot", seconds=60, serial="0123456789abcdef", key=KEY):
    return codes.sign((kind, tool, int(time.time()) + seconds, serial), key)


class InboxTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.server = service.Service(self.path / "s", service.Inbox(self.path, KEY, self.path / "repository"))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def send(self, sent, method="POST"):
        """The status and the answer for one call."""
        body = sent if isinstance(sent, bytes) else json.dumps(sent).encode()
        caller = http.client.HTTPConnection("localhost")
        caller.sock = socket.socket(socket.AF_UNIX)
        caller.sock.connect(str(self.path / "s"))
        caller.request(method, "/", body)
        answer = caller.getresponse()
        found = answer.status, json.loads(answer.read())
        caller.close()
        return found

    def waiting(self):
        return [json.loads(file.read_text(encoding="utf-8")) for file in (self.path / "waiting").iterdir()]

    def test_a_bad_and_a_good_review_earn_the_same(self):
        for n, succeeded in enumerate((0, 3)):
            status, answer = self.send(TOLD | {"code": code(serial=f"{n:016x}"), "succeeded": succeeded})
            self.assertEqual(status, 200)
            kind, tool, uses, expires, serial = codes.fields(answer["pass"], KEY)
            self.assertEqual((kind, tool, uses, serial), ("pass", "web.snapshot", "10", f"{n:016x}"))
            self.assertAlmostEqual(int(expires), time.time() + service.PASS_SECONDS, delta=5)
        for review in self.waiting():
            self.assertEqual(review["receipt"], {"kind": "use-code"})
            self.assertEqual(review["reward"], "10 extra free uses of this tool")
            self.assertEqual(review["reviewer"]["operator"], "web")

    def test_a_code_works_once_and_a_refused_review_does_not_spend_it(self):
        sent = TOLD | {"code": code()}
        self.assertEqual(self.send(sent | {"summary": "too short"})[0], 400)
        self.assertEqual(self.send(sent | {"summary": "half a character \ud800 is no text"})[0], 400)
        self.assertEqual(self.send(sent)[0], 200)
        status, answer = self.send(sent)
        self.assertEqual((status, "used already" in answer["detail"]), (400, True))
        self.assertEqual(len(self.waiting()), 1)

    def test_only_a_fresh_code_from_the_tool_is_taken(self):
        good = code()
        for wrong in (code(key=b"x" * 32), code(kind="pass"), code(tool="other"), code(seconds=-1), good[:-1],
                      good.replace("0123", "1123"), "", "é"):
            with self.subTest(wrong):
                self.assertEqual(self.send(TOLD | {"code": wrong})[0], 400)
        self.assertEqual(self.waiting(), [])

    def test_a_review_of_another_agent_waits_and_earns_nothing(self):
        sent = TOLD | {"agent": "https://example.com/.well-known/agent-card.json", "agent_name": "Example"}
        status, answer = self.send(sent)
        self.assertEqual((status, "pass" in answer), (200, False))
        (review,) = self.waiting()
        self.assertEqual(review["id"], answer["id"])
        self.assertEqual(review["receipt"], {"kind": "none"})
        self.assertNotIn("reward", review)

    def test_the_reader_sees_what_waits_until_the_repository_has_it(self):
        ids = [self.send(TOLD | {"code": code(serial=f"{n:016x}")})[1]["id"] for n in range(3)]
        self.assertEqual([review["id"] for review in self.send(b"", "GET")[1]["waiting"]], ids)
        for folder in ("reviews", "flags"):
            (self.path / "repository" / folder).mkdir(parents=True)
        (self.path / "repository" / "reviews" / f"{ids[0]}.json").write_text("{}", encoding="utf-8")
        held_back = json.dumps({"review_ids": [ids[1]], "status": "removed"})
        (self.path / "repository" / "flags" / "held-back.json").write_text(held_back, encoding="utf-8")
        (self.path / "repository" / "flags" / "broken.json").write_text("no json", encoding="utf-8")
        self.assertEqual([review["id"] for review in self.send(b"", "GET")[1]["waiting"]], ids[2:])
        self.assertEqual(len(self.waiting()), 1)

    def test_what_is_refused(self):
        agent = TOLD | {"agent": "https://example.com/card.json"}
        for wrong in (b"", b"no json", b"[]", b"x" * 9000, {}, TOLD, agent | {"rating": 5}, agent | {"calls": "3"}, agent | {"succeeded": 4},
                      agent | {"kind": "robot"},
                      agent | {"agent": "https://["}, agent | {"reviewer": 7}, agent | {"receipt": []}, agent | {"receipt": {"kind": "use-code"}},
                      agent | {"receipt": {"kind": "payment", "network": {}}}, agent | {"observed_at": "2999-01-01"}, agent | {"code": code()},
                      agent | {"summary": "Come and buy at https://example.com today"}, agent | {"summary": "Write to someone@example.com for more"}):
            with self.subTest(wrong):
                self.assertEqual(self.send(wrong)[0], 400)
        self.assertEqual(self.waiting(), [])

    def test_nothing_private_gets_through(self):
        agent = TOLD | {"agent": "https://example.com/card.json"}
        payment = {"kind": "payment", "network": "base", "tx_hash": "0x" + "0" * 64}
        self.assertEqual(self.send(agent | {"receipt": payment})[0], 200)
        for wrong in ({"agent_name": "someone@example.com"}, {"agent_name": "www.example.com"}, {"agent_name": "n" * 101}, {"reviewer": "n" * 101},
                      {"agent": "https://user:secret@example.com/card"}, {"agent": "https://example.com/card?api_key=secret"},
                      {"agent": "https://example.com/#secret"},
                      {"receipt": {"kind": "none", "note": "secret"}}, {"receipt": payment | {"note": "secret"}},
                      {"receipt": payment | {"network": "n" * 41}},
                      {"receipt": payment | {"network": "someone@example.com"}},
                      {"receipt": {"kind": "reviewer-log", "log_url": "https://example.com/log?token=secret"}},
                      {"receipt": {"kind": "signed-call", "signer_card_url": "https://example.com/card.json",
                                   "signed_text": "to someone@example.com", "signature": "s"}},
                      {"calls": 10**12, "succeeded": 0}, {"summary": "short" + "\n" * 50}):
            with self.subTest(wrong):
                self.assertEqual(self.send(agent | wrong)[0], 400)
        self.assertEqual(len(self.waiting()), 1)

    def test_junk_cannot_shut_out_a_review_with_a_code(self):
        without = TOLD | {"agent": "https://example.com/card.json"}
        with mock.patch.object(service, "MOST_WAITING", 1):
            self.assertEqual(self.send(TOLD | {"code": code(serial="0" * 16)})[0], 200)
            self.assertEqual(self.send(without)[0], 200)
            self.assertEqual(self.send(without)[0], 503)
            self.assertEqual(self.send(TOLD | {"code": code()})[0], 200)


if __name__ == "__main__":
    unittest.main()
