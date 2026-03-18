"""AgentMail email tools for Claude tool-use."""

import json
from agentmail import AgentMail


def get_mail_client(api_key: str) -> AgentMail:
    return AgentMail(api_key=api_key)


# --- Tool definitions for Claude ---

TOOLS = [
    {
        "name": "create_inbox",
        "description": "Create a new email inbox. Returns the inbox ID and email address.",
        "input_schema": {
            "type": "object",
            "properties": {
                "username": {
                    "type": "string",
                    "description": "Username for the email address (e.g. 'john' for john@agentmail.to). Random if omitted.",
                },
                "display_name": {
                    "type": "string",
                    "description": "Display name for the inbox (e.g. 'John Doe').",
                },
            },
            "required": [],
        },
    },
    {
        "name": "list_inboxes",
        "description": "List all email inboxes.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "list_messages",
        "description": "List messages in an inbox. Returns message summaries (id, from, to, subject, snippet).",
        "input_schema": {
            "type": "object",
            "properties": {
                "inbox_id": {
                    "type": "string",
                    "description": "The inbox ID to list messages from.",
                },
                "limit": {
                    "type": "integer",
                    "description": "Max number of messages to return. Default 20.",
                },
            },
            "required": ["inbox_id"],
        },
    },
    {
        "name": "read_message",
        "description": "Read the full content of a specific email message.",
        "input_schema": {
            "type": "object",
            "properties": {
                "inbox_id": {
                    "type": "string",
                    "description": "The inbox ID.",
                },
                "message_id": {
                    "type": "string",
                    "description": "The message ID to read.",
                },
            },
            "required": ["inbox_id", "message_id"],
        },
    },
    {
        "name": "send_email",
        "description": "Send a new email from an inbox.",
        "input_schema": {
            "type": "object",
            "properties": {
                "inbox_id": {
                    "type": "string",
                    "description": "The inbox ID to send from.",
                },
                "to": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of recipient email addresses.",
                },
                "subject": {
                    "type": "string",
                    "description": "Email subject line.",
                },
                "text": {
                    "type": "string",
                    "description": "Plain text body of the email.",
                },
                "cc": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "CC recipients.",
                },
                "bcc": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "BCC recipients.",
                },
            },
            "required": ["inbox_id", "to", "subject", "text"],
        },
    },
    {
        "name": "reply_to_email",
        "description": "Reply to an existing email message.",
        "input_schema": {
            "type": "object",
            "properties": {
                "inbox_id": {
                    "type": "string",
                    "description": "The inbox ID.",
                },
                "message_id": {
                    "type": "string",
                    "description": "The message ID to reply to.",
                },
                "text": {
                    "type": "string",
                    "description": "Plain text body of the reply.",
                },
                "reply_all": {
                    "type": "boolean",
                    "description": "Whether to reply to all recipients. Default false.",
                },
            },
            "required": ["inbox_id", "message_id", "text"],
        },
    },
    {
        "name": "forward_email",
        "description": "Forward an email message to new recipients.",
        "input_schema": {
            "type": "object",
            "properties": {
                "inbox_id": {
                    "type": "string",
                    "description": "The inbox ID.",
                },
                "message_id": {
                    "type": "string",
                    "description": "The message ID to forward.",
                },
                "to": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Recipients to forward to.",
                },
                "text": {
                    "type": "string",
                    "description": "Optional additional text to include with the forward.",
                },
            },
            "required": ["inbox_id", "message_id", "to"],
        },
    },
    {
        "name": "list_threads",
        "description": "List email conversation threads in an inbox.",
        "input_schema": {
            "type": "object",
            "properties": {
                "inbox_id": {
                    "type": "string",
                    "description": "The inbox ID.",
                },
                "limit": {
                    "type": "integer",
                    "description": "Max number of threads to return. Default 20.",
                },
            },
            "required": ["inbox_id"],
        },
    },
    {
        "name": "read_thread",
        "description": "Read all messages in a conversation thread.",
        "input_schema": {
            "type": "object",
            "properties": {
                "inbox_id": {
                    "type": "string",
                    "description": "The inbox ID.",
                },
                "thread_id": {
                    "type": "string",
                    "description": "The thread ID to read.",
                },
            },
            "required": ["inbox_id", "thread_id"],
        },
    },
    {
        "name": "create_draft",
        "description": "Create an email draft (does not send it).",
        "input_schema": {
            "type": "object",
            "properties": {
                "inbox_id": {
                    "type": "string",
                    "description": "The inbox ID.",
                },
                "to": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Recipient email addresses.",
                },
                "subject": {
                    "type": "string",
                    "description": "Email subject.",
                },
                "text": {
                    "type": "string",
                    "description": "Plain text body.",
                },
            },
            "required": ["inbox_id", "to", "subject", "text"],
        },
    },
    {
        "name": "send_draft",
        "description": "Send an existing draft.",
        "input_schema": {
            "type": "object",
            "properties": {
                "inbox_id": {
                    "type": "string",
                    "description": "The inbox ID.",
                },
                "draft_id": {
                    "type": "string",
                    "description": "The draft ID to send.",
                },
            },
            "required": ["inbox_id", "draft_id"],
        },
    },
    {
        "name": "list_drafts",
        "description": "List all drafts in an inbox.",
        "input_schema": {
            "type": "object",
            "properties": {
                "inbox_id": {
                    "type": "string",
                    "description": "The inbox ID.",
                },
            },
            "required": ["inbox_id"],
        },
    },
]


