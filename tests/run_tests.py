"""
Standalone Test Runner using Python standard library unittest.
Allows running all unit and integration tests with or without third-party frameworks.
"""

import sys
import unittest
from pathlib import Path

# Add project root to sys.path
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


def run_all_tests() -> bool:
    print("=" * 60)
    print(" RUNNING UNIVERSITY WI-FI CONNECTIVITY MANAGER TEST SUITE")
    print("=" * 60)

    loader = unittest.TestLoader()
    suite = unittest.TestSuite()

    # Discover and add test files
    from tests.unit import (
        test_classifier,
        test_db,
        test_models,
        test_settings_store,
        test_web_server,
    )
    from tests.integration import test_engine

    # Function-based pytest style adapter
    test_modules = [test_models, test_classifier, test_settings_store, test_db, test_web_server, test_engine]

    total_run = 0
    passed = 0
    failed = 0
    failures = []

    for mod in test_modules:
        mod_name = mod.__name__
        print(f"\n--- Running: {mod_name} ---")
        for attr_name in dir(mod):
            if attr_name.startswith("test_") and callable(getattr(mod, attr_name)):
                fn = getattr(mod, attr_name)
                total_run += 1
                try:
                    # Check if function takes tmp_path
                    import inspect
                    sig = inspect.signature(fn)
                    if "tmp_path" in sig.parameters:
                        import tempfile
                        with tempfile.TemporaryDirectory() as td:
                            fn(Path(td))
                    else:
                        fn()
                    print(f"  ✅ PASS: {attr_name}")
                    passed += 1
                except Exception as e:
                    print(f"  ❌ FAIL: {attr_name} -> {e}")
                    failed += 1
                    failures.append((mod_name, attr_name, str(e)))

    print("\n" + "=" * 60)
    print(f" TEST RUN RESULTS: {passed} PASSED, {failed} FAILED (Total: {total_run})")
    print("=" * 60)

    if failures:
        print("\nFailures Detail:")
        for mod_name, fn_name, err in failures:
            print(f"• [{mod_name}] {fn_name}: {err}")
        return False

    return True


if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)
