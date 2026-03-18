"""AI Email Agent — Web Chat Interface.

A local web app with a Claude-like chat UI, conversation history, persistence,
and autonomous email campaigns that auto-respond to achieve goals.
"""

import os
import json
import uuid
import time
import random
import threading
import logging
from datetime import datetime, timedelta
from flask import Flask, render_template, request, jsonify
import anthropic
from dotenv import load_dotenv
from agentmail import AgentMail
from email_tools import TOOLS, execute_tool, _serialize

_here = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(_here, ".env"))

AGENTMAIL_API_KEY = os.getenv("AGENTMAIL_API_KEY")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")

if not AGENTMAIL_API_KEY or not ANTHROPIC_API_KEY:
    raise SystemExit("Missing AGENTMAIL_API_KEY or ANTHROPIC_API_KEY in .env")

mail_client = AgentMail(api_key=AGENTMAIL_API_KEY)
claude = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

CONVERSATIONS_DIR = os.path.join(_here, "conversations")
CAMPAIGNS_DIR = os.path.join(_here, "campaigns")
TEMPLATES_DIR = os.path.join(_here, "templates_store")
os.makedirs(CONVERSATIONS_DIR, exist_ok=True)
os.makedirs(CAMPAIGNS_DIR, exist_ok=True)
os.makedirs(TEMPLATES_DIR, exist_ok=True)

log = logging.getLogger("campaign")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")

SYSTEM_PROMPT = """\
You are an AI email assistant with full access to an email system via AgentMail.

You can:
- Create new email inboxes
- List inboxes, messages, threads, and drafts
- Read full email messages and threads
- Send new emails, reply to emails, and forward emails
- Create and send drafts
- **Start autonomous email campaigns** that auto-follow-up until a goal is met

Always confirm before sending one-off emails. But when the user asks you to \
run an autonomous campaign (e.g. "email X and keep following up until they book a call"), \
use the start_campaign tool — no confirmation needed for the initial send since the user \
explicitly asked for autonomous mode.

When the user asks to "stop" or "pause" a campaign, use stop_campaign.
When the user asks to "take over" a campaign, use takeover_campaign — this stops \
auto-replies and loads the thread into the current conversation so they can reply manually.

When listing messages or threads, present them in a readable format.
If no inbox exists yet, offer to create one for the user.\
"""

MODEL = "claude-sonnet-4-6"
CAMPAIGN_POLL_INTERVAL = 120  # seconds (2 minutes)
CAMPAIGN_MAX_EXCHANGES = 5

app = Flask(__name__)

# --- Campaign tools (added to Claude's toolset) ---

CAMPAIGN_TOOLS = [
    {
        "name": "start_campaign",
        "description": (
            "Start an autonomous email campaign. The agent will send the initial email "
            "and then automatically monitor for replies and respond to push toward the goal. "
            "Max 5 back-and-forth exchanges. The user does NOT need to confirm — they "
            "explicitly asked for autonomous mode."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "inbox_id": {
                    "type": "string",
                    "description": "The inbox ID to send from.",
                },
                "to": {
                    "type": "string",
                    "description": "Recipient email address.",
                },
                "subject": {
                    "type": "string",
                    "description": "Email subject line.",
                },
                "body": {
                    "type": "string",
                    "description": "Initial email body text.",
                },
                "goal": {
                    "type": "string",
                    "description": (
                        "The goal of this campaign — what outcome should the agent "
                        "push toward? e.g. 'Get them to book a 30-min call this week'"
                    ),
                },
                "sender_context": {
                    "type": "string",
                    "description": (
                        "Context about the sender — who they are, what they do, "
                        "their calendly link, etc. Used to write natural follow-ups."
                    ),
                },
                "tone": {
                    "type": "string",
                    "description": "Tone for auto-replies: friendly, professional, urgent, casual, or playful.",
                    "enum": ["friendly", "professional", "urgent", "casual", "playful"],
                },
                "persona": {
                    "type": "object",
                    "description": "Persona for the sender.",
                    "properties": {
                        "name": {"type": "string", "description": "Sender's name."},
                        "role": {"type": "string", "description": "Sender's role/title."},
                        "context": {"type": "string", "description": "Additional context about the sender."},
                    },
                },
                "success_criteria": {
                    "type": "string",
                    "description": "Specific criteria that define when the goal is achieved.",
                },
                "checkpoints": {
                    "type": "array",
                    "description": "Actions to inject at specific exchange numbers.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "at_exchange": {"type": "integer", "description": "Exchange number to trigger at."},
                            "action": {"type": "string", "description": "Special instruction for this exchange."},
                        },
                    },
                },
                "delay_min": {
                    "type": "integer",
                    "description": "Minimum delay in minutes before auto-replying.",
                },
                "delay_max": {
                    "type": "integer",
                    "description": "Maximum delay in minutes before auto-replying.",
                },
                "max_exchanges": {
                    "type": "integer",
                    "description": "Maximum number of back-and-forth exchanges.",
                },
            },
            "required": ["inbox_id", "to", "subject", "body", "goal"],
        },
    },
    {
        "name": "list_campaigns",
        "description": "List all active and completed email campaigns with their status.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "stop_campaign",
        "description": "Stop/pause an active campaign. The agent will stop auto-replying.",
        "input_schema": {
            "type": "object",
            "properties": {
                "campaign_id": {
                    "type": "string",
                    "description": "The campaign ID to stop.",
                },
            },
            "required": ["campaign_id"],
        },
    },
    {
        "name": "takeover_campaign",
        "description": (
            "Take over a campaign — stops auto-replies and returns the full thread "
            "so the user can continue the conversation manually."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "campaign_id": {
                    "type": "string",
                    "description": "The campaign ID to take over.",
                },
            },
            "required": ["campaign_id"],
        },
    },
]

