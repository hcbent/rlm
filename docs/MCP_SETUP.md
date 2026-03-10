# Using RLM as an MCP server (all projects)

With the **Model Context Protocol (MCP)** server, Claude (in Cursor or Claude Desktop) can use the RLM context engine in **any project**—no need to copy bdw-rlm into each repo. You add the server once; then every session can call **get_context** and **record_feedback** for the current workspace.

## 1. Install bdw-rlm

From this repo:

```bash
cd /path/to/bdw-rlm
pip install -e .
```

Or install from Git (after pushing):

```bash
pip install 'bdw-rlm @ git+https://github.com/wortmanb/bdw-rlm.git'
```

## 2. Add the MCP server in Cursor

Cursor configures MCP via **Tools & MCP** in Settings. You can add RLM in one of two ways.

### Option A: Edit `mcp.json` (recommended)

Create or edit `mcp.json` in one of these locations:

- **Global (all projects):** `~/.cursor/mcp.json`
- **This project only:** `.cursor/mcp.json` in the project root (commit to share with the team)

Add the RLM server using a `command` and `args`:

**If bdw-rlm is installed** (e.g. `pip install -e .` from the repo):

```json
{
  "mcpServers": {
    "rlm": {
      "command": "python",
      "args": ["-m", "context_engine.mcp_server"]
    }
  }
}
```

**If you're running from the repo without installing** (replace with your actual bdw-rlm path):

```json
{
  "mcpServers": {
    "rlm": {
      "command": "bash",
      "args": ["-c", "cd /path/to/bdw-rlm && python -m context_engine.mcp_server"]
    }
  }
}
```

Save the file, then **restart Cursor** so the server is loaded. RLM tools will appear for Agent in chat.

### Option B: Settings UI

1. Open **Cursor Settings** (Mac: **Cmd + Shift + J** / Windows/Linux: **Ctrl + Shift + J**).
2. Go to **Tools & MCP** in the sidebar.
3. Click **Add new MCP server** (or equivalent) and configure:
   - **Name:** e.g. `rlm`
   - **Type:** command (local)
   - **Command:** the executable, e.g. `python`
   - **Args:** e.g. `-m`, `context_engine.mcp_server` (if the UI supports separate args)

If the UI only has a single command field, try: `python -m context_engine.mcp_server`. Restart Cursor after saving.

## 3. How Claude uses it

- **get_context(query, repo_path, max_tokens?)**  
  Call this when the user asks about code. Pass:
  - `query`: the user’s question or task.
  - `repo_path`: the **full path to the current project root** (e.g. the workspace folder in Cursor).  
  The tool returns a single string: file tree, import hints, and relevant code. Use that as the code context when answering.

- **record_feedback(response, repo_path)**  
  After replying, call this with the model’s response and the same `repo_path` so the engine can learn which context was useful.

The agent must pass `repo_path` (e.g. workspace path); the server does not assume a fixed project.

## 4. Claude Desktop

Same idea: in Claude Desktop’s MCP config, add a server with the same command:

```json
{
  "mcpServers": {
    "rlm": {
      "command": "python",
      "args": ["-m", "context_engine.mcp_server"]
    }
  }
}
```

If Python isn’t on PATH, use the full path to your Python or a venv executable.

## 5. Troubleshooting

- **“No module named 'context_engine'”**  
  Install the package: `pip install -e .` from the bdw-rlm repo, or use the `command`/`args` form that runs from the repo directory (e.g. `bash -c "cd /path/to/bdw-rlm && python -m context_engine.mcp_server"`).

- **“No module named 'mcp'”**  
  Install deps: `pip install mcp` or `pip install -e .` (mcp is in the project’s dependencies).

- **Tools don’t appear**  
  Restart Cursor fully after changing `mcp.json` or Tools & MCP settings. Confirm the server runs in a terminal: `python -m context_engine.mcp_server` (it will block on stdin; that’s expected).

- **Inspect MCP in Cursor**  
  Open **Settings** (Cmd + Shift + J / Ctrl + Shift + J) → **Tools & MCP** to enable/disable servers. Open the **Output** panel (Cmd + Shift + U / Ctrl + Shift + U), choose **MCP Logs**, to see server output and errors.

## Alternative: no MCP (CLI + global rule)

If you prefer not to use MCP, you can still use RLM in any project via the CLI and a **global Cursor rule**:

1. Install bdw-rlm once: `pip install -e /path/to/bdw-rlm`.
2. Add a **global rule** in Cursor (Settings → Rules for AI → Global rules) that tells the agent: when the user asks about code, run  
   `python /path/to/bdw-rlm/cli.py '<user question>' --repo <workspace root>`  
   and use the command output as the code context. Replace `/path/to/bdw-rlm` with your real path; the agent must use the current workspace root for `--repo`.
3. The agent runs the CLI, gets the RLM context, and answers from that. There are no tools; the agent just runs the command when needed.

MCP is recommended so the agent can call **get_context** and **record_feedback** as tools and pass the workspace path explicitly.
