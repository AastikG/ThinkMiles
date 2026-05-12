# ThinkMiles

> AI-powered award travel optimization — find the best way to redeem your credit card points for flights.

ThinkMiles is a full-stack conversational AI application that helps travelers maximize the value of their loyalty points. Given your credit cards and a target route, it searches across 22 airline programs simultaneously and recommends the exact transfer path to get the most out of your points.

---

## Features

- **Conversational search** — step-by-step chatbot guides you through origin, destination, cabin class, and card portfolio
- **Multi-card optimizer** — scores and ranks redemption paths across Amex, Chase, and Citi transfer partners
- **Multi-agent AI** — Claude Sonnet orchestrates tool calls to answer complex follow-up questions in natural language
- **RAG knowledge base** — retrieval-augmented generation over 45K+ vectors for grounded, accurate program rules
- **What-if analysis** — simulate "what if I transfer 20K more points?" scenarios instantly
- **Points gap queries** — client-side computation tells you exactly how many more points you need

---

## Architecture

```
┌─────────────────────────────────────────┐
│              Next.js Frontend            │
│  React 19 · Tailwind CSS v4 · App Router │
│  Conversational state-machine chatbot    │
└────────────────┬────────────────────────┘
                 │ JWT-authenticated REST
┌────────────────▼────────────────────────┐
│             FastAPI Backend              │
│                                          │
│  ┌──────────────────────────────────┐   │
│  │   Multi-Agent Orchestrator        │   │
│  │   Claude Sonnet · 5 tools        │   │
│  └──────────────────────────────────┘   │
│  ┌────────────┐  ┌───────────────────┐  │
│  │  Optimizer │  │   RAG Pipeline    │  │
│  │  (SQLite)  │  │ Pinecone + OpenAI │  │
│  └────────────┘  └───────────────────┘  │
└─────────────────────────────────────────┘
         │                    │
  ┌──────▼──────┐    ┌────────▼────────┐
  │   SQLite DB  │    │  Pinecone VDB   │
  │ 62,776 rows  │    │  45,321 vectors │
  └─────────────┘    └─────────────────┘
```

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Frontend | Next.js 16, React 19, Tailwind CSS v4, TypeScript |
| Backend | FastAPI, SQLAlchemy, SQLite |
| AI Orchestration | Anthropic Claude Sonnet (`claude-sonnet-4-6`) |
| RAG Generation | OpenAI `gpt-4o-mini` |
| Embeddings | OpenAI `text-embedding-3-small` |
| Vector Database | Pinecone |
| Auth | JWT (`python-jose`), bcrypt |

---

## Data Coverage

| Dataset | Detail |
|---------|--------|
| Award price rows | 62,776 (22 airlines × 4 cabins × routes) |
| Card programs | Amex (17 partners), Chase (10), Citi (15) |
| Cabin classes | Economy, Premium Economy, Business, First |
| Airports | ~260 worldwide (US, India, Europe, Asia, etc.) |
| Pinecone vectors | 45,321 (routes + knowledge namespaces) |

---

## Prerequisites

- Python 3.11+ (avoid 3.14 — passlib compatibility issues)
- Node.js 18+
- A Pinecone account with an index named `thinkmiles` (1536-dim, cosine)
- API keys for OpenAI, Anthropic, and Pinecone

---

## Setup

### 1. Clone the repo

```bash
git clone https://github.com/<your-username>/ThinkMiles.git
cd ThinkMiles
```

### 2. Configure environment variables

```bash
cp .env.example .env
# Open .env and fill in your API keys
```

### 3. Backend

```bash
cd backend
python -m venv venv
# Windows:
venv\Scripts\activate
# macOS/Linux:
source venv/bin/activate

pip install -r requirements.txt
```

Seed the database (first time only):

```bash
python -m app.db.seed   # or run the relevant seed script in data/seed/
```

Ingest vectors into Pinecone (first time only):

```bash
python -m app.rag.ingestion
```

Start the backend:

```bash
uvicorn app.main:app --reload
# API available at http://localhost:8000
# Docs at http://localhost:8000/docs
```

### 4. Frontend

```bash
cd frontend
npm install
npm run dev
# App available at http://localhost:3000
```

