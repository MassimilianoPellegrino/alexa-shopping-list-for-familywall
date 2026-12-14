"""Settings come from environment variables: set on the Lambda, or in .env locally.

They are read when needed, not at import time, so a value loaded from .env
or changed by a test is always picked up.
"""

import os


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)
