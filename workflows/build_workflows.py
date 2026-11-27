"""Generates the importable n8n workflow JSON files in this folder (run: python workflows/build_workflows.py).

Kept as code so node ids are stable and the three workflows stay consistent. Validated against a real
n8n instance by workflows/live-check/run.sh (results in BENCHMARKS.md).
"""
import json
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
NS = uuid.UUID("6f1c2a4e-5b7d-4e8f-9a0b-1c2d3e4f5a6b")
API = "={{ $env.SALES_API_URL }}"
KEY_CRED = {"httpHeaderAuth": {"id": "REPLACE_WITH_API_KEY_CREDENTIAL_ID", "name": "Sales API key (X-API-Key)"}}
HOOK_CRED = {"httpHeaderAuth": {"id": "REPLACE_WITH_WEBHOOK_SECRET_CREDENTIAL_ID", "name": "Sales webhook secret (X-Webhook-Secret)"}}


def node(wf, name, type_, params, pos, version=1, **extra):
    n = {"parameters": params, "name": name, "type": f"n8n-nodes-base.{type_}", "typeVersion": version, "position": pos,
         "id": str(uuid.uuid5(NS, wf + name))}
    n.update(extra)
    return n


def note(wf, text):
    return node(wf, "Sticky Note", "stickyNote", {"content": text, "width": 460, "height": 240}, [0, -320])


def webhook(wf, name, path, method="POST"):
    return node(wf, name, "webhook", {"httpMethod": method, "path": path, "responseMode": "responseNode", "options": {}}, [0, 0], 2, webhookId=path)


def http(wf, name, method, path, cred, pos, body=None):
    p = {"method": method, "url": f"{API}{path}", "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth",
         "options": {"timeout": 15000, "response": {"response": {"fullResponse": True, "neverError": True}}}}
    if body is not None:
        p.update({"sendBody": True, "specifyBody": "json", "jsonBody": body})
    return node(wf, name, "httpRequest", p, pos, 4.2, credentials=cred)


def respond(wf, name, body, code, pos):
    return node(wf, name, "respondToWebhook", {"respondWith": "json", "responseBody": body, "options": {"responseCode": code}}, pos, 1.1)


def link(*pairs):
    c = {}
    for src, dst in pairs:
        c.setdefault(src, {"main": [[]]})["main"][0].append({"node": dst, "type": "main", "index": 0})
    return c


def workflow(name, nodes, connections):
    return {"name": name, "nodes": nodes, "connections": connections, "active": False,
            "settings": {"executionOrder": "v1"}, "pinData": {}, "meta": {"source": "ai-sales-automation-platform"}}


def intake():
    wf = "Sales 1/3 - Lead intake webhook"
    nodes = [
        note(wf, "## Lead intake\nReceives a lead (JSON, same fields as `POST /api/leads/webhook`) from a form or ad platform and forwards it to the API, "
                 "which validates, deduplicates and records consent. n8n does **not** score, draft or contact anyone.\n\nNeeds: `SALES_API_URL`, Header Auth credential `X-Webhook-Secret`."),
        webhook(wf, "Lead webhook", "sales-lead"),
        http(wf, "Forward to Sales API", "POST", "/api/leads/webhook", HOOK_CRED, [240, 0], "={{ JSON.stringify($json.body) }}"),
        respond(wf, "Respond with API result", "={{ JSON.stringify({ status: $json.statusCode, result: $json.body }) }}", "={{ $json.statusCode }}", [480, 0]),
    ]
    return workflow(wf, nodes, link(("Lead webhook", "Forward to Sales API"), ("Forward to Sales API", "Respond with API result")))


