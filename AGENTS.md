# Repository Guidelines

## Project Structure & Module Organization

This repository contains a local-first video practice application split into two apps:

- `apps/api/app/`: FastAPI backend. Routes live in `main.py`, SQLAlchemy models in `models.py`, schemas in `schemas.py`, and media/AI integrations in `services/`.
- `apps/api/tests/`: pytest tests named `test_*.py`.
- `apps/web/src/app/`: Next.js App Router pages and global styles.
- `apps/web/src/components/`: application components; reusable shadcn-style primitives are under `components/ui/`.
- `apps/web/src/lib/`: API client, shared types, and formatting helpers.
- `storage/`: generated SQLite, video, audio, and transcript data. Treat it as local runtime data, not source code.
- `docs/`: design references.

## Build, Test, and Development Commands

Install backend dependencies with `cd apps/api && pip install -r requirements-dev.txt`. Run the API using `uvicorn app.main:app --reload --port 8000`.

From `apps/web`:

- `pnpm install`: install frontend dependencies.
- `pnpm dev`: start Next.js at `http://localhost:3000`.
- `pnpm lint`: run ESLint with Next.js TypeScript rules.
- `pnpm build`: type-check and create the production build.

Run backend tests with `cd apps/api && pytest` (or `.venv/bin/pytest` when using the repository virtual environment).

## Coding Style & Naming Conventions

Use four-space indentation, type hints, `snake_case` functions, and `PascalCase` models in Python. Keep route handlers thin and place external-tool logic in `app/services/`.

Use two-space indentation in TypeScript. Name React components and files in `PascalCase` (`VideoWorkspace.tsx`), functions and hooks in `camelCase`, and shared interfaces in `src/lib/types.ts`. Follow existing Tailwind utility patterns and run `pnpm lint` before review.

## Testing Guidelines

Use pytest for backend behavior. Name files `test_<area>.py` and tests `test_<expected_behavior>`. Add regression tests for route status codes, database cascades, and filesystem effects. No coverage threshold is configured; prioritize changed behavior and failure paths.

## Commit & Pull Request Guidelines

This checkout has no Git history, so no repository-specific commit convention can be inferred. Use concise imperative subjects, optionally scoped, such as `api: prevent clip regeneration`. Pull requests should explain behavior changes, list verification commands, link relevant issues, and include screenshots for visible UI changes.

## Configuration & Local Data

Keep secrets and machine-specific URLs in `.env` or `apps/web/.env.local`. Do not commit credentials, downloaded media, generated transcripts, or local SQLite databases.
