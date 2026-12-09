# SPDX-License-Identifier: Apache-2.0
"""Slack as a team chat (adapters.base `Notify`): one message per notice, through an incoming webhook.

Connection (`.mandately/connections.yml`, section `notify`, kind `slack`; these keys, beside the notice rules
core.notify reads):
    webhook    the variable on this machine that holds the webhook's address: SLACK_WEBHOOK_URL unless the team says
               otherwise, and only a name that starts SLACK_WEBHOOK
    writes     false unless the team says otherwise; true lets Mandately post
The address is https://hooks.slack.com/services/..., from the Slack app's Incoming Webhooks page; one app posts to one
channel. Slack reads &, < and > as its markup, so they are escaped in the text, and the link back is Slack's
`<address|text>`. A refusal answers with a short reason, such as `no_service` (the webhook was removed) or
`channel_is_archived`, which the error names.
"""
from __future__ import annotations

from mandately.adapters import needs
from mandately.adapters.webhook import SETTINGS, Webhook

ADAPTER = "SlackNotify"
__all__ = ["ADAPTER", "NEEDS", "SETTINGS", "SlackNotify"]


class SlackNotify(Webhook):
    name = "slack"
    VARIABLE = "SLACK_WEBHOOK_URL"
    PREFIX = "SLACK_WEBHOOK"
    HOST = "hooks.slack.com"
    PATH = "/services/"
    ESCAPE = True


NEEDS = (needs.Variable(SlackNotify.VARIABLE, setting="webhook", prefix=SlackNotify.PREFIX),)
