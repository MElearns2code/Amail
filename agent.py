"""AI Email Agent — Claude + AgentMail.

An interactive CLI agent that can manage email through natural language.
"""

import os
import json
import anthropic
from dotenv import load_dotenv
from agentmail import AgentMail
from email_tools import TOOLS, execute_tool

load_dotenv()

AGENTMAIL_API_KEY = os.getenv("AGENTMAIL_API_KEY")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")

if not AGENTMAIL_API_KEY:
    raise SystemExit("Missing AGENTMAIL_API_KEY in .env file")
if not ANTHROPIC_API_KEY:
    raise SystemExit("Missing ANTHROPIC_API_KEY in .env file")

mail_client = AgentMail(api_key=AGENTMAIL_API_KEY)
claude = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

SYSTEM_PROMPT = """\
You are an AI email assistant with full access to an email system via AgentMail.

You can:
- Create new email inboxes
- List inboxes, messages, threads, and drafts
- Read full email messages and threads
- Send new emails, reply to emails, and forward emails
- Create and send drafts

When the user asks you to do something with email, use the tools available to you.
Always confirm before sending emails — summarize who you're sending to, the subject, \
and body, then ask the user to confirm before calling send_email.

When listing messages or threads, present them in a readable format with sender, \
subject, and a snippet.

If no inbox exists yet, offer to create one for the user.\
"""

MODEL = "claude-sonnet-4-20250514"


def run_agent():
    """Main agent loop with multi-turn conversation and tool use."""
    messages = []

    print("=" * 60)
    print("  AI Email Agent  (Claude + AgentMail)")
    print("  Type 'quit' or 'exit' to stop.")
    print("=" * 60)
    print()

    while True:
        try:
            user_input = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            break

        if not user_input:
            continue
        if user_input.lower() in ("quit", "exit"):
            print("Goodbye!")
            break

        messages.append({"role": "user", "content": user_input})

        # Agent loop: keep calling Claude until no more tool use
        while True:
            response = claude.messages.create(
                model=MODEL,
                max_tokens=4096,
                system=SYSTEM_PROMPT,
                tools=TOOLS,
                messages=messages,
            )

            # Collect assistant content blocks
            assistant_content = response.content
            messages.append({"role": "assistant", "content": assistant_content})

            # Print any text blocks
            for block in assistant_content:
                if block.type == "text":
                    print(f"\nAgent: {block.text}")

            # If the model wants to use tools, execute them
            if response.stop_reason == "tool_use":
                tool_results = []
                for block in assistant_content:
                    if block.type == "tool_use":
                        print(f"\n  [Using tool: {block.name}]")
                        result = execute_tool(mail_client, block.name, block.input)
                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": result,
                        })
                messages.append({"role": "user", "content": tool_results})
                # Continue the loop so Claude can process tool results
            else:
                # No more tool calls — done with this turn
                break

        print()


if __name__ == "__main__":
    run_agent()
