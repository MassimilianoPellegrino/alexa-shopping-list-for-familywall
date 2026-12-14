"""Copy the Lambda's environment variables into .env, for local testing.

Usage (from the project folder):
    python scripts/pull_env.py

.env also contains the FamilyWall password: it is excluded from git
(.gitignore) and must not be shared. Requires a configured AWS CLI.
"""

import json
import os
import pathlib
import shutil
import subprocess
import sys

FUNCTION_NAME = "FamilyWallAlexa"
REGION = "eu-north-1"


def find_aws():
    """Look for the AWS CLI on PATH and, on Windows, in its install folders.

    A terminal opened before the CLI was installed (or an editor's terminal)
    may have a stale PATH without 'aws'.
    """
    found = shutil.which("aws")
    if found:
        return found
    candidates = []
    if os.environ.get("LOCALAPPDATA"):  # per-user install
        candidates.append(
            pathlib.Path(os.environ["LOCALAPPDATA"], "Programs", "Amazon", "AWSCLIV2", "aws.exe"))
    if os.environ.get("ProgramFiles"):  # machine-wide install
        candidates.append(pathlib.Path(os.environ["ProgramFiles"], "Amazon", "AWSCLIV2", "aws.exe"))
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return None


aws = find_aws()
if not aws:
    sys.exit("'aws' command not found: install the AWS CLI or reopen the terminal.")

root = pathlib.Path(__file__).resolve().parent.parent
cmd = [
    aws, "lambda", "get-function-configuration",
    "--function-name", FUNCTION_NAME,
    "--region", REGION,
    "--query", "Environment.Variables",
    "--output", "json",
]
proc = subprocess.run(cmd, capture_output=True, text=True)
if proc.returncode != 0:
    sys.exit("AWS CLI error:\n" + proc.stderr.strip())

variables = json.loads(proc.stdout or "null") or {}
lines = ["# Copied from Lambda %s by scripts/pull_env.py. Do not commit.\n" % FUNCTION_NAME]
lines += ["%s=%s\n" % (k, v) for k, v in sorted(variables.items())]
(root / ".env").write_text("".join(lines), encoding="utf-8")

print("Wrote %d variables to .env: %s" % (len(variables), ", ".join(sorted(variables))))
