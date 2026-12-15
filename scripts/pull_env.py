"""Copy the Lambda's environment variables into .env, for local testing.

Usage (from the project folder):
    python scripts/pull_env.py [--function NAME] [--region REGION]

The function name defaults to alexa-shopping-list-for-familywall (the template's default):
pass --function if yours has another name. The region defaults to the AWS CLI's
configured one. Requires a configured AWS CLI.

.env holds the FamilyWall password in plain text: it is excluded from git
(.gitignore), must not be shared, and can be deleted when local tests are done.
"""

import argparse
import json
import os
import pathlib
import shutil
import subprocess
import sys

DEFAULT_FUNCTION_NAME = "alexa-shopping-list-for-familywall"


def find_aws() -> str | None:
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
            pathlib.Path(os.environ["LOCALAPPDATA"], "Programs", "Amazon", "AWSCLIV2", "aws.exe")
        )
    if os.environ.get("ProgramFiles"):  # machine-wide install
        candidates.append(pathlib.Path(os.environ["ProgramFiles"], "Amazon", "AWSCLIV2", "aws.exe"))
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return None


parser = argparse.ArgumentParser(description="Copy the Lambda's environment variables into .env.")
parser.add_argument("--function", default=DEFAULT_FUNCTION_NAME, help="Lambda function name")
parser.add_argument("--region", help="AWS region (default: the AWS CLI's configured region)")
args = parser.parse_args()

aws = find_aws()
if not aws:
    sys.exit("'aws' command not found: install the AWS CLI or reopen the terminal.")

root = pathlib.Path(__file__).resolve().parent.parent
cmd = [
    aws,
    "lambda",
    "get-function-configuration",
    "--function-name",
    args.function,
    "--query",
    "Environment.Variables",
    "--output",
    "json",
]
if args.region:
    cmd += ["--region", args.region]
proc = subprocess.run(cmd, capture_output=True, text=True)
if proc.returncode != 0:
    sys.exit("AWS CLI error:\n" + proc.stderr.strip())

variables = json.loads(proc.stdout or "null") or {}
lines = ["# Copied from Lambda %s by scripts/pull_env.py. Do not commit.\n" % args.function]
lines += ["%s=%s\n" % (k, v) for k, v in sorted(variables.items())]
(root / ".env").write_text("".join(lines), encoding="utf-8")

print("Wrote %d variables to .env: %s" % (len(variables), ", ".join(sorted(variables))))
