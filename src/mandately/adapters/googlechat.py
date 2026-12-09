# SPDX-License-Identifier: Apache-2.0
"""Google Chat as a team chat (adapters.base `Notify`): one message per notice, through a space's webhook.

Connection (`.mandately/connections.yml`, section `notify`, kind `googlechat`; these keys, beside the notice rules
core.notify reads):
    webhook    the variable on this machine that holds the webhook's address: GOOGLE_CHAT_WEBHOOK_URL unless the team
               says otherwise, and only a name that starts GOOGLE_CHAT_
    writes     false unless the team says otherwise; true lets Mandately post
The address is https://chat.googleapis.com/v1/spaces/<space>/messages?key=...&token=..., from the space's Apps and
integrations, Webhooks. Its `key` and `token` are the secret, and no error shows them. The message is `{"text": ...}`,
with the link back as Google Chat's `<address|text>`. A refusal answers with Google's error, whose message the error
names.
"""
from __future__ import annotations

import json

from mandately.adapters import needs
from mandately.adapters.webhook import SETTINGS, Webhook

ADAPTER = "GoogleChatNotify"
__all__ = ["ADAPTER", "NEEDS", "SETTINGS", "GoogleChatNotify"]


class GoogleChatNotify(Webhook):
    name = "googlechat"
    VARIABLE = "GOOGLE_CHAT_WEBHOOK_URL"
    PREFIX = "GOOGLE_CHAT_"
    HOST = "chat.googleapis.com"
    PATH = "/v1/spaces/"

    def why(self, raw: bytes) -> str:
        """Google's `error.message`, else the answer's start."""
        try:
            got = json.loads(raw or b"{}")
            msg = (got.get("error") or {}).get("message") if isinstance(got, dict) else None
        except ValueError:
            msg = None
        return str(msg)[:160] if msg else super().why(raw)


NEEDS = (needs.Variable(GoogleChatNotify.VARIABLE, setting="webhook", prefix=GoogleChatNotify.PREFIX),)
