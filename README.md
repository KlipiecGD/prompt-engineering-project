# Synthetic Data Generation & Natural Language Querying with Gemini AI

A conversational AI application that combines synthetic data generation with natural language database querying, powered by Google's Gemini AI through Vertex AI.

## 🎯 Overview

This project provides two main functionalities:
1. **Synthetic Data Generation** - Generate realistic database records from DDL schemas using AI
2. **Natural Language Querying** - Query your database using plain English and get SQL results with visualizations

### Key Technologies
- **LLM**: Google Gemini (via GenAI SDK with Vertex AI authentication)
- **UI Framework**: Streamlit
- **Database**: PostgreSQL
- **Observability**: Langfuse for tracing and monitoring
- **Visualization**: Seaborn/Matplotlib

## ✨ Features

### Tab 1: Data Generation

- **Schema Upload**: Upload DDL schema files (`.sql`, `.txt`, or `.ddl`)
- **Custom Instructions**: Add natural language prompts to guide data generation
- **Configurable Parameters**: Adjust temperature and other generation settings
- **Table Preview**: Review generated data for each table before saving
- **Iterative Refinement**: Modify specific tables with natural language feedback
- **Function Calling**: LLM generates and executes SQL INSERT statements directly
- **Validation**: Automatic constraint validation with iterative error correction

**⚠️ Schema Requirements:**
- DDL schemas must be written in **PostgreSQL syntax**
- Foreign key constraints should be defined as **DEFERRABLE INITIALLY IMMEDIATE** to handle circular dependencies
- Example: `FOREIGN KEY (column) REFERENCES table(column) DEFERRABLE INITIALLY IMMEDIATE`

### Tab 2: Natural Language Querying

- **Conversational Interface**: Chat-based interaction with your database
- **Streaming Responses**: Real-time AI response streaming
- **Automatic SQL Generation**: AI converts questions to SQL queries
- **Advanced SQL Support**: Handles JOINs, aggregations, and complex queries
- **Intelligent Response Types**: AI automatically decides whether to provide:
  - **SQL Query Results**: For data retrieval questions (tables with results)
  - **Visualizations**: For analytical questions (charts and plots)
- **Query History**: Full conversation context maintained

### 🛡️ Guardrails & Security

- **Prompt Injection Detection**: Identifies and blocks jailbreak attempts
- **Topic Enforcement**: Ensures AI stays focused on data generation/querying tasks
- **SQL Injection Prevention**: Validates and sanitizes all generated SQL
- **Schema-Only Operations**: Restricts LLM to data operations (no DDL changes)
- **Observability**: Full request tracing through Langfuse integration

## 📁 Project Structure

```
project-root/
├── src/
│   ├── client/
│   │   └── gemini_client.py           # Gemini API client setup
│   ├── config/
│   │   ├── config.yaml                # Model configuration (YAML)
│   │   ├── config.py                  # Model configuration loader
│   │   └── safety_settings.py         # Gemini safety settings
│   ├── database/
│   │   ├── sql_client.py              # PostgreSQL connection for querying
│   │   └── db_validator.py            # PostgreSQL connection for data generation
│   ├── prompts/
│   │   ├── prompts.yaml               # All prompt templates (YAML)
│   │   └── prompt_loader.py           # Prompt loading utility
│   ├── llm_functions/
│   │   ├── sql_function_calling.py    # Data generation with function calling
│   │   ├── chat_handler.py            # Main chat conversation handler
│   │   ├── chat_querying.py           # SQL query generation for chat
│   │   └── chat_plotting.py           # Visualization generation for chat
│   ├── vector_database/
│   │   ├── table_retriever.py         # Table retrieval for context
│   │   ├── vectorstore.py              # Create vector store from schema
│   │   └── tables_descriptions/        # Table descriptions in JSON format for context
│   ├── logging/
│   │   └── logger.py                  # Application logging setup
│   └── tracing/
│       └── langfuse_client.py         # Langfuse observability integration
├── ui/
│   └── app.py                         # Main Streamlit application
├── ddl_schemas/                       # Sample DDL schema files
│   └── example_schema.sql             # Example PostgreSQL schema
├── generated_plots/                   # Generated visualizations storage
├── .env                               # Environment variables (not in repo)
├── .gitignore                         # Git ignore file
├── requirements.txt                   # Python dependencies
├── Dockerfile                         # Docker configuration
├── docker-compose.yml                 # Docker Compose configuration
├── .dockerignore                      # Docker ignore file
└── README.md                          # Project documentation
```

## 🚀 Setup

### 🧩 Option 1 — Run with Docker 

#### Prerequisites
- Docker Desktop installed and running
- Local PostgreSQL instance running and accessible
- Google Cloud SDK authenticated (`gcloud auth application-default login`)