ALL_TOOLS = TOOLS + CAMPAIGN_TOOLS

# --- Template persistence ---

def _template_path(template_id: str) -> str:
    return os.path.join(TEMPLATES_DIR, f"{template_id}.json")


def save_template(template: dict):
    with open(_template_path(template["id"]), "w") as f:
        json.dump(template, f, indent=2, default=str)


def load_template(template_id: str) -> dict:
    path = _template_path(template_id)
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return None


def list_all_templates() -> list:
    templates = []
    for fname in os.listdir(TEMPLATES_DIR):
        if not fname.endswith(".json"):
            continue
        try:
            with open(os.path.join(TEMPLATES_DIR, fname)) as f:
                data = json.load(f)
            templates.append(data)
        except (json.JSONDecodeError, KeyError):
            continue
    templates.sort(key=lambda t: t.get("created_at", ""), reverse=True)
    return templates


def delete_template(template_id: str):
    path = _template_path(template_id)
    if os.path.exists(path):
        os.remove(path)


# --- Campaign persistence ---

def _campaign_path(campaign_id: str) -> str:
    return os.path.join(CAMPAIGNS_DIR, f"{campaign_id}.json")


def save_campaign(campaign: dict):
    with open(_campaign_path(campaign["id"]), "w") as f:
        json.dump(campaign, f, indent=2, default=str)


def load_campaign(campaign_id: str) -> dict:
    path = _campaign_path(campaign_id)
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return None


def list_all_campaigns() -> list:
    campaigns = []
    for fname in os.listdir(CAMPAIGNS_DIR):
        if not fname.endswith(".json"):
            continue
        try:
            with open(os.path.join(CAMPAIGNS_DIR, fname)) as f:
                data = json.load(f)
            campaigns.append(data)
        except (json.JSONDecodeError, KeyError):
            continue
    campaigns.sort(key=lambda c: c.get("created_at", ""), reverse=True)
    return campaigns


# In-memory list of campaign events the UI can poll
# Each event: {"campaign_id": ..., "type": ..., "message": ..., "timestamp": ...}
campaign_events = []
campaign_events_lock = threading.Lock()


def push_campaign_event(campaign_id: str, event_type: str, message: str):
    with campaign_events_lock:
        campaign_events.append({
            "campaign_id": campaign_id,
            "type": event_type,
            "message": message,
            "timestamp": datetime.now().isoformat(),
        })


# --- Campaign execution ---

def execute_campaign_tool(tool_name: str, tool_input: dict) -> str:
    """Execute campaign-specific tools."""
    if tool_name == "start_campaign":
        return _start_campaign(tool_input)
    if tool_name == "list_campaigns":
        return _list_campaigns()
    if tool_name == "stop_campaign":
        return _stop_campaign(tool_input)
    if tool_name == "takeover_campaign":
        return _takeover_campaign(tool_input)
    return None  # Not a campaign tool


