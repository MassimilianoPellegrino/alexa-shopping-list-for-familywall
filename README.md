# FamilyWallAlexa

Skill Alexa (it-IT) che aggiunge articoli alla lista della spesa di FamilyWall.
Gira su AWS Lambda `FamilyWallAlexa` (Python 3.12, regione `eu-north-1`).

## Deploy

Ogni push su `main` carica il codice sulla Lambda tramite GitHub Actions
(`.github/workflows/deploy.yml`). Le credenziali AWS sono nei secret del
repository `AWS_ACCESS_KEY_ID` e `AWS_SECRET_ACCESS_KEY`, e appartengono all'utente
IAM `github-deploy-familywall`, che può solo aggiornare il codice di questa Lambda.

## Variabili d'ambiente (sulla Lambda, non nel codice)

| Variabile | A cosa serve |
|---|---|
| `FW_EMAIL`, `FW_PASSWORD` | credenziali FamilyWall |
| `FW_LIST_ID` | ID della lista; se manca la cerca per nome o tipo |
| `FW_LIST_NAME` | nome della lista, usato anche nella risposta di Alexa |
| `FW_SPLIT_AND` | `true`: "latte e pane" diventa due articoli |
| `ALEXA_SKILL_ID` | accetta solo richieste da questa skill |
| `ALEXA_USER_IDS` | accetta solo questi utenti Alexa (separati da virgola) |

## Prova in locale

```
python lambda_function.py list
python lambda_function.py add "latte, pane e uova"
```

Servono `FW_EMAIL` e `FW_PASSWORD` impostate nell'ambiente del terminale.