#### Steps

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd <project-directory>
    ```

2. **Create a `.env` file** in the project root:

   ```env
   POSTGRES_HOST=host.docker.internal
   POSTGRES_PORT=5432
   POSTGRES_DB=your_database
   POSTGRES_USER=your_user
   POSTGRES_PASSWORD=your_password

   GCP_PROJECT_ID=your-gcp-project-id
   GCP_LOCATION=us-central1

   LANGFUSE_PUBLIC_KEY=your_public_key
   LANGFUSE_SECRET_KEY=your_secret_key
   LANGFUSE_HOST=https://cloud.langfuse.com
   ```

3. **Build the image**

   ```bash
   docker compose build
   ```

4. **Run the container**

   ```bash
   docker compose up
   ```

5. **Access the app**
   [http://localhost:8501](http://localhost:8501)

---

### ⚙️ Option 2 — Run Locally (Without Docker)

#### Prerequisites

* Python 3.12+
* PostgreSQL database
* Google Cloud Platform account with Vertex AI enabled
* Langfuse account (optional, for observability)

#### Steps

1. **Clone the repository**

   ```bash
   git clone <repository-url>
   cd <project-directory>
   ```

2. **Install dependencies**

   ```bash
   pip install -r requirements.txt
   ```

3. **Create a `.env` file**

   ```env
   POSTGRES_HOST=localhost
   POSTGRES_PORT=5432
   POSTGRES_DB=your_database
   POSTGRES_USER=your_user
   POSTGRES_PASSWORD=your_password

   GCP_PROJECT_ID=your-gcp-project-id
   GCP_LOCATION=us-central1

   LANGFUSE_PUBLIC_KEY=your_public_key
   LANGFUSE_SECRET_KEY=your_secret_key
   LANGFUSE_HOST=https://cloud.langfuse.com
   ```

4. **Authenticate GCP**

   ```bash
   gcloud auth application-default login
   ```

5. **Ensure PostgreSQL is running**

6. **Run the application**

   ```bash
   streamlit run ui/app.py
   ```

Access at [http://localhost:8501](http://localhost:8501)


## 📖 Usage

### Data Generation Workflow

1. Navigate to the **Data Generation** tab
2. Upload your DDL schema file (`.sql`, `.txt`, or `.ddl`)
   - **Important**: Ensure foreign keys are defined as DEFERRABLE INITIALLY IMMEDIATE for schemas with circular dependencies
3. (Optional) Add custom instructions for data characteristics
4. Adjust generation parameters (temperature, number of tokens allowed, etc.)
5. Click **Generate Data** to create synthetic data
6. Review the generated data in table previews
7. Modify specific tables by entering refinement prompts and clicking **Submit**

**Example Schema with Deferrable Constraints:**
```sql
CREATE TABLE Departments (
    department_id SERIAL PRIMARY KEY,
    name VARCHAR(100),
    manager_id INT
);

CREATE TABLE Employees (
    employee_id SERIAL PRIMARY KEY,
    first_name VARCHAR(100) NOT NULL,
    department_id INT REFERENCES Departments(department_id) DEFERRABLE INITIALLY IMMEDIATE
);

ALTER TABLE Departments
ADD CONSTRAINT FK_Departments_ManagerID
FOREIGN KEY (manager_id) REFERENCES Employees(employee_id) 
DEFERRABLE INITIALLY IMMEDIATE;
```

**Example Instructions:**
- "Generate 50 rows per table with realistic names and addresses"
- "Use dates from the last 5 years"
- "Make sure email addresses follow company domain @example.com"

### Natural Language Querying Workflow

1. Navigate to the **Talk to your data** tab
2. Type your question in natural language
3. The AI will automatically decide the best response format:
   - **For data retrieval questions**: Shows the generated SQL query and tabular results
   - **For analytical questions**: Generates and displays a visualization
4. Continue the conversation to refine or ask follow-up questions

**Example Queries:**

*Data Retrieval (SQL Query Response):*
- "Show me the top 10 customers by total purchase amount"
- "List all books published after 2020"
- "What are the contact details for members in California?"

*Analytical (Visualization Response):*
- "Create a chart showing book loans per month for the last year"
- "Plot the distribution of membership types"
- "Show me a bar chart of revenue by branch"

## 🏗️ Architecture

### Evolution of Implementation

The project architecture evolved through several iterations:

1. **Initial Version**: LLM generated JSON data displayed in UI only
2. **Database Integration**: Added PostgreSQL validation and storage
3. **Function Calling**: Implemented iterative validation with function calling
4. **SQL Generation** (Current): LLM generates SQL queries directly - most efficient and reliable approach

### Current Architecture

**Data Generation:**
```
User Input (DDL + Instructions)
    ↓
Gemini AI (Function Calling)
    ↓
SQL INSERT Generation
    ↓
PostgreSQL Execution & Validation
    ↓
Error Feedback Loop (if needed)
    ↓
Success → Data Stored
```

**Natural Language Querying:**
```
User Question
    ↓
Gemini AI (Chat Handler)
    ↓
Decision: Query or Visualization?
    ├─→ SQL SELECT Generation → Results Table
    └─→ Data Analysis → Plot Generation → Saved to generated_plots/
    ↓
Streamed Response
```

## 🔧 Configuration

### Model Parameters

Adjust in `src/config/config.py`:
 - model:
   - name: `gemini-2.5-flash`
 - generation:
   - `top_p: 0.95`
   - `top_k: 40`
   - `num_rows: 5`
   - `max_retries: 5`

### Safety Settings

Configure content filtering in `src/config/safety_settings.py`

### Guardrails

Prompt injection detection and topic enforcement are implemented in the system prompts and validated at runtime.

## 📊 Observability

All LLM interactions are traced through Langfuse, providing:
- Request/response logging
- Token usage tracking
- Latency monitoring
- Error tracking
- Conversation flows

Access your Langfuse dashboard to analyze application performance and behavior.


