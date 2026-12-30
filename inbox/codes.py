"""Short signed texts: a tool's proof that it was used, and our thank-you that the tool honours. Standard library only.

A code is the fields joined by ":", then a signature made with a key that only this server holds:
  use:web.snapshot:1798800000:9f86d081884c7d65:SIGNATURE       the tool made this for one use; good until that time (Unix seconds)
  pass:web.snapshot:10:1799300000:9f86d081884c7d65:SIGNATURE   worth 10 more uses of that tool until that time
The tool signs the first kind and reads the second; this inbox does the opposite, with the same key."""
import hashlib
import hmac


def signature(text: str, key: bytes) -> str:
    return hmac.new(key, text.encode(), hashlib.sha256).hexdigest()[:32]


def sign(fields: tuple[object, ...], key: bytes) -> str:
    """The fields as one code."""
    text = ":".join(map(str, fields))
    return f"{text}:{signature(text, key)}"


def fields(code: str, key: bytes) -> list[str] | None:
    """What a code says, or None if this server did not make it."""
    text, _, given = code.rpartition(":")
    return text.split(":") if hmac.compare_digest(signature(text, key).encode(), given.encode()) else None