# --- Tool execution ---

def _serialize(obj):
    """Convert SDK response objects to JSON-serializable dicts."""
    if hasattr(obj, "__dict__"):
        return {k: _serialize(v) for k, v in obj.__dict__.items() if not k.startswith("_")}
    if isinstance(obj, list):
        return [_serialize(i) for i in obj]
    if isinstance(obj, dict):
        return {k: _serialize(v) for k, v in obj.items()}
    return obj


def execute_tool(client: AgentMail, tool_name: str, tool_input: dict) -> str:
    """Execute an email tool and return the result as a JSON string."""
    try:
        result = _run_tool(client, tool_name, tool_input)
        return json.dumps(_serialize(result), indent=2, default=str)
    except Exception as e:
        return json.dumps({"error": str(e)})


def _run_tool(client: AgentMail, name: str, inp: dict):
    if name == "create_inbox":
        return client.inboxes.create(
            username=inp.get("username"),
            display_name=inp.get("display_name"),
        )

    if name == "list_inboxes":
        return client.inboxes.list()

    if name == "list_messages":
        return client.inboxes.messages.list(
            inbox_id=inp["inbox_id"],
            limit=inp.get("limit", 20),
        )

    if name == "read_message":
        return client.inboxes.messages.get(
            inbox_id=inp["inbox_id"],
            message_id=inp.get("message_id") or inp.get("id"),
        )

    if name == "send_email":
        return client.inboxes.messages.send(
            inbox_id=inp["inbox_id"],
            to=inp["to"],
            subject=inp["subject"],
            text=inp["text"],
            cc=inp.get("cc"),
            bcc=inp.get("bcc"),
        )

    if name == "reply_to_email":
        return client.inboxes.messages.reply(
            inbox_id=inp["inbox_id"],
            message_id=inp["message_id"],
            text=inp["text"],
            reply_all=inp.get("reply_all", False),
        )

    if name == "forward_email":
        return client.inboxes.messages.forward(
            inbox_id=inp["inbox_id"],
            message_id=inp["message_id"],
            to=inp["to"],
            text=inp.get("text"),
        )

    if name == "list_threads":
        return client.inboxes.threads.list(
            inbox_id=inp["inbox_id"],
            limit=inp.get("limit", 20),
        )

    if name == "read_thread":
        return client.inboxes.threads.get(
            inbox_id=inp["inbox_id"],
            thread_id=inp["thread_id"],
        )

    if name == "create_draft":
        return client.inboxes.drafts.create(
            inbox_id=inp["inbox_id"],
            to=inp["to"],
            subject=inp["subject"],
            text=inp["text"],
        )

    if name == "send_draft":
        return client.inboxes.drafts.send(
            inbox_id=inp["inbox_id"],
            draft_id=inp["draft_id"],
        )

    if name == "list_drafts":
        return client.inboxes.drafts.list(
            inbox_id=inp["inbox_id"],
        )

    return {"error": f"Unknown tool: {name}"}
