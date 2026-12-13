# SPDX-License-Identifier: BUSL-1.1
"""Secrets never reach the ledger. Every text an event carries is searched for credentials before anything is
written, and each one found is replaced by `[redacted:<kind>]`. What was found (its kind and the field it was in,
never the value) comes back, so the leak can be reported and the secret rotated.

What is found:
- a credential by its shape: a private key block, an AWS access key, a GitHub, Slack, Google, Stripe, Grafana or
  model provider key, a JSON web token, a Slack or Discord webhook;
- a credential by its place: the password in a URL (`postgresql://user:<password>@host`), a secret query parameter
  (`?key=`, `&token=`, `apikey=`), an `Authorization` value (`Bearer`, `Basic`, `token`), a Redis `requirepass`, and the
  value of a setting whose name says it is secret (`OPENROUTER_API_KEY=...`, `password: ...`);
- any text under a key whose name says it is secret.
Commit shas, ids and paths are left alone: none of them has a credential's shape or place.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace

from mandately.core.events import Event

MARK = "[redacted:{}]"


@dataclass(frozen=True)
class Finding:
    kind: str           # what it looked like: github-token, url-password, ...
    where: str          # the field it was in: data.text, data.commits[2].sha


# A credential by its shape: the whole match is the secret. Specific shapes come first.
SHAPES: list[tuple[str, re.Pattern]] = [
    ("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)")),
    ("aws-access-key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("github-token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,255}|github_pat_[A-Za-z0-9_]{22,255})\b")),
    ("slack-token", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}")),
    ("slack-webhook", re.compile(r"https://hooks\.slack\.com/(?:services|workflows)/[A-Za-z0-9/_-]+")),
    ("discord-webhook", re.compile(r"https://(?:ptb\.|canary\.)?discord(?:app)?\.com/api/webhooks/\d+/[A-Za-z0-9_-]+")),
    ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}")),
    ("stripe-key", re.compile(r"\b(?:sk|rk)_(?:live|test)_[0-9A-Za-z]{16,}")),
    ("model-api-key", re.compile(r"\bsk-(?:ant-[a-z0-9]+-|or-v1-|proj-)?[A-Za-z0-9_-]{20,}")),
    ("grafana-token", re.compile(r"\bgl(?:c|sa)_[A-Za-z0-9+/=_-]{20,}")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")),
]

# A credential by its place: group "s" is the secret, the rest stays so the text still reads.
# A name that says its value is secret. No dots, so a file (`auth.py:12`) is not a setting; a bare `auth` is too vague,
# and `tokens` (max_tokens) is a count.
SECRET_NAME = r"[A-Za-z0-9_-]*(?:secret|token(?!s)|passw(?:or)?d|pwd|api[_-]?key|access[_-]?key|private[_-]?key|" \
              r"credentials?|authorization|auth[_-]?(?:token|key|secret|pass\w*|header|code))[A-Za-z0-9_-]*"
# A setting's value that is not a secret: a number, a yes or no, nothing.
NOT_A_VALUE = r"(?![0-9]+\b)(?!(?:true|false|null|none|yes|no|bearer|basic|token)\b)"
def _tokenish(s: str) -> bool:
    """Looks like a credential, not a word: a digit in it, or long with three kinds of character."""
    kinds = sum(bool(re.search(rx, s)) for rx in ("[a-z]", "[A-Z]", "[0-9]", "[+/=_.~-]"))
    return bool(re.search("[0-9]", s)) or (len(s) >= 24 and kinds >= 3)


def _any(s: str) -> bool:
    return True


def _long(s: str) -> bool:
    """A query value long enough to be a key, not a placeholder (`..`, `<key>`)."""
    return len(s) >= 8 and s.strip(".") != "" and not s.startswith("<")


# A scheme or a name starts only where its run of characters starts, and a name is matched once (an atomic group): a
# match tried again inside a long run (`x-x-x-...` in a 32 KB comment) took seconds to minutes.
PLACES: list[tuple[str, re.Pattern, object]] = [
    ("url-password", re.compile(r"(?<![a-z0-9+.-])[a-z0-9+.-]*://[^\s:/@]*:(?P<s>[^\s@/]+)@", re.I), _any),
    ("url-secret", re.compile(r"[?&](?:key|token|secret|password|passwd|sig|signature|access_token|api_key|apikey|"
                              r"auth|code)=(?P<s>[^&#\s\"'<>]+)", re.I), _long),
    ("authorization", re.compile(r"\b(?:bearer|basic|token)(?:\s+|%20)(?P<s>[A-Za-z0-9._~+/=-]{12,})", re.I),
     _tokenish),
    ("redis-password", re.compile(r"\b(?:requirepass|masterauth)\b[\"']?(?:\s*[,=:]\s*|\s+)[\"']?"
                                  r"(?P<s>[^\s\"',]{4,})", re.I), _any),
    ("setting", re.compile(rf"(?<![A-Za-z0-9_-])(?>{SECRET_NAME})[\"']?\s*[:=]\s*[\"']?{NOT_A_VALUE}"
                           rf"(?P<s>[^\s\"',;)]{{6,}})", re.I), _any),
]
SECRET_KEY = re.compile(rf"^{SECRET_NAME}$", re.I)


def text(s: str) -> tuple[str, list[str]]:
    """`s` with every credential replaced, and the kinds found, in order."""
    found: list[str] = []
    for kind, rx in SHAPES:
        s, n = rx.subn(MARK.format(kind), s)
        found += [kind] * n
    for kind, rx, looks in PLACES:
        def mark(m: re.Match, kind: str = kind, looks=looks) -> str:
            if m.group("s").startswith("[redacted:") or not looks(m.group("s")):   # taken already, or a word
                return m.group(0)
            found.append(kind)
            a, b = m.span("s")
            return m.group(0)[:a - m.start()] + MARK.format(kind) + m.group(0)[b - m.start():]
        s = rx.sub(mark, s)
    return s, found


def data(value, where: str = "data") -> tuple[object, list[Finding]]:
    """`value` (a str, or dicts and lists of them) with every credential replaced, and where each was found."""
    if isinstance(value, str):
        clean, kinds = text(value)
        return clean, [Finding(k, where) for k in kinds]
    if not isinstance(value, (dict, list, tuple)):
        return value, []
    named = isinstance(value, dict)
    out, found = {}, []
    for k, v in value.items() if named else enumerate(value):
        path = f"{where}.{k}" if named else f"{where}[{k}]"
        if named and isinstance(v, str) and v and SECRET_KEY.match(str(k)):
            out[k], found = MARK.format("named-secret"), found + [Finding("named-secret", path)]
            continue
        out[k], f = data(v, path)
        found += f
    if named:
        return out, found
    return (type(value)(out.values()) if isinstance(value, tuple) else list(out.values())), found


def event(e: Event) -> tuple[Event, list[Finding]]:
    """The event with its data and its actor's names redacted; the same event when nothing was found."""
    clean, found = data(e.data)
    actor_name, names = text(e.actor.name)
    found += [Finding(k, "actor.name") for k in names]
    if not found:
        return e, []
    return replace(e, data=clean, actor=replace(e.actor, name=actor_name)), found
