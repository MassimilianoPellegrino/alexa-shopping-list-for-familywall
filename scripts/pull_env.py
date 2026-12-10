"""Copia le variabili d'ambiente della Lambda in .env, per le prove in locale.

Uso (dalla cartella del progetto):
    python scripts/pull_env.py

Il file .env contiene anche la password di FamilyWall: e' escluso da git
(.gitignore) e non va condiviso. Serve l'AWS CLI configurata.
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
    """Cerca l'AWS CLI nel PATH e, su Windows, nelle cartelle d'installazione.

    Un terminale aperto prima di installare la CLI (o quello di un editor)
    puo' avere un PATH vecchio in cui 'aws' non c'e'.
    """
    found = shutil.which("aws")
    if found:
        return found
    candidates = []
    if os.environ.get("LOCALAPPDATA"):  # installazione "solo per l'utente"
        candidates.append(pathlib.Path(os.environ["LOCALAPPDATA"], "Programs", "Amazon", "AWSCLIV2", "aws.exe"))
    if os.environ.get("ProgramFiles"):  # installazione per tutto il PC
        candidates.append(pathlib.Path(os.environ["ProgramFiles"], "Amazon", "AWSCLIV2", "aws.exe"))
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return None


aws = find_aws()
if not aws:
    sys.exit("Comando 'aws' non trovato: installa l'AWS CLI o riapri il terminale.")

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
    sys.exit("Errore dall'AWS CLI:\n" + proc.stderr.strip())

variables = json.loads(proc.stdout or "null") or {}
lines = ["# Copiato dalla Lambda %s con scripts/pull_env.py. Non va su git.\n" % FUNCTION_NAME]
lines += ["%s=%s\n" % (k, v) for k, v in sorted(variables.items())]
(root / ".env").write_text("".join(lines), encoding="utf-8")

print("Scritte %d variabili in .env: %s" % (len(variables), ", ".join(sorted(variables))))
