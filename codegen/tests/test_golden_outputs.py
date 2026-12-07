"""Golden-output tests: every template rendered from a small sample definition set.

Run with: python -m pytest codegen/tests
Regenerate the expected outputs after an intended change with:
    ARQ_UPDATE_GOLDEN=1 python -m pytest codegen/tests/test_golden_outputs.py
"""

import os
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / 'codegen' / 'script'))

import gen  # noqa: E402

GOLDEN_DIR = Path(__file__).resolve().parent / 'golden'
DEFINITIONS_DIR = GOLDEN_DIR / 'definitions'
EXPECTED_DIR = GOLDEN_DIR / 'expected'


def render_all(out_dir: Path, tmp_path: Path) -> None:
    generator = gen.CodeGenerator(DEFINITIONS_DIR, REPO_ROOT / 'codegen' / 'templates', out_dir,
                                  cache_file=tmp_path / 'cache.json')
    generator.load()
    generator.setup_jinja_environment()
    generator.generate_all()


def relative_files(root: Path) -> set[str]:
    return {path.relative_to(root).as_posix() for path in root.rglob('*') if path.is_file()}


def test_generated_outputs_match_golden(tmp_path):
    out_dir = tmp_path / 'out'
    render_all(out_dir, tmp_path)

    if os.environ.get('ARQ_UPDATE_GOLDEN'):
        shutil.rmtree(EXPECTED_DIR, ignore_errors=True)
        shutil.copytree(out_dir, EXPECTED_DIR)

    actual = relative_files(out_dir)
    expected = relative_files(EXPECTED_DIR)
    assert actual == expected

    mismatched = [name for name in sorted(actual)
                  if (out_dir / name).read_bytes() != (EXPECTED_DIR / name).read_bytes()]
    assert not mismatched, f"Generated output differs from golden for: {mismatched}"