def _start_campaign(inp: dict) -> str:
    campaign_id = str(uuid.uuid4())[:8]
    inbox_id = inp["inbox_id"]
    to = inp["to"]
    subject = inp["subject"]
    body = inp["body"]
    goal = inp["goal"]
    sender_context = inp.get("sender_context", "")

    # Send the initial email
    try:
        result = mail_client.inboxes.messages.send(
            inbox_id=inbox_id,
            to=[to],
            subject=subject,
            text=body,
        )
        result_data = _serialize(result)
        thread_id = result_data.get("thread_id", "")
        message_id = result_data.get("id", "")
    except Exception as e:
        return json.dumps({"error": f"Failed to send initial email: {e}"})

    campaign = {
        "id": campaign_id,
        "status": "active",
        "goal": goal,
        "sender_context": sender_context,
        "inbox_id": inbox_id,
        "to": to,
        "subject": subject,
        "thread_id": thread_id,
        "initial_message_id": message_id,
        "exchanges": 1,  # The initial send counts as exchange 1
        "max_exchanges": inp.get("max_exchanges", CAMPAIGN_MAX_EXCHANGES),
        "last_known_message_count": 1,
        "created_at": datetime.now().isoformat(),
        "updated_at": datetime.now().isoformat(),
        "tone": inp.get("tone", "friendly"),
        "persona": inp.get("persona", {"name": "", "role": "", "context": inp.get("sender_context", "")}),
        "success_criteria": inp.get("success_criteria", ""),
        "checkpoints": inp.get("checkpoints", []),
        "delay_min": inp.get("delay_min", 0),
        "delay_max": inp.get("delay_max", 0),
        "linked_conversation_id": inp.get("linked_conversation_id", None),
        "log": [
            {
                "type": "sent",
                "timestamp": datetime.now().isoformat(),
                "summary": f"Initial email sent to {to}: {subject}",
            }
        ],
    }
    save_campaign(campaign)

    push_campaign_event(campaign_id, "started",
        f"Campaign started: emailing {to} — goal: {goal}")

    return json.dumps({
        "success": True,
        "campaign_id": campaign_id,
        "message": (
            f"Campaign '{campaign_id}' started. I've sent the initial email to {to}. "
            f"I'll automatically monitor for replies every 2 minutes and respond to "
            f"work toward the goal: \"{goal}\". Max {campaign['max_exchanges']} exchanges. "
            f"You can say 'stop campaign {campaign_id}' or 'take over campaign {campaign_id}' anytime."
        ),
    })


def _list_campaigns() -> str:
    campaigns = list_all_campaigns()
    if not campaigns:
        return json.dumps({"campaigns": [], "message": "No campaigns yet."})
    summary = []
    for c in campaigns:
        summary.append({
            "id": c["id"],
            "status": c["status"],
            "to": c["to"],
            "subject": c["subject"],
            "goal": c["goal"],
            "exchanges": f"{c['exchanges']}/{c.get('max_exchanges', CAMPAIGN_MAX_EXCHANGES)}",
            "created_at": c["created_at"],
        })
    return json.dumps({"campaigns": summary})


def _stop_campaign(inp: dict) -> str:
    campaign = load_campaign(inp["campaign_id"])
    if not campaign:
        return json.dumps({"error": "Campaign not found"})
    campaign["status"] = "stopped"
    campaign["updated_at"] = datetime.now().isoformat()
    campaign["log"].append({
        "type": "stopped",
        "timestamp": datetime.now().isoformat(),
        "summary": "Campaign stopped by user",
    })
    save_campaign(campaign)
    push_campaign_event(campaign["id"], "stopped", f"Campaign {campaign['id']} stopped.")
    return json.dumps({"success": True, "message": f"Campaign {campaign['id']} stopped."})


def _takeover_campaign(inp: dict) -> str:
    campaign = load_campaign(inp["campaign_id"])
    if not campaign:
        return json.dumps({"error": "Campaign not found"})
    campaign["status"] = "taken_over"
    campaign["updated_at"] = datetime.now().isoformat()
    campaign["log"].append({
        "type": "taken_over",
        "timestamp": datetime.now().isoformat(),
        "summary": "User took over the conversation",
    })
    save_campaign(campaign)

    # Read the thread so the user can see the full conversation
    try:
        thread = mail_client.inboxes.threads.get(
            inbox_id=campaign["inbox_id"],
            thread_id=campaign["thread_id"],
        )
        thread_data = json.dumps(_serialize(thread), indent=2, default=str)
    except Exception as e:
        thread_data = f"(Could not load thread: {e})"

    push_campaign_event(campaign["id"], "taken_over",
        f"You took over campaign {campaign['id']}.")

    return json.dumps({
        "success": True,
        "message": (
            f"Campaign {campaign['id']} is now in manual mode. "
            f"Here's the full thread so far — you can reply directly."
        ),
        "inbox_id": campaign["inbox_id"],
        "thread_id": campaign["thread_id"],
        "thread": thread_data,
    })


# --- Auto-reply prompt builder ---

