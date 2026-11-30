import os
import sys
from pathlib import Path

os.environ["JWT_SECRET"] = "test-secret-for-route-tests-only-32-chars"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))