"""极简测试运行器（环境未装 pytest 时用）：python tests/run_tests.py"""
import glob
import importlib.util
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> int:
    total = ok = 0
    for f in sorted(glob.glob(str(ROOT / "tests" / "test_*.py"))):
        spec = importlib.util.spec_from_file_location(Path(f).stem, f)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        for name in sorted(dir(mod)):
            if not name.startswith("test_"):
                continue
            total += 1
            try:
                getattr(mod, name)()
                ok += 1
                print(f"PASS {Path(f).name}::{name}")
            except Exception:
                print(f"FAIL {Path(f).name}::{name}")
                traceback.print_exc()
    print(f"\n{ok}/{total} passed")
    return 0 if ok == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
