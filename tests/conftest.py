"""
pytest configuration and shared fixtures.
"""
import sys
import os

# Ensure src/ is importable in all tests
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
