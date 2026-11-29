# MailSathi — AI Email Assistant

A smart, prompt-driven productivity tool designed to help you master your inbox. Built with Streamlit, exposed as a FastAPI REST API, and powered by Groq's LLMs, MailSathi automates the tedious parts of email management—categorization, action extraction, and drafting—so you can focus on what matters.

<!-- Application Demo Video -->
![App Interface](assets/ui.png)<br>
<br>
[User Interface](https://github.com/sike990/Email_assistant/releases/tag/demo)<br>
<br>
[Demo Video](https://drive.google.com/file/d/1dVrQ4-vCc4pJy-sXFtkJCnTVIwkRe84w/view?usp=sharing)<br>
## Key Features

### 📧 Intelligent Inbox
Your emails are automatically tagged (e.g., "Important", "To-Do") and organized for easy navigation.

### ✅ Action Extraction
Never miss a deadline. The assistant scans your emails and highlights actionable tasks and due dates.

### 🔍 Smart Filtering
Easily toggle the "Show Unread Only" filter to focus on what needs your immediate attention.

### 💬 Context-Aware Chat
- **Email Chat**: Ask questions about specific emails or request summaries.
- **Global Agent**: Query your entire inbox (e.g., "What are my top priorities today?"). It remembers your recent conversation context.

### ✍️ AI-Powered Drafting
- **Auto-Reply**: Generate professional replies with a single click.
- **Compose from Scratch**: Provide a simple instruction (e.g., "Ask John for the Q3 report"), and let the AI draft a polished email for you.

### 📝 Draft Management
**Composed Mails**: Dedicated storage for your newly composed email drafts, keeping them separate from reply drafts.

### 🧠 Customizable "Brain"
Tailor the agent's behavior by editing the system prompts for categorization, extraction, and tone directly from the configuration page.

---

## Setup Instructions

### 1. Clone the Repository
```bash
git clone https://github.com/sike990/Email_assistant.git
cd Email_assistant
```

### 2. Install Dependencies

We recommend using a virtual environment.
```bash
pip install -r requirements.txt
```

Ensure you have `streamlit`, `langchain-groq`, `python-dotenv`, and other requirements installed.

### 3. Environment Configuration

Create a `.env` file in the root directory and add your Groq API key:
```env
GROQ_API_KEY=your_groq_api_key_here
```

### 4. Data Setup

The application uses JSON files for local storage (simulating a database):

- `data/mock_inbox.json`: Sample email data
- `data/prompts.json`: User-defined system prompts
- `data/new_compose.json`: Storage for your drafted emails

---

## How to Run

Launch the application using Streamlit:
```bash
streamlit run app.py
```

The app will open automatically in your default browser at `http://localhost:8501`.

---

## Usage Guide

### 📨 Inbox

- **Browse & Filter**: Scroll through your emails or use the "Show Unread Only" checkbox to declutter your view.
- **Deep Dive**: Click "Open" on any email to view its full content, extracted action items, and to start a chat session specific to that email.
- **Compose New**: Click the "➕ Compose New" button to draft a fresh email. Give the AI an instruction, and it will generate the body text for you. You can then save this to your "Composed Mails" drafts.

### 📂 Composed Mails

- **View Drafts**: Access all your saved drafts for newly composed emails here.
- **Separate Storage**: This section is specifically for new emails you have initiated (from the "Compose New" button). It does not contain drafts of replies to incoming emails, keeping your proactive communications distinct from your reactive ones.

### 🌐 Global Agent

- Switch to the "Global Agent" tab to ask high-level questions about your inbox.
- **Example queries**:
  - "Do I have any urgent emails from HR?"
  - "Summarize the newsletters I received today."
- The agent remembers the last few messages, so you can ask follow-up questions naturally.

### ⚙️ Configuration

Visit the "Prompt Configuration" section to tweak how the AI behaves. You can adjust the instructions for how it categorizes emails, extracts tasks, or adopts a specific tone for replies.

---

## Project Structure
```
Email_assistant/
├── app.py                      # Main application entry point
├── services/
│   ├── llm_services.py        # Core logic for Groq LLM interaction
│   ├── utils.py               # Helper functions for parsing and formatting
│   └── data_manager.py        # JSON data file read/write operations
├── data/
│   ├── mock_inbox.json        # Sample email data
│   ├── prompts.json           # User-defined system prompts
│   └── new_compose.json       # Drafted email storage
├── assets/
│   └── UI.mp4                 # Demo video
├── requirements.txt           # Python dependencies
└── .env                       # Environment variables (API keys)
```

## REST API (FastAPI + SQLAlchemy)

The same LLM service layer is also exposed as a REST API, backed by a relational database instead of JSON files.

```bash
uvicorn api.main:app --reload       # SQLite at data/email_assistant.db
# open http://localhost:8000/docs for interactive Swagger docs
```

With Postgres via Docker Compose:

```bash
GROQ_API_KEY=... docker compose up --build
```

On first start the database is created and seeded from the JSON files in `data/` (idempotent: existing rows are never overwritten).

| Method | Path | Purpose |
|---|---|---|
| GET | `/emails?unread_only=&tag=&sender=&limit=&offset=` | List emails, newest first, filtered and paginated |
| GET / PATCH | `/emails/{id}` | Read an email / mark read or unread |
| POST | `/emails/{id}/process` | Categorize + extract action item with the LLM |
| POST | `/emails/process` | Batch-process all emails; per-email failures reported, batch continues |
| POST | `/emails/{id}/reply` | Generate and store an auto-reply |
| POST | `/agent/query` | Ask questions about the whole inbox, with chat history |
| GET / PUT | `/prompts`, `/prompts/{key}` | Read / edit the system prompts |
| POST | `/drafts/generate` | Generate a draft (not saved) |
| GET / POST / DELETE | `/drafts`, `/drafts/{id}` | Manage saved drafts |
| GET | `/health` | Liveness + DB check |

Design notes:
- **Schema:** `emails`, `email_tags` (one row per tag, indexed, so tag filters are joins rather than JSON scans), `prompts`, `drafts`.
- **Database-agnostic:** set `DATABASE_URL` to switch between SQLite and Postgres; no code changes.
- **Error mapping:** missing API key → `503`, LLM provider failure or unparseable output → `502`, unknown resource → `404`, invalid input (e.g. bad email address) → `422`.
- **Models:** set `GROQ_FAST_MODEL` / `GROQ_SMART_MODEL` to change Groq models without code changes.

Tests use a fake LLM (dependency override) and a throwaway SQLite database, so they never call Groq:

```bash
pytest -q
```

---

## Technologies Used

- **[Streamlit](https://streamlit.io/)**: Fast web app framework for Python
- **[Groq](https://groq.com/)**: High-performance LLM inference
- **[LangChain](https://www.langchain.com/)**: LLM application framework
- **[FastAPI](https://fastapi.tiangolo.com/)** + **[SQLAlchemy](https://www.sqlalchemy.org/)**: REST API and ORM (SQLite / PostgreSQL)
- **Docker** and **GitHub Actions**: containerized deployment and CI tests
- **Python 3.x**: Core programming language


## Support

For issues, questions, or feature requests, please open an issue in the repository.
