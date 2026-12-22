# Contributing

Thanks for helping improve the Literature Intelligence Platform. Keep changes focused and describe any behavior changes, new dependencies, external-service requirements, and test coverage in your pull request.

## Development setup

Use Python 3.11 and install the project extras:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev,dashboard,ai,export]"
```

Copy `.env.example` to `.env` only when running the application locally. Never commit `.env`, credentials, private papers, local databases, model caches, or generated exports.

## Checks

```powershell
.\.venv\Scripts\python.exe -m pytest tests\unit -q
.\.venv\Scripts\python.exe -m pytest tests\integration -q
.\.venv\Scripts\python.exe scripts\smoke_imports.py
.\.venv\Scripts\python.exe -m black --check scripts shared\config.py services\api\infrastructure\repositories\chroma_vector_repo.py tests\unit\test_chroma_repository.py tests\integration\conftest.py
.\.venv\Scripts\python.exe -m ruff check scripts shared\config.py services\api\infrastructure\repositories\chroma_vector_repo.py tests\unit\test_chroma_repository.py tests\integration\conftest.py
```

The integration suite uses an isolated temporary SQLite database and mocks external services. It does not validate live databases, models, or APIs.

The existing source tree is not yet clean under repository-wide Black and Ruff checks. Keep formatting and lint checks focused on changed files rather than reformatting unrelated legacy code.

## Guidelines

- Preserve the API and worker boundaries and follow nearby code style.
- Add focused tests for behavior changes.
- Update `README.md` or the relevant `docs/` page when implementation behavior changes.
- Declare directly used runtime packages in `pyproject.toml` and prefer optional extras for dashboard, AI, and export-specific packages.
- Keep sample configuration safe and never include actual credentials or private research data.
- Do not claim evaluation results unless they are measured and reproducible.
