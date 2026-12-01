"""Unit tests for docx generation/table-fixing scripts and shell pairing helper."""

import ast
import importlib.util
import subprocess
import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn

REPO_ROOT = Path(__file__).resolve().parent.parent
BASE_DIR = REPO_ROOT / "skills" / "_rent_control_drafting_base"
BUILD_SCRIPT = BASE_DIR / "build_reference_docx.py"
FIX_SCRIPT = BASE_DIR / "fix_docx_tables.py"
PAIR_SCRIPT = BASE_DIR / "pair_md_to_docx.sh"


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_build_reference_docx_has_no_unused_imports_or_vars():
    source = BUILD_SCRIPT.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(BUILD_SCRIPT))

    imported_names: set[str] = set()
    used_names: set[str] = set()
    assigned_locals: set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported_names.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                imported_names.add(alias.asname or alias.name)
        elif isinstance(node, ast.Name):
            if isinstance(node.ctx, ast.Load):
                used_names.add(node.id)
            elif isinstance(node.ctx, ast.Store):
                assigned_locals.add(node.id)

    unused_imports = imported_names - used_names
    assert not unused_imports, f"Unused imports in build_reference_docx.py: {unused_imports}"
    assert "WD_ALIGN_VERTICAL" not in imported_names

    # Check inside main() specifically for unused local variables like `p = ...`
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "main":
            local_stores = {
                n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
            }
            local_loads = {
                n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)
            }
            unused_locals = {name for name in local_stores - local_loads if not name.startswith("_")}
            assert not unused_locals, f"Unused local variables in main(): {unused_locals}"


def test_build_reference_docx_creates_rent_control_template(tmp_path: Path, monkeypatch):
    out_docx = tmp_path / "reference.docx"
    monkeypatch.setattr(sys, "argv", [str(BUILD_SCRIPT), str(out_docx)])
    mod = _load_module("build_reference_docx", BUILD_SCRIPT)
    mod.OUT_PATH = out_docx
    mod.main()

    assert out_docx.exists()
    doc = Document(str(out_docx))
    sec = doc.sections[0]
    assert round(sec.page_height.cm, 1) == 29.7
    assert round(sec.page_width.cm, 1) == 21.0
    assert round(sec.left_margin.cm, 1) == 4.0

    normal = doc.styles["Normal"]
    assert normal.font.name == "Times New Roman"
    assert normal.font.size.pt == 14

    header_para = sec.header.paragraphs[0]
    assert header_para.alignment == WD_ALIGN_PARAGRAPH.CENTER
    instr_texts = [el.text for el in header_para._p.iter() if el.tag == qn("w:instrText")]
    assert "PAGE" in instr_texts

    full_text = "\n".join(p.text for p in doc.paragraphs)
    assert "BOMBAY BENCH AT [BENCH CITY]" not in full_text
    assert "WRIT PETITION" not in full_text
    assert "COURT OF SMALL CAUSES" in full_text


def test_fix_docx_tables_applies_profiles_and_header_formatting(tmp_path: Path):
    mod = _load_module("fix_docx_tables", FIX_SCRIPT)
    doc_path = tmp_path / "tables.docx"

    doc = Document()
    for cols in (2, 3, 4, 5):
        table = doc.add_table(rows=2, cols=cols)
        for c in range(cols):
            table.cell(0, c).text = f"H{c}"
            table.cell(1, c).text = f"V{c}"
    doc.save(str(doc_path))

    result = subprocess.run(
        [sys.executable, str(FIX_SCRIPT), str(doc_path)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "fixed 4 table(s)" in result.stdout

    fixed = Document(str(doc_path))
    assert len(fixed.tables) == 4

    for cols, table in zip((2, 3, 4, 5), fixed.tables):
        layouts = table._tbl.tblPr.findall(qn("w:tblLayout"))
        assert len(layouts) == 1
        assert layouts[0].get(qn("w:type")) == "fixed"

        tbl_grid = table._tbl.find(qn("w:tblGrid"))
        assert tbl_grid is not None
        grid_cols = tbl_grid.findall(qn("w:gridCol"))
        assert len(grid_cols) == cols

        expected_cm = [mod.USABLE_WIDTH_CM * pct / 100 for pct in mod.PROFILES[cols]]
        for idx, grid_col in enumerate(grid_cols):
            assert int(grid_col.get(qn("w:w"))) == int(expected_cm[idx] * 567)

        for cell in table.rows[0].cells:
            for para in cell.paragraphs:
                assert para.alignment == WD_ALIGN_PARAGRAPH.CENTER
                for run in para.runs:
                    assert run.bold is True


def test_pair_md_to_docx_sh_syntax_and_error_handling(tmp_path: Path):
    syntax = subprocess.run(["bash", "-n", str(PAIR_SCRIPT)], capture_output=True, text=True)
    assert syntax.returncode == 0, syntax.stderr

    no_args = subprocess.run(["bash", str(PAIR_SCRIPT)], capture_output=True, text=True)
    assert no_args.returncode == 1

    missing_md = subprocess.run(
        ["bash", str(PAIR_SCRIPT), str(tmp_path / "missing.md")],
        capture_output=True,
        text=True,
    )
    assert missing_md.returncode == 2

    sample_md = tmp_path / "sample.md"
    sample_md.write_text("# Heading\n", encoding="utf-8")
    missing_ref = subprocess.run(
        ["bash", str(PAIR_SCRIPT), str(sample_md), str(tmp_path / "no-ref.docx")],
        capture_output=True,
        text=True,
    )
    assert missing_ref.returncode == 2