### 5. Demo login

```
Username: demo
Password: demo123
```

---

## API Reference

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| POST | `/auth/login` | No | Obtain JWT |
| POST | `/auth/register` | No | Create account |
| GET | `/recommend` | Yes | Route recommendations |
| GET | `/transfer-partners` | Yes | Card → airline transfer map |
| GET | `/simulated-award-prices` | Yes | Award price lookup |
| POST | `/optimize-multi-card` | Yes | Run multi-card optimizer |
| POST | `/agent/orchestrate` | Yes | Multi-agent AI (primary) |
| POST | `/agent/what-if` | Yes | What-if scenario agent |
| POST | `/rag/query` | Yes | Direct RAG query |

Full interactive docs are available at `http://localhost:8000/docs` when the backend is running.

---

## Running Tests

```bash
cd backend
pytest tests/test_agents_full.py -v
```

**Test coverage: 30/30 passing**

| Module | Tests |
|--------|-------|
| DB + Recommendations | 5 |
| Multi-card Optimizer | 4 |
| Explanation Service | 2 |
| What-if Parser | 3 |
| What-if Execution | 4 |
| Rule-based Orchestrator | 3 |
| RAG Pipeline | 4 |
| Multi-agent Orchestrator | 5 |

---

## Project Structure

```
ThinkMiles/
├── backend/
│   ├── app/
│   │   ├── agents/          # Multi-agent orchestrator, what-if agent, tool registry
│   │   ├── rag/             # Pinecone client, embedder, RAG service, ingestion
│   │   ├── services/        # Optimizer, recommendation, explanation services
│   │   ├── db/              # Database models and seed scripts
│   │   ├── schemas/         # Pydantic request/response schemas
│   │   ├── auth.py          # JWT utilities
│   │   └── main.py          # FastAPI app and all route handlers
│   ├── tests/               # Pytest test suite
│   └── requirements.txt
├── frontend/
│   └── src/
│       ├── app/
│       │   ├── page.tsx     # Conversational chatbot (state machine)
│       │   ├── home/        # Post-login landing page
│       │   └── login/       # Auth page
│       ├── lib/
│       │   ├── api.ts       # All API calls
│       │   └── thinkmiles.ts # TypeScript types
│       └── middleware.ts    # JWT cookie route protection
├── data/
│   ├── raw/                 # Source data files
│   ├── processed/           # Cleaned datasets
│   └── seed/                # DB seed scripts
├── docs/                    # HLD, LLD, architecture diagrams
├── notebooks/               # Exploratory notebooks
├── .env.example             # Environment variable template
└── README.md
```

---

## How the Multi-Agent Orchestrator Works

The orchestrator is built on Claude Sonnet with tool use. When a user asks a follow-up question, the backend calls `/agent/orchestrate`. Claude autonomously selects from 5 registered tools:

| Tool | Purpose |
|------|---------|
| `search_award_routes` | Query the SQLite award price database |
| `get_transfer_partners` | Look up card → airline transfer ratios |
| `run_optimizer` | Execute the multi-card optimizer |
| `query_knowledge_base` | Semantic RAG search over Pinecone |
| `run_what_if` | Simulate point balance changes |

Claude decides which tools to call and in what order — no hard-coded routing logic.

---

## Known Limitations

- **Simulated data only** — award prices are synthetically generated from public award charts, not live availability. Some route/airline combinations may have no results (e.g., BOM→JFK business class).
- **No real-time seat availability** — the optimizer finds the best redemption path but cannot confirm live award space.
- **RAG knowledge coverage** — the Pinecone knowledge base is thin on transfer bonus promotions specifically.

---

## Roadmap

- [ ] Real-time award availability via GDS integration
- [ ] PostgreSQL migration for production scale
- [ ] iOS / Android app
- [ ] Support for more card ecosystems (Capital One, Bilt, Brex)
- [ ] Automated ingestion pipeline for award chart updates

---

## License

MIT License — see [LICENSE](LICENSE) for details.

---

## Acknowledgments

Built as a Semester 4 capstone project. Powered by [Anthropic Claude](https://anthropic.com), [OpenAI](https://openai.com), and [Pinecone](https://pinecone.io).