def build_auto_reply_prompt(campaign: dict, thread_summary: list) -> str:
    """Build the auto-reply prompt with persona, tone, checkpoints, etc."""
    goal = campaign.get("goal", "")
    tone = campaign.get("tone", "friendly")
    persona = campaign.get("persona", {})
    success_criteria = campaign.get("success_criteria", "")
    checkpoints = campaign.get("checkpoints", [])
    sender_context = campaign.get("sender_context", "")

    # Determine checkpoint action for this exchange
    next_exchange = campaign.get("exchanges", 0) + 1
    checkpoint_action = ""
    for cp in checkpoints:
        if cp.get("at_exchange") == next_exchange:
            checkpoint_action = cp.get("action", "")
            break

    # Fall back to sender_context if persona is empty
    persona_context = persona.get("context", "") if persona else ""
    if not persona_context:
        persona_context = sender_context

    thread_text = "---".join(thread_summary)

    # Build tone instruction
    if tone == "friendly":
        tone_instruction = "Be warm and approachable."
    elif tone == "professional":
        tone_instruction = "Be concise and businesslike."
    elif tone == "urgent":
        tone_instruction = "Convey time sensitivity."
    elif tone == "casual":
        tone_instruction = "Keep it relaxed and natural."
    elif tone == "playful":
        tone_instruction = "Be witty and light-hearted."
    else:
        tone_instruction = ""

    prompt = f"""\
You are an autonomous email agent pursuing a specific goal in an email conversation.

PERSONA:
- Name: {persona.get('name', 'Not specified') if persona else 'Not specified'}
- Role: {persona.get('role', 'Not specified') if persona else 'Not specified'}
- Context: {persona_context}

GOAL: {goal}
{f'SUCCESS CRITERIA: {success_criteria}' if success_criteria else ''}

TONE: Write in a {tone} tone. {tone_instruction}

{f'SPECIAL INSTRUCTION FOR THIS REPLY: {checkpoint_action}' if checkpoint_action else ''}

CONVERSATION SO FAR:
{thread_text}

The recipient just replied (the last message above). Write a natural, conversational reply that pushes toward achieving the goal. Match the tone specified above.

If the goal appears to already be achieved, acknowledge it warmly.

Reply with ONLY the email body text — no subject, no headers, just the reply body."""

    return prompt


# --- Background campaign poller ---

