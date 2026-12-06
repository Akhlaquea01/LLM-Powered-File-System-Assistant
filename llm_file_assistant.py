"""
Chat assistant that lets an LLM (through OpenRouter) use the tools from fs_tools.py.

    python llm_file_assistant.py                      # chat
    python llm_file_assistant.py "List the resumes"   # one question
"""

import json
import os
import sys

import openai
from dotenv import load_dotenv
from openai import OpenAI

import fs_tools

load_dotenv()

MODEL = os.environ.get("OPENROUTER_MODEL", "openai/gpt-4o-mini")
BASE_URL = "https://openrouter.ai/api/v1"
MAX_STEPS = 15
MAX_TOOL_RESULT_CHARS = 30000

SYSTEM_PROMPT = """You are a helpful assistant that works with resume files.

The resume files are in the "resumes" folder (PDF, TXT and DOCX).
Save any files you create (summaries, reports) in the "summaries" folder.

Use the tools to look at the real files, never guess what is in a resume.
Say which file each fact came from. If a tool returns an error, tell the user."""


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a resume file (.pdf, .txt or .docx) and return its text and metadata.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filepath": {
                        "type": "string",
                        "description": "Path to the file, e.g. 'resumes/resume_john_doe.pdf'",
                    }
                },
                "required": ["filepath"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List the files in a folder with size and modified date. Can filter by extension.",
            "parameters": {
                "type": "object",
                "properties": {
                    "directory": {"type": "string", "description": "Folder to list, e.g. 'resumes'"},
                    "extension": {"type": "string", "description": "Optional filter, e.g. '.pdf'"},
                },
                "required": ["directory"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Write text to a .txt or .md file. Creates folders if needed and overwrites existing files.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filepath": {
                        "type": "string",
                        "description": "Where to save, e.g. 'summaries/john_doe_summary.txt'",
                    },
                    "content": {"type": "string", "description": "Text to write"},
                },
                "required": ["filepath", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_in_file",
            "description": (
                "Search one file for a keyword (case-insensitive). Returns each matching "
                "line with the lines around it. Works on pdf, txt and docx."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "filepath": {"type": "string", "description": "File to search"},
                    "keyword": {"type": "string", "description": "Word or phrase, e.g. 'Python'"},
                },
                "required": ["filepath", "keyword"],
            },
        },
    },
]

TOOL_FUNCTIONS = {
    "read_file": fs_tools.read_file,
    "list_files": fs_tools.list_files,
    "write_file": fs_tools.write_file,
    "search_in_file": fs_tools.search_in_file,
}


def run_tool(name, arguments):
    """Run one tool. `arguments` is the JSON string the model sent."""
    func = TOOL_FUNCTIONS.get(name)
    try:
        tool_input = json.loads(arguments or "{}")
    except json.JSONDecodeError:
        tool_input = None

    if func is None:
        result = {"success": False, "error": f"Unknown tool '{name}'"}
    elif not isinstance(tool_input, dict):
        result = {"success": False, "error": "Arguments were not valid JSON"}
    else:
        try:
            result = func(**tool_input)
        except TypeError as e:
            result = {"success": False, "error": f"Bad arguments: {e}"}

    text = json.dumps(result, indent=2)
    if len(text) > MAX_TOOL_RESULT_CHARS:
        text = text[:MAX_TOOL_RESULT_CHARS] + "\n...[cut, result too long]"
    return text


def ask_llm(client, messages):
    """Keep calling the model and running its tools until it gives a text answer."""
    for _ in range(MAX_STEPS):
        response = client.chat.completions.create(
            model=MODEL,
            max_tokens=4000,
            tools=TOOLS,
            messages=[{"role": "system", "content": SYSTEM_PROMPT}] + messages,
        )
        message = response.choices[0].message

        # save the model's turn (rebuilt by hand so we only resend standard fields)
        turn = {"role": "assistant", "content": message.content or ""}
        if message.tool_calls:
            turn["tool_calls"] = [
                {
                    "id": call.id,
                    "type": "function",
                    "function": {"name": call.function.name, "arguments": call.function.arguments},
                }
                for call in message.tool_calls
            ]
        messages.append(turn)

        if not message.tool_calls:
            return message.content or ""

        for call in message.tool_calls:
            print(f"  [tool] {call.function.name}({call.function.arguments})")
            messages.append({
                "role": "tool",
                "tool_call_id": call.id,
                "content": run_tool(call.function.name, call.function.arguments),
            })

    return "Stopped: too many tool calls in a row."


def ask_safely(client, messages):
    """Same as ask_llm but prints errors instead of crashing. Returns None on error."""
    history_size = len(messages)
    try:
        return ask_llm(client, messages)
    except openai.AuthenticationError:
        print("Authentication failed. Check your OPENROUTER_API_KEY (see README).")
    except openai.APIError as e:
        print(f"API error: {e}")
    del messages[history_size:]
    return None


def main():
    api_key = os.environ.get("OPENROUTER_API_KEY")
    if not api_key:
        print("No API key found. Set OPENROUTER_API_KEY first (see README).")
        sys.exit(1)

    client = OpenAI(base_url=BASE_URL, api_key=api_key)
    messages = []

    if len(sys.argv) > 1:
        messages.append({"role": "user", "content": " ".join(sys.argv[1:])})
        answer = ask_safely(client, messages)
        if answer is None:
            sys.exit(1)
        print(answer)
        return

    print(f"Resume File Assistant (model: {MODEL})")
    print("Ask about the files in the resumes folder. Type 'quit' to exit.\n")

    while True:
        try:
            question = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if question.lower() in ("quit", "exit", "q"):
            break
        if not question:
            continue

        messages.append({"role": "user", "content": question})
        answer = ask_safely(client, messages)
        if answer is not None:
            print(f"\nAssistant: {answer}\n")


if __name__ == "__main__":
    main()
