# Contributing to ThinkMiles

Thanks for your interest in contributing. Here's how to get started.

## Development Setup

Follow the [README setup guide](README.md#setup) to get the backend and frontend running locally.

## Branch Naming

| Type | Pattern |
|------|---------|
| Feature | `feat/short-description` |
| Bug fix | `fix/short-description` |
| Data update | `data/short-description` |
| Docs | `docs/short-description` |

## Making Changes

1. Fork the repo and create your branch from `main`
2. Make your changes
3. Run the test suite before submitting: `cd backend && pytest tests/ -v`
4. Open a pull request with a clear description of what changed and why

## Adding New Airline Programs

1. Add award price rows to the seed data in `data/seed/`
2. Re-run `python -m app.db.seed` to refresh the database
3. Add any new knowledge documents to the RAG ingestion pipeline and re-run `python -m app.rag.ingestion`
4. Update the data coverage table in `README.md`

## Environment Variables

Never commit `.env`. Use `.env.example` to document any new variables you introduce.

## Code Style

- Python: follow PEP 8, use type hints on function signatures
- TypeScript: strict mode is enabled — no `any` types
- No commented-out code in PRs