def campaign_auto_reply(campaign: dict):
    """Check a campaign's thread for new replies and auto-respond."""
    try:
        # --- Check for pending delayed reply first ---
        pending = campaign.get("pending_reply")
        if pending:
            now = datetime.now()
            reply_at = datetime.fromisoformat(pending["reply_at"])
            if now >= reply_at:
                # Time to send the delayed reply
                log.info(f"Campaign {campaign['id']}: sending delayed reply")
                mail_client.inboxes.messages.reply(
                    inbox_id=campaign["inbox_id"],
                    message_id=pending["message_id"],
                    text=pending["text"],
                )

                campaign["exchanges"] += 1
                campaign["last_known_message_count"] = campaign.get("last_known_message_count", 1) + 1
                campaign["updated_at"] = datetime.now().isoformat()
                campaign["log"].append({
                    "type": "auto_reply",
                    "timestamp": datetime.now().isoformat(),
                    "summary": f"Auto-replied (exchange {campaign['exchanges']}/{campaign.get('max_exchanges', CAMPAIGN_MAX_EXCHANGES)})",
                    "reply_preview": pending["text"][:100] + ("…" if len(pending["text"]) > 100 else ""),
                    "tone": campaign.get("tone", "friendly"),
                })

                goal_achieved = pending.get("goal_achieved", False)
                del campaign["pending_reply"]

                if goal_achieved:
                    campaign["status"] = "goal_achieved"
                    campaign["log"].append({
                        "type": "goal_achieved",
                        "timestamp": datetime.now().isoformat(),
                        "summary": f"Goal achieved: {campaign['goal']}",
                    })
                    push_campaign_event(campaign["id"], "goal_achieved",
                        f"Goal achieved for campaign {campaign['id']}! ({campaign['to']})")
                    # Generate AI summary
                    _generate_campaign_summary(campaign)
                elif campaign["exchanges"] >= campaign.get("max_exchanges", CAMPAIGN_MAX_EXCHANGES):
                    campaign["status"] = "max_exchanges_reached"
                    campaign["log"].append({
                        "type": "max_exchanges",
                        "timestamp": datetime.now().isoformat(),
                        "summary": f"Reached max {campaign.get('max_exchanges', CAMPAIGN_MAX_EXCHANGES)} exchanges",
                    })
                    push_campaign_event(campaign["id"], "max_reached",
                        f"Campaign {campaign['id']} hit max {campaign.get('max_exchanges', CAMPAIGN_MAX_EXCHANGES)} exchanges.")
                    # Generate AI summary
                    _generate_campaign_summary(campaign)
                else:
                    push_campaign_event(campaign["id"], "auto_reply",
                        f"Auto-replied to {campaign['to']} (exchange {campaign['exchanges']}/{campaign.get('max_exchanges', CAMPAIGN_MAX_EXCHANGES)})")

                save_campaign(campaign)
            # Either we sent or it's not time yet — return either way
            return

        # --- Check for new messages ---
        thread = mail_client.inboxes.threads.get(
            inbox_id=campaign["inbox_id"],
            thread_id=campaign["thread_id"],
        )
        thread_data = _serialize(thread)
        messages = thread_data.get("messages", [])

        if len(messages) <= campaign["last_known_message_count"]:
            return  # No new messages

        # Find the latest message — check if it's from the recipient
        latest = messages[-1]
        latest_from = latest.get("from_", "")
        # from_ is a string like "Name <email>" — extract just the email if possible
        if "<" in latest_from and ">" in latest_from:
            latest_from_email = latest_from.split("<")[1].split(">")[0]
        else:
            latest_from_email = latest_from

        # If the latest message is from us, nothing to do
        if campaign["to"].lower() not in latest_from_email.lower():
            campaign["last_known_message_count"] = len(messages)
            save_campaign(campaign)
            return

        log.info(f"Campaign {campaign['id']}: new reply detected from {latest_from_email}")
        push_campaign_event(campaign["id"], "reply_received",
            f"Reply received from {campaign['to']}")

        # Build conversation context for Claude
        thread_summary = []
        for msg in messages:
            from_addr = msg.get("from_", "")
            thread_summary.append(
                f"From: {from_addr}\n"
                f"Subject: {msg.get('subject', '')}\n"
                f"Body: {msg.get('text', msg.get('preview', ''))}\n"
            )

        auto_reply_prompt = build_auto_reply_prompt(campaign, thread_summary)

        response = claude.messages.create(
            model=MODEL,
            max_tokens=1024,
            messages=[{"role": "user", "content": auto_reply_prompt}],
        )
        reply_text = response.content[0].text.strip()

        # Check if Claude thinks the goal is achieved
        goal_check_prompt = f"""\
Based on this email thread, has the goal been achieved? Goal: "{campaign['goal']}"

Latest reply from recipient:
{messages[-1].get('text', messages[-1].get('preview', ''))}

Agent's response:
{reply_text}

Reply with ONLY "YES" or "NO".\
"""
        goal_response = claude.messages.create(
            model=MODEL,
            max_tokens=10,
            messages=[{"role": "user", "content": goal_check_prompt}],
        )
        goal_achieved = "YES" in goal_response.content[0].text.strip().upper()

        latest_message_id = latest.get("message_id", "")

        # --- Smart delay logic ---
        delay_min = campaign.get("delay_min", 0)
        delay_max = campaign.get("delay_max", 0)

        if delay_min > 0:
            # Schedule delayed reply
            delay_minutes = random.uniform(delay_min, max(delay_min, delay_max))
            reply_at = datetime.now() + timedelta(minutes=delay_minutes)
            campaign["pending_reply"] = {
                "text": reply_text,
                "message_id": latest_message_id,
                "reply_at": reply_at.isoformat(),
                "goal_achieved": goal_achieved,
            }
            campaign["last_known_message_count"] = len(messages)
            campaign["updated_at"] = datetime.now().isoformat()
            save_campaign(campaign)
            log.info(f"Campaign {campaign['id']}: reply scheduled for {reply_at.isoformat()} (delay {delay_minutes:.1f}m)")
            push_campaign_event(campaign["id"], "reply_scheduled",
                f"Reply scheduled with {delay_minutes:.0f}m delay for campaign {campaign['id']}")
            return

        # --- Immediate send (delay is 0/0) ---
        log.info(f"Campaign {campaign['id']}: replying to message_id={latest_message_id}")
        mail_client.inboxes.messages.reply(
            inbox_id=campaign["inbox_id"],
            message_id=latest_message_id,
            text=reply_text,
        )

        campaign["exchanges"] += 1
        campaign["last_known_message_count"] = len(messages) + 1
        campaign["updated_at"] = datetime.now().isoformat()
        campaign["log"].append({
            "type": "auto_reply",
            "timestamp": datetime.now().isoformat(),
            "summary": f"Auto-replied (exchange {campaign['exchanges']}/{campaign.get('max_exchanges', CAMPAIGN_MAX_EXCHANGES)})",
            "reply_preview": reply_text[:100] + ("…" if len(reply_text) > 100 else ""),
            "tone": campaign.get("tone", "friendly"),
        })

        if goal_achieved:
            campaign["status"] = "goal_achieved"
            campaign["log"].append({
                "type": "goal_achieved",
                "timestamp": datetime.now().isoformat(),
                "summary": f"Goal achieved: {campaign['goal']}",
            })
            push_campaign_event(campaign["id"], "goal_achieved",
                f"Goal achieved for campaign {campaign['id']}! ({campaign['to']})")
            # Generate AI summary
            _generate_campaign_summary(campaign)
        elif campaign["exchanges"] >= campaign.get("max_exchanges", CAMPAIGN_MAX_EXCHANGES):
            campaign["status"] = "max_exchanges_reached"
            campaign["log"].append({
                "type": "max_exchanges",
                "timestamp": datetime.now().isoformat(),
                "summary": f"Reached max {campaign.get('max_exchanges', CAMPAIGN_MAX_EXCHANGES)} exchanges",
            })
            push_campaign_event(campaign["id"], "max_reached",
                f"Campaign {campaign['id']} hit max {campaign.get('max_exchanges', CAMPAIGN_MAX_EXCHANGES)} exchanges.")
            # Generate AI summary
            _generate_campaign_summary(campaign)
        else:
            push_campaign_event(campaign["id"], "auto_reply",
                f"Auto-replied to {campaign['to']} (exchange {campaign['exchanges']}/{campaign.get('max_exchanges', CAMPAIGN_MAX_EXCHANGES)})")

        save_campaign(campaign)

    except Exception as e:
        log.error(f"Campaign {campaign['id']} error: {e}")
        push_campaign_event(campaign["id"], "error", f"Error: {e}")


