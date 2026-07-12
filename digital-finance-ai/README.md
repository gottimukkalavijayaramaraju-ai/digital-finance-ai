# Digital Finance AI — Base Project

A personal finance app where the primary interface is a **chat box**. Ask
natural-language questions or give commands, and the app answers using your
real transaction data — no external AI service required to run it.

## Features

- **Chat-driven interface** — log transactions and ask questions in plain
  English:
  - `spent 500 on groceries`
  - `what's my balance?`
  - `how much did I spend on food?`
  - `set food budget to 6000`
  - `am I over budget?`
  - `give me savings advice`
- **Rule-based intent engine** (`interpret()` in `app.py`) — parses each
  message into an intent + entities, fully offline.
- **Optional LLM upgrade** — unmatched messages can be routed to the real
  Claude API for open-ended conversation (see below).
- **Dashboard** — balance, monthly income/expenses, category breakdown,
  transaction list — alongside the chat panel.
- **Auto-categorization** — transactions typed in chat or added via the API
  are automatically categorized by keyword.

## Stack
- Backend: Python + Flask
- Storage: SQLite (file-based, zero setup)
- Frontend: Plain HTML/CSS/JS (no build step)

## Setup

```bash
cd digital-finance-ai
pip install -r requirements.txt
python app.py
```

Open **http://127.0.0.1:5000**. `finance.db` is created automatically.

## Project structure

```
digital-finance-ai/
├── app.py              # Flask app: routes, DB, intent engine, finance logic
├── ai_client.py         # Optional Claude API integration for open-ended chat
├── requirements.txt
├── templates/
│   └── index.html       # Chat + dashboard UI
└── static/
    ├── style.css
    └── script.js         # Chat handling, dashboard rendering
```

## How the "AI" works

1. **`interpret(message)`** — matches the incoming message against regex/
   keyword patterns to classify it into an intent (`balance`,
   `spend_by_category`, `add_transaction`, `set_budget`, `savings_advice`,
   `budget_status`, `summary`, `greeting`, or `unknown`) and extracts
   entities (amount, category, description).
2. **`generate_reply(message)`** — takes the parsed intent, pulls the
   relevant numbers from SQLite, and composes a grounded natural-language
   answer. Nothing is hallucinated — every number comes straight from your
   data.
3. **Fallback to Claude (optional)** — if the intent is `unknown` and
   `ANTHROPIC_API_KEY` is set, the message plus the current month's finance
   summary is sent to Claude via `ai_client.py` for a free-form answer.

### Enabling the real LLM fallback

```bash
pip install anthropic
export ANTHROPIC_API_KEY=sk-ant-...   # your key
python app.py
```

With no key set, the app runs fully offline using only the rule-based
engine — this is the default "simple base" mode.

## Where to extend this next

- Replace the regex-based `interpret()` entirely with a Claude tool-use call
  (function calling) so intent classification itself is LLM-powered.
- Add recurring transaction / subscription detection.
- Add multi-turn chat memory so the assistant can handle follow-ups like
  "and what about last month?".
- Connect a real bank feed (Plaid-style) instead of manual/chat entry.
- Add authentication for multi-user support.

## API endpoints

| Method | Path                     | Purpose                                 |
|--------|---------------------------|-------------------------------------------|
| POST   | `/api/chat`               | Send a chat message, get an AI reply      |
| GET    | `/api/chat/history`       | Full chat history                          |
| GET    | `/api/transactions`       | List all transactions                      |
| POST   | `/api/transactions`       | Add a transaction                          |
| DELETE | `/api/transactions/<id>`  | Delete a transaction                       |
| GET    | `/api/budgets`            | List budgets                               |
| POST   | `/api/budgets`            | Create/update a budget                     |
| GET    | `/api/summary`            | Balance + monthly income/expense summary   |
