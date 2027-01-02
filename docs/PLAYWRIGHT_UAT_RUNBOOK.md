# Playwright UAT Runbook (Antigravity 2.0 & CI)

Playwright is connected locally via the Playwright CLI + agent skill (recommended), the built-in `/browser` subagent, or optional local Playwright MCP — because Antigravity 2.0 is a standalone desktop app without a VS Code extensions panel or Marketplace Playwright plugin.

- **Mocked UI UAT suite (`v2.2.0` Slice 7):** Tracked in GitHub Issue `#69` (`frontend/tests/e2e/ingestion-uat.spec.ts` wired into `.github/workflows/ci.yml`).
- **Live 3-note smoke test (`v3.0.0` Slice 4):** Tracked in GitHub Issue `#79`.

---

## 1. Choosing the Right Option in Antigravity 2.0

| Option | How to Set Up | Best Use | Quota Impact |
|---|---|---|---|
| **Playwright CLI + Agent Skill (Recommended)** | Install `@playwright/cli` and add the skill to `.agents/skills/playwright-cli` | Generate and update repeatable `.spec.ts` UAT files | Low (skill loads on demand; no heavy MCP snapshots) |
| **Built-in `/browser` Subagent** | Built into Antigravity 2.0 | Quick live visual smoke checks and screenshot capture | Medium to high (uses agent turns) |
| **Local Playwright MCP (`@playwright/mcp`)** | Add under **Customizations -> Installed -> MCP Servers** (`mcp_config.json`) | Interactive browser debugging when CLI is not enough | High if left enabled across normal chats |

> **Note on Remote Agents:** Local Playwright CLI and local Playwright MCP run on your machine and do not carry over to cloud remote agents.

---

## 2. Two-Layer UAT Strategy

| Layer | How It Runs | What It Checks | Cadence |
|---|---|---|---|
| **Mocked UI UAT (90%)** | Playwright intercepts API routes with `page.route()` and returns fixed JSON fixtures. | `NoteImportModal`, `DiffPreviewPanel` (with `sourceQuote` & selective accept/reject), apply/reject, `ERR_STALE_SNAPSHOT`, and 1-click Undo. | Every commit in CI and locally (`npx playwright test`). |
| **Live Smoke UAT (10%)** | Playwright runs 3 fixed synthetic notes against real local FastAPI and Ollama. | End-to-end extraction, schema parsing, latency, and database writes. | Weekly or after prompt/model changes (`v3.0.0` `#79`). |

---

## 3. Setup Options

### Setup 1 (Recommended): Playwright CLI + Agent Skill
Requires Node.js 20 or newer (project uses Node 24). Run from the repository root:

```bash
npm install -g @playwright/cli@latest
playwright-cli install --skills=agents
playwright-cli install-browser
```

Start a new Antigravity 2.0 conversation in this repository so it discovers `.agents/skills/playwright-cli`.

### Setup 2 (Built-In): Lock Down `/browser` Permissions *(Manual Owner Setting)*
Before running live checks with `/browser`:
1. Open **Settings** in the Antigravity 2.0 desktop app.
2. Open **Browser Actuation Rules** (`Allow`, `Ask`, `Deny`).
3. Allow only `localhost` and `127.0.0.1`.
4. Keep external sites on `Ask` or `Deny` so the agent cannot browse signed-in accounts.
5. If connecting to Google Chrome instead of the built-in browser, open `chrome://inspect/#remote-debugging` in Chrome 144+ and approve the prompt manually.

### Setup 3 (Optional): Local Playwright MCP
Enable only when interactive DOM inspection is needed beyond Playwright CLI. Add under `~/.gemini/config/mcp_config.json` (or `.agents/mcp_config.json` for project-only scope):

```json
{
  "mcpServers": {
    "playwright": {
      "command": "npx",
      "args": ["-y", "@playwright/mcp@latest"]
    }
  }
}
```

Save, restart Antigravity 2.0, and **disable the `playwright` MCP server when idle** so tool definitions do not crowd context.

---

## 4. Ready-to-Use Prompts

### Prompt A: Generate Mocked UAT Suite (Uses Playwright CLI Skill)

```text
Use the playwright-cli skill to inspect the running FamilyTree app at http://localhost:5173 and create a mocked Playwright TypeScript test suite in frontend/tests/e2e/ingestion-uat.spec.ts.

Rules:
- Use page.route() to mock backend extraction, apply, reject, and undo responses with deterministic JSON fixtures. Do not call live Ollama.
- Cover five flows: NoteImportModal submission, DiffPreviewPanel review with sourceQuote and selective accept/reject, apply and reject outcomes, ERR_STALE_SNAPSHOT handling, and 1-click undo.
- Use getByRole() and getByLabel() locators instead of brittle CSS selectors.
- Stop after writing the test file and running `cd frontend && npm run test:e2e` once to confirm it passes.
```

### Prompt B: Bounded `/browser` Live Smoke Check

```text
/browser Open http://localhost:5173 and verify the NoteImportModal and DiffPreviewPanel live flow using one short synthetic test note.

Stop conditions:
- Stop as soon as DiffPreviewPanel displays at least one extracted proposal and you capture one screenshot.
- Do not click Apply or modify saved graph data.
- Stop immediately if the page state does not change after two attempts, and report the console error.
```

---

## 5. Zero-Quota Local Commands (No AI Used)

```bash
cd frontend

# Run mocked UAT suite headless (same command as CI)
npm run test:e2e

# Open Playwright's local visual test runner
npx playwright test --ui

# View HTML failure report and traces
npx playwright show-report
```

---

## 6. Safety & Quality Checklist

- [ ] Confirm `Browser Actuation Rules` restrict `/browser` to `localhost` and `127.0.0.1`.
- [ ] Use `getByRole()` / `getByLabel()` locators instead of brittle CSS selectors.
- [ ] Review every generated assertion so existing bugs are not codified as expected behavior.
- [ ] Break one UI rule on a temporary branch to prove the generated test actually fails.
- [ ] Perform a 15-minute manual UAT check for layout clarity and user feel before major releases (`v2.2.0`, `v3.0.0`).
- [ ] Disable Playwright MCP when not actively writing or debugging browser tests.
