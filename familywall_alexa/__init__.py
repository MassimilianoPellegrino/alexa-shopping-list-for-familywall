"""Alexa skill (it-IT) that adds items to the FamilyWall shopping list.

Modules:
  config      settings read from environment variables
  familywall  client for FamilyWall's private web API
  speech      turns what the user said into a list of items
  alexa       Alexa request handling: authorization, intents, spoken replies

The AWS Lambda entry point is lambda_function.lambda_handler, at the repository root.
Standard library only: the package needs no dependencies on the Lambda.
"""