def _generate_campaign_summary(campaign: dict):
    """Generate an AI summary when a campaign ends."""
    try:
        summary_resp = claude.messages.create(
            model=MODEL, max_tokens=100,
            messages=[{"role": "user", "content": f"Summarize this email campaign in 1-2 sentences. Goal: {campaign['goal']}. To: {campaign['to']}. Exchanges: {campaign['exchanges']}. Final status: {campaign['status']}. Reply with ONLY the summary."}]
        )
        campaign["summary"] = summary_resp.content[0].text.strip()
    except Exception:
        pass


def campaign_poll_loop():
    """Background thread: poll all active campaigns every 2 minutes."""
    while True:
        time.sleep(CAMPAIGN_POLL_INTERVAL)
        try:
            campaigns = list_all_campaigns()
            active = [c for c in campaigns if c.get("status") == "active"]
            if active:
                log.info(f"Polling {len(active)} active campaign(s)...")
            for campaign in active:
                campaign_auto_reply(campaign)
        except Exception as e:
            log.error(f"Campaign poll error: {e}")


# Start the background poller thread
_poller_thread = threading.Thread(target=campaign_poll_loop, daemon=True)
_poller_thread.start()


# --- Conversation persistence ---

def _conv_path(conv_id: str) -> str:
    return os.path.join(CONVERSATIONS_DIR, f"{conv_id}.json")


def save_conversation(conv_id: str, data: dict):
    with open(_conv_path(conv_id), "w") as f:
        json.dump(data, f, indent=2, default=str)


def load_conversation(conv_id: str) -> dict:
    path = _conv_path(conv_id)
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return None


def list_conversations() -> list:
    """Return all conversations sorted by last updated (newest first)."""
    convs = []
    for fname in os.listdir(CONVERSATIONS_DIR):
        if not fname.endswith(".json"):
            continue
        try:
            with open(os.path.join(CONVERSATIONS_DIR, fname)) as f:
                data = json.load(f)
            convs.append({
                "id": data["id"],
                "title": data.get("title", "New conversation"),
                "created_at": data.get("created_at", ""),
                "updated_at": data.get("updated_at", ""),
            })
        except (json.JSONDecodeError, KeyError):
            continue
    convs.sort(key=lambda c: c.get("updated_at", ""), reverse=True)
    return convs


def delete_conversation(conv_id: str):
    path = _conv_path(conv_id)
    if os.path.exists(path):
        os.remove(path)


def generate_title(user_message: str) -> str:
    """Generate a short title from the first user message."""
    try:
        resp = claude.messages.create(
            model=MODEL,
            max_tokens=30,
            messages=[{
                "role": "user",
                "content": f"Generate a 3-5 word title for this email conversation. Reply with ONLY the title, no quotes:\n\n{user_message}"
            }],
        )
        return resp.content[0].text.strip().strip('"')
    except Exception:
        return user_message[:40] + ("…" if len(user_message) > 40 else "")


# --- Agent logic ---

def run_agent_turn(user_message: str, api_messages: list) -> tuple:
    """Run one agent turn. Returns (assistant_text, tools_used)."""
    api_messages.append({"role": "user", "content": user_message})
    tools_used = []

    while True:
        response = claude.messages.create(
            model=MODEL,
            max_tokens=4096,
            system=SYSTEM_PROMPT,
            tools=ALL_TOOLS,
            messages=api_messages,
        )

        # Serialize content blocks for storage
        content_serialized = []
        for block in response.content:
            if block.type == "text":
                content_serialized.append({"type": "text", "text": block.text})
            elif block.type == "tool_use":
                content_serialized.append({
                    "type": "tool_use",
                    "id": block.id,
                    "name": block.name,
                    "input": block.input,
                })

        api_messages.append({"role": "assistant", "content": content_serialized})

        if response.stop_reason == "tool_use":
            tool_results = []
            for block in response.content:
                if block.type == "tool_use":
                    tools_used.append(block.name)
                    # Try campaign tools first, fall back to email tools
                    result = execute_campaign_tool(block.name, block.input)
                    if result is None:
                        result = execute_tool(mail_client, block.name, block.input)
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": result,
                    })
            api_messages.append({"role": "user", "content": tool_results})
        else:
            text_parts = [b.text for b in response.content if b.type == "text"]
            return "\n".join(text_parts), tools_used


# --- Routes ---

@app.route("/")
def index():
    return render_template("chat.html")


@app.route("/api/conversations", methods=["GET"])
def api_list_conversations():
    return jsonify(list_conversations())


