"""Dummy credentials, set before any app import. Tests never reach real services."""
import os

os.environ["ANTHROPIC_API_KEY"] = "test-key"
os.environ["VOYAGE_API_KEY"] = "test-key"
os.environ["DATABASE_URL"] = "postgresql://test:test@localhost:1/test"
