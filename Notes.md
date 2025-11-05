## DDL schemas

- Modified from MySQL to PostgreSQL
- Added DEFERRABLE INITIALLY IMMEDIATE to foreign key constraints to allow temporary violations within a transaction, otherwise it is very hard to put data in multiple tables with foreign keys constraints

## Modifications

- When we generate json files it is impossible to alter tables e.g. change column name or data type
      - we can only add/remove columns or rows
- Theoretically it is possible to change column names/types using sql queries but we keep the ddl schema as something static that describes the current state of the db, so it will no make a lot of sense to change column names/types

## Guardrails and jailbreaks

- Improved prompts to avoid generating invalid data or things that the llm is not capable of doing
- Added Gemini Safety Settings to avoid inappropriate content

## Langfuse
- The main logic functions are now wrapped with langfuse decorators to log inputs/outputs and track performance
- Added jailbreak detection and scoring to langfuse traces for creating synthetic data and modifying data

## Version of app

- no_validation.py - app without data validation
- validation.py - app with data validation
- app_function_calling.py - app with function calling and data validation
- app_sql_function_calling.py - app with function calling and creating and modifying data using SQL - most efficient and reliable one, it works with this library schema which is most complex one

## General questions
- Which version of the app keep?