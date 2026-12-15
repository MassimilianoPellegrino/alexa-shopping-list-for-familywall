"""Alexa skill (Italian and English) that adds items to the FamilyWall shopping list.

Modules:
  config      settings read from environment variables
  familywall  client for FamilyWall's private web API
  categories  matching spoken names to categories, past items and suggestions
  synonyms    everyday names of FamilyWall's built-in categories
  languages   per-language parsing rules and spoken replies
  speech      turns what the user said into items and a category
  alexa       Alexa request handling: authorization, intents, spoken replies

The AWS Lambda entry point is lambda_function.lambda_handler, in src/.
Standard library only: the package needs no dependencies on the Lambda.
"""