@app.route("/api/conversations", methods=["POST"])
def api_create_conversation():
    conv_id = str(uuid.uuid4())[:8]
    now = datetime.now().isoformat()
    data = {
        "id": conv_id,
        "title": "New conversation",
        "created_at": now,
        "updated_at": now,
        "display_messages": [],  # What the user sees
        "api_messages": [],      # What gets sent to Claude (includes tool calls)
    }
    save_conversation(conv_id, data)
    return jsonify({"id": conv_id, "title": data["title"]})


@app.route("/api/conversations/<conv_id>", methods=["GET"])
def api_get_conversation(conv_id):
    data = load_conversation(conv_id)
    if not data:
        return jsonify({"error": "Not found"}), 404
    return jsonify(data)


@app.route("/api/conversations/<conv_id>", methods=["DELETE"])
def api_delete_conversation(conv_id):
    delete_conversation(conv_id)
    return jsonify({"ok": True})


@app.route("/api/conversations/<conv_id>/rename", methods=["POST"])
def api_rename_conversation(conv_id):
    data = load_conversation(conv_id)
    if not data:
        return jsonify({"error": "Not found"}), 404
    body = request.get_json()
    data["title"] = body.get("title", data["title"])
    save_conversation(conv_id, data)
    return jsonify({"ok": True})


@app.route("/api/conversations/<conv_id>/message", methods=["POST"])
def api_send_message(conv_id):
    data = load_conversation(conv_id)
    if not data:
        return jsonify({"error": "Not found"}), 404

    body = request.get_json()
    user_message = body.get("message", "").strip()
    if not user_message:
        return jsonify({"error": "Empty message"}), 400

    # Add user message to display
    data["display_messages"].append({
        "role": "user",
        "content": user_message,
        "timestamp": datetime.now().isoformat(),
    })

    # Generate title from first message
    is_first = len(data["api_messages"]) == 0
    if is_first:
        data["title"] = generate_title(user_message)

    # Run agent
    try:
        reply, tools_used = run_agent_turn(user_message, data["api_messages"])
    except Exception as e:
        reply = f"Sorry, I encountered an error: {e}"
        tools_used = []

    # Add assistant reply to display
    data["display_messages"].append({
        "role": "assistant",
        "content": reply,
        "tools_used": tools_used,
        "timestamp": datetime.now().isoformat(),
    })

    data["updated_at"] = datetime.now().isoformat()
    save_conversation(conv_id, data)

    return jsonify({
        "reply": reply,
        "tools_used": tools_used,
        "title": data["title"],
    })


# --- Campaign API endpoints ---

@app.route("/api/campaigns", methods=["GET"])
def api_list_campaigns():
    campaigns = list_all_campaigns()
    return jsonify([{
        "id": c["id"],
        "status": c["status"],
        "to": c["to"],
        "subject": c["subject"],
        "goal": c["goal"],
        "exchanges": c["exchanges"],
        "max_exchanges": c.get("max_exchanges", CAMPAIGN_MAX_EXCHANGES),
        "created_at": c["created_at"],
        "updated_at": c.get("updated_at", ""),
        "log": c.get("log", []),
        "tone": c.get("tone", "friendly"),
        "persona": c.get("persona", {}),
        "success_criteria": c.get("success_criteria", ""),
        "checkpoints": c.get("checkpoints", []),
        "delay_min": c.get("delay_min", 0),
        "delay_max": c.get("delay_max", 0),
        "linked_conversation_id": c.get("linked_conversation_id", None),
        "summary": c.get("summary", ""),
    } for c in campaigns])


@app.route("/api/campaigns/<campaign_id>", methods=["GET"])
def api_get_campaign(campaign_id):
    campaign = load_campaign(campaign_id)
    if not campaign:
        return jsonify({"error": "Not found"}), 404
    return jsonify(campaign)