def crm_sync():
    wf = "Sales 2/3 - Scheduled CRM sync"
    nodes = [
        note(wf, "## Scheduled CRM sync\nEvery 15 minutes (or on demand via the webhook) asks the API to process the CRM outbox once. "
                 "The outbox only contains writes a human reviewer approved; retries, backoff and idempotency are enforced by the API.\n\nNeeds: `SALES_API_URL`, Header Auth credential `X-API-Key` (operator)."),
        node(wf, "Every 15 minutes", "scheduleTrigger", {"rule": {"interval": [{"field": "minutes", "minutesInterval": 15}]}}, [0, 200], 1.2),
        webhook(wf, "Manual sync webhook", "sales-crm-sync"),
        http(wf, "Run CRM sync", "POST", "/api/crm/sync", KEY_CRED, [240, 100], "={{ JSON.stringify({ force: false }) }}"),
        node(wf, "Called via webhook?", "if", {"conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose"},
              "conditions": [{"id": "c0", "leftValue": "={{ $('Manual sync webhook').isExecuted }}", "rightValue": True, "operator": {"type": "boolean", "operation": "true", "singleValue": True}}],
              "combinator": "and"}, "options": {}}, [480, 100], 2),
        respond(wf, "Respond with sync summary", "={{ JSON.stringify({ status: $json.statusCode, summary: $json.body }) }}", "={{ $json.statusCode }}", [720, 0]),
    ]
    c = link(("Every 15 minutes", "Run CRM sync"), ("Manual sync webhook", "Run CRM sync"), ("Run CRM sync", "Called via webhook?"),
             ("Called via webhook?", "Respond with sync summary"))
    return workflow(wf, nodes, c)


def digest():
    wf = "Sales 3/3 - Follow-up digest"
    code = ("const rows = $input.first().json.body;\n"
            "if (!Array.isArray(rows)) { return [{ json: { error: 'unexpected API response', status: $input.first().json.statusCode } }]; }\n"
            "const due = rows.filter(r => r.due).map(r => ({ name: r.name, company: r.company, tier: r.tier, follow_up_at: r.follow_up_at }));\n"
            "return [{ json: { generated_at: new Date().toISOString(), scheduled: rows.length, due_count: due.length, due,\n"
            "  note: 'Digest only. Connect a Slack or email node here if a human should be notified; nothing is sent to leads.' } }];")
    nodes = [
        note(wf, "## Follow-up digest\nEach weekday at 08:00 (or via the webhook) fetches scheduled follow-ups and builds a digest of those that are due. "
                 "It produces data for the sales team only and never contacts leads.\n\nNeeds: `SALES_API_URL`, Header Auth credential `X-API-Key`."),
        node(wf, "Weekdays 08:00", "scheduleTrigger", {"rule": {"interval": [{"field": "cronExpression", "expression": "0 8 * * 1-5"}]}}, [0, 200], 1.2),
        webhook(wf, "Digest webhook", "sales-follow-up-digest", "GET"),
        http(wf, "Get follow-ups", "GET", "/api/follow-ups", KEY_CRED, [240, 100]),
        node(wf, "Build digest", "code", {"jsCode": code}, [480, 100], 2),
        node(wf, "Called via webhook?", "if", {"conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose"},
              "conditions": [{"id": "c0", "leftValue": "={{ $('Digest webhook').isExecuted }}", "rightValue": True, "operator": {"type": "boolean", "operation": "true", "singleValue": True}}],
              "combinator": "and"}, "options": {}}, [720, 100], 2),
        respond(wf, "Respond with digest", "={{ JSON.stringify($json) }}", 200, [960, 0]),
    ]
    c = link(("Weekdays 08:00", "Get follow-ups"), ("Digest webhook", "Get follow-ups"), ("Get follow-ups", "Build digest"),
             ("Build digest", "Called via webhook?"), ("Called via webhook?", "Respond with digest"))
    return workflow(wf, nodes, c)


if __name__ == "__main__":
    for fname, wf in (("01-lead-intake-webhook.json", intake()), ("02-scheduled-crm-sync.json", crm_sync()), ("03-follow-up-digest.json", digest())):
        (HERE / fname).write_text(json.dumps(wf, indent=2) + "\n", encoding="utf-8")
        print("wrote", fname)
