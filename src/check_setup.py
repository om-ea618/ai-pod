import os

import anthropic
from dotenv import load_dotenv

load_dotenv()  # reads ANTHROPIC_API_KEY from .env

if not os.getenv("ANTHROPIC_API_KEY"):
    raise SystemExit("No ANTHROPIC_API_KEY found. Check your .env file.")

client = anthropic.Anthropic()
resp = client.messages.create(
    model="claude-haiku-5-5",
    max_tokens=20,
    messages=[{"role": "user", "content": "Reply with exactly: setup ok"}],
)

print(resp.content[0].text)
print(f"tokens: {resp.usage.input_tokens} in / {resp.usage.output_tokens} out")
