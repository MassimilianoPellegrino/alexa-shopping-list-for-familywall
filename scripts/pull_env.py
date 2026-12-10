"""Copia le variabili d'ambiente della Lambda in .env, per le prove in locale.

Uso (dalla cartella del progetto):
    python scripts/pull_env.py

Il file .env contiene anche la password di FamilyWall: e' escluso da git
(.gitignore) e non va condiviso. Serve l'AWS CLI configurata.
"""

import json
import pathlib
import subprocess
import sys

FUNCTION_NAME = "FamilyWallAlexa"
REGION = "eu-north-1"

root = pathlib.Path(__file__).resolve().parent.parent
cmd = [
    "aws", "lambda", "get-function-configuration",
    "--function-name", FUNCTION_NAME,
    "--region", REGION,
    "--query", "Environment.Variables",
    "--output", "json",
]
try:
    proc = subprocess.run(cmd, capture_output=True, text=True)
except FileNotFoundError:
    sys.exit("Comando 'aws' non trovato: installa o configura l'AWS CLI.")
if proc.returncode != 0:
    sys.exit("Errore dall'AWS CLI:\n" + proc.stderr.strip())

variables = json.loads(proc.stdout or "null") or {}
lines = ["# Copiato dalla Lambda %s con scripts/pull_env.py. Non va su git.\n" % FUNCTION_NAME]
lines += ["%s=%s\n" % (k, v) for k, v in sorted(variables.items())]
(root / ".env").write_text("".join(lines), encoding="utf-8")

print("Scritte %d variabili in .env: %s" % (len(variables), ", ".join(sorted(variables))))
