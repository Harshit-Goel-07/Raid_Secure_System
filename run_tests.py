"""Test runner script for the storage system."""

import subprocess
import sys
from pathlib import Path


def run_tests():
    """Run all tests and generate a report."""
    print("=" * 70)
    print("Self-Healing Distributed Secure Storage System - Test Suite")
    print("=" * 70)
    print()
    
    test_files = [
        "tests/test_integrity.py",
        "tests/test_chunker.py",
        "tests/test_node_manager.py",
        "tests/test_metadata_store.py",
        "tests/test_storage_manager.py",
        "tests/test_retrieval.py",
        "tests/test_verifier.py",
        "tests/test_healer.py",
        "tests/test_integration.py",
    ]
    
    total_passed = 0
    total_failed = 0
    total_skipped = 0
    
    for test_file in test_files:
        test_path = Path(test_file)
        if not test_path.exists():
            print(f"⚠ Skipping {test_file} - file not found")
            continue
        
        print(f"\n{'=' * 70}")
        print(f"Running: {test_file}")
        print(f"{'=' * 70}")
        
        result = subprocess.run(
            [sys.executable, "-m", "pytest", test_file, "-v", "--tb=short"],
            capture_output=False
        )
        
        if result.returncode == 0:
            print(f"✓ {test_file} - PASSED")
        else:
            print(f"✗ {test_file} - FAILED")
    
    print()
    print("=" * 70)
    print("Test Suite Complete")
    print("=" * 70)
    print()
    print("To run specific tests:")
    print("  pytest tests/test_integrity.py -v")
    print("  pytest tests/test_storage_manager.py -v")
    print("  pytest tests/test_integration.py -v")
    print()
    print("To run with coverage:")
    print("  pytest tests/ --cov=storage --cov-report=html")
    print()


if __name__ == "__main__":
    run_tests()
