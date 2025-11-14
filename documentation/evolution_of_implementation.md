# Evolution of Implementation

## First Version
- LLM generated JSON both for creating data and modifications.
- No database integration; all data was displayed directly in the UI without validation.

## Second Version
- Introduced PostgreSQL database for validating and storing generated data.
- LLM still generated JSON, but now it was validated against the database schema before being stored.

## Third Version
- Implemented function calling to allow the LLM to iteratively validate and correct its JSON output.
- This improved accuracy but added complexity and latency due to multiple LLM calls and struggles with some complex schemas.

## Fourth Version
- Shifted to generating SQL queries directly from the LLM instead of JSON.
- SQL queries are executed against the PostgreSQL database, leveraging its built-in validation.
- This approach proved to be more efficient and reliable, reducing the number of LLM calls and improving overall performance.
- Current architecture focuses on SQL generation as the primary method for data manipulation.

## Current Version
- Added RAG (Retrieval-Augmented Generation) to enhance LLM responses with relevant context from vector databases for modifications.
- Logic is the same as the fourth version.

## Potential Improvements
- Add SQL schema automatic converting for other databases like MySQL, SQLite, etc.
- Add automatic JSON description generation for new ddl schemas to allow using RAG.

For time comparison of second, third and fourth versions, refer to `documentation/time_comparison.md`. It shows that SQL generation is the best approach in terms of speed and reliability.