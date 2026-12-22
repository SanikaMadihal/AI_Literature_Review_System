import ast
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
files = [
    Path("services/api/infrastructure/parsers/grobid_parser.py"),
    Path("services/api/infrastructure/parsers/pymupdf_parser.py"),
    Path("services/api/infrastructure/datasets/openalex_client.py"),
    Path("services/api/infrastructure/datasets/arxiv_client.py"),
    Path("services/api/infrastructure/repositories/postgres_paper_repo.py"),
    Path("services/worker/tasks/ingest_task.py"),
]
for f in files:
    tree = ast.parse((PROJECT_ROOT / f).read_text(encoding="utf-8"))
    classes = [n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
    print(f"{f.name}: {classes}")
