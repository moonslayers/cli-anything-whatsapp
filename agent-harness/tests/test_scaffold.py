import ast
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))


def test_files_parse():
    root = pathlib.Path(__file__).resolve().parents[1]
    for p in (root / "cli_anything").rglob("*.py"):
        ast.parse(p.read_text())


def test_output_helpers():
    import io

    from cli_anything.whatsapp.utils.output import json_envelope, print_table

    assert json_envelope(ok=True, data=5)["ok"] is True
    buf = io.StringIO()
    print_table(["a", "b"], [[1, 2]], file=buf)
    assert "a" in buf.getvalue()


def test_errors_exit_codes():
    from cli_anything.whatsapp.utils.errors import PreconditionError, exit_code_for

    e = PreconditionError("x")
    assert exit_code_for(e) == 2