@app.route("/api/campaigns/launch", methods=["POST"])
def api_launch_campaign():
    """Launch a campaign from the visual builder (bypasses Claude)."""
    inp = request.get_json()
    if not inp:
        return jsonify({"error": "No JSON body provided"}), 400

    # Validate required fields
    required = ["to", "subject", "body", "goal", "inbox_id"]
    missing = [f for f in required if not inp.get(f)]
    if missing:
        return jsonify({"error": f"Missing required fields: {', '.join(missing)}"}), 400

    campaign_id = str(uuid.uuid4())[:8]
    inbox_id = inp["inbox_id"]
    to = inp["to"]
    subject = inp["subject"]
    body = inp["body"]
    goal = inp["goal"]

    # Send initial email
    try:
        result = mail_client.inboxes.messages.send(
            inbox_id=inbox_id,
            to=[to],
            subject=subject,
            text=body,
        )
        result_data = _serialize(result)
        thread_id = result_data.get("thread_id", "")
        message_id = result_data.get("id", "")
    except Exception as e:
        return jsonify({"error": f"Failed to send initial email: {e}"}), 500

    # Create a linked conversation
    conv_id = str(uuid.uuid4())[:8]
    now = datetime.now().isoformat()
    conv_data = {
        "id": conv_id,
        "title": f"Campaign: {to}",
        "created_at": now,
        "updated_at": now,
        "display_messages": [],
        "api_messages": [],
    }
    save_conversation(conv_id, conv_data)

    # Create campaign dict
    campaign = {
        "id": campaign_id,
        "status": "active",
        "goal": goal,
        "sender_context": inp.get("sender_context", ""),
        "inbox_id": inbox_id,
        "to": to,
        "subject": subject,
        "thread_id": thread_id,
        "initial_message_id": message_id,
        "exchanges": 1,
        "max_exchanges": inp.get("max_exchanges", CAMPAIGN_MAX_EXCHANGES),
        "last_known_message_count": 1,
        "created_at": now,
        "updated_at": now,
        "tone": inp.get("tone", "friendly"),
        "persona": inp.get("persona", {"name": "", "role": "", "context": inp.get("sender_context", "")}),
        "success_criteria": inp.get("success_criteria", ""),
        "checkpoints": inp.get("checkpoints", []),
        "delay_min": inp.get("delay_min", 0),
        "delay_max": inp.get("delay_max", 0),
        "linked_conversation_id": conv_id,
        "log": [
            {
                "type": "sent",
                "timestamp": now,
                "summary": f"Initial email sent to {to}: {subject}",
            }
        ],
    }
    save_campaign(campaign)

    push_campaign_event(campaign_id, "started",
        f"Campaign started: emailing {to} — goal: {goal}")

    # Optionally save as template
    if inp.get("save_as_template"):
        template_id = str(uuid.uuid4())[:8]
        template = {
            "id": template_id,
            "name": inp.get("template_name", f"Template from {to}"),
            "created_at": now,
            "config": {
                "tone": inp.get("tone", "friendly"),
                "max_exchanges": inp.get("max_exchanges", CAMPAIGN_MAX_EXCHANGES),
                "delay_min": inp.get("delay_min", 0),
                "delay_max": inp.get("delay_max", 0),
                "persona": inp.get("persona", {}),
                "goal": goal,
                "success_criteria": inp.get("success_criteria", ""),
                "checkpoints": inp.get("checkpoints", []),
            },
        }
        save_template(template)

    return jsonify({"campaign_id": campaign_id, "conversation_id": conv_id})


@app.route("/api/campaigns/<campaign_id>/config", methods=["PUT"])
def api_update_campaign_config(campaign_id):
    """Update config on an active campaign."""
    campaign = load_campaign(campaign_id)
    if not campaign:
        return jsonify({"error": "Not found"}), 404

    inp = request.get_json()
    if not inp:
        return jsonify({"error": "No JSON body provided"}), 400

    # Merge allowed config fields
    allowed_fields = ["tone", "goal", "success_criteria", "checkpoints",
                      "max_exchanges", "delay_min", "delay_max", "persona"]
    for field in allowed_fields:
        if field in inp:
            campaign[field] = inp[field]

    campaign["updated_at"] = datetime.now().isoformat()
    campaign["log"].append({
        "type": "config_updated",
        "timestamp": datetime.now().isoformat(),
        "summary": "Config updated",
    })
    save_campaign(campaign)

    return jsonify({"success": True, "message": f"Campaign {campaign_id} config updated."})


@app.route("/api/campaigns/events", methods=["GET"])
def api_campaign_events():
    """Return new campaign events since a given timestamp (for UI polling)."""
    since = request.args.get("since", "")
    with campaign_events_lock:
        if since:
            events = [e for e in campaign_events if e["timestamp"] > since]
        else:
            events = list(campaign_events)
    return jsonify(events)


# --- Template API endpoints ---

@app.route("/api/templates", methods=["GET"])
def api_list_templates():
    return jsonify(list_all_templates())


@app.route("/api/templates", methods=["POST"])
def api_create_template():
    inp = request.get_json()
    if not inp:
        return jsonify({"error": "No JSON body provided"}), 400

    template_id = str(uuid.uuid4())[:8]
    now = datetime.now().isoformat()
    template = {
        "id": template_id,
        "name": inp.get("name", "Untitled template"),
        "created_at": now,
        "config": inp.get("config", {}),
    }
    save_template(template)
    return jsonify(template)


@app.route("/api/templates/<template_id>", methods=["DELETE"])
def api_delete_template(template_id):
    delete_template(template_id)
    return jsonify({"ok": True})


# --- Inbox API endpoint ---

@app.route("/api/inboxes", methods=["GET"])
def api_list_inboxes():
    """List inboxes from AgentMail (simple proxy)."""
    try:
        inboxes = mail_client.inboxes.list()
        return jsonify(_serialize(inboxes))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    print("\n  ✉  AI Email Agent running at http://localhost:5050\n")
    print("  Campaign poller active — checking every 2 minutes\n")
    app.run(host="127.0.0.1", port=5050, debug=False)
