import ast
from pathlib import Path

project_root = Path(__file__).resolve().parents[1]
task_file = project_root / "services" / "worker" / "tasks" / "ingest_task.py"
tree = ast.parse(task_file.read_text(encoding="utf-8"))
funcs = [n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]
print("functions:", funcs)
