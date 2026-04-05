# Contributing to PlayAgent

Thanks for contributing.

## Report bugs

Use GitHub Issues and include:
- What you expected
- What happened
- Reproduction steps
- Python version
- OS
- Relevant logs/trace IDs

## Request features

Open a GitHub Issue and apply the `enhancement` label.

Include:
- Problem statement
- Proposed API/CLI shape
- Minimal example

## Submit a pull request

1. Fork the repo and create a branch from `main`.
2. Use branch names like:
   - `feat/<short-topic>`
   - `fix/<short-topic>`
   - `docs/<short-topic>`
   - `test/<short-topic>`
   - `chore/<short-topic>`
3. Install dev environment and run required checks.
4. Open a PR with clear scope and test evidence.

PRs must:
- Include tests for behavior changes.
- Pass `ruff check .`.
- Pass formatting checks.
- Pass `pytest`.

## Development setup

```bash
pip install -e ".[dev,all]"
pytest tests/ -v -m "not integration"
ruff check .
ruff format --check .
```

## Code style

- Use Ruff for linting and formatting.
- Keep line length to 100 chars.
- Add type hints for public functions and methods.

## Commit message format

Use Conventional Commits:
- `feat:`
- `fix:`
- `docs:`
- `test:`
- `chore:`

Examples:
- `feat: add anthropic adapter stop_reason mapping`
- `fix: preserve session status on storage update failure`
- `docs: expand quickstart with classifier example`

## Response time expectations

- New issues: first maintainer response within 48 hours.
- Pull requests: first maintainer review within 72 hours.
