# Resume File Assistant

A small Python project where an LLM uses file tools to work with resume files. You ask a question in plain English, the model decides which tool to call, the program runs it, and the model answers from the real file contents. The LLM is reached through [OpenRouter](https://openrouter.ai), so you can pick almost any model that supports tool calling.

## Files

| File | What it does |
|------|--------------|
| `fs_tools.py` | The 4 tools: `read_file`, `list_files`, `write_file`, `search_in_file` |
| `llm_file_assistant.py` | Chat program that connects the tools to the LLM (OpenRouter) |
| `resumes/` | 8 dummy resumes (4 txt, 2 pdf, 2 docx) |
| `.env.example` | Sample settings file, copy it to `.env` |

## Setup

You need Python 3.10 or newer.

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Copy the sample env file and put your OpenRouter key in it (create a key at https://openrouter.ai/keys):

```powershell
copy .env.example .env
```

Then open `.env` and fill in `OPENROUTER_API_KEY=`. The `.env` file is in `.gitignore`, so it won't be committed. You can also set the key with `$env:OPENROUTER_API_KEY = "..."` instead.

## Usage

Chat mode:

```powershell
python llm_file_assistant.py
```

One question and exit:

```powershell
python llm_file_assistant.py "Find resumes mentioning Python experience"
```

Example questions:

- Read all resumes in the resumes folder
- Find resumes mentioning Python experience
- Create a summary file for resume_john_doe.pdf
- Which candidates have DevOps experience? Only look at the txt files.

While it runs you will see lines like `[tool] read_file({"filepath": "resumes/resume_john_doe.pdf"})`. Those are the tool calls the model asked for. Summaries are saved in `summaries/`.

The default model is `openai/gpt-4o-mini`. To use a different one, change `OPENROUTER_MODEL` in `.env` to another OpenRouter model id (it must support tool calling), for example `openai/gpt-4o`.

## The tools

| Tool | Arguments | Returns |
|------|-----------|---------|
| `read_file` | `filepath` | `{success, content, metadata}` (type, size, modified, words, pages) |
| `list_files` | `directory`, `extension` (optional) | list of `{name, size_bytes, modified}` |
| `write_file` | `filepath`, `content` | `{success, bytes_written, overwritten}` |
| `search_in_file` | `filepath`, `keyword` | `{success, match_count, matches[{line_number, line, context}]}` |

Notes:

- Tools never crash. Errors come back as `{"success": false, "error": "..."}` so the model can read them.
- Tools can only touch files inside the project folder.
- `write_file` only writes text files (`.txt`, `.md`), so it cannot overwrite a PDF or DOCX resume.
- Scanned PDFs have no text layer, so `read_file` reports an error for them.

## How the tool calling works

1. The program sends your question and the tool descriptions to the model.
2. If the model wants a tool it replies with the tool name and arguments.
3. The program runs the Python function and sends the result back.
4. This repeats until the model replies with a normal answer (max 15 rounds).

The loop is in `ask_llm()` in `llm_file_assistant.py`. OpenRouter uses the same API format as OpenAI, so the code uses the `openai` package with `base_url` set to OpenRouter.

## Limits

- Only PDF, TXT and DOCX are supported.
- Long resumes are cut at 30,000 characters when sent back to the model.
- The sample resumes are made up.
