"""Test-only environment defaults; production defaults are exercised explicitly in security tests."""
import os

os.environ["IMI_ENV"] = "development"

os.environ["IMI_ENABLE_SCHEDULER"] = "false"
