import streamlit as st
import pandas as pd
import time

from src.config.config import config
from src.client.client_setup import get_client
from src.tracing.langfuse_client import initialize_langfuse
from src.llm_functions.sql_function_calling import (
    generate_synthetic_data_with_function_calling_sql,
)
from src.llm_functions.sql_fuction_calling_modifying_with_rag import (
    modify_data_with_rag_sql,
)
from src.vector_database.table_retriever import TableRetriever
from src.llm_functions.chat_handler import handle_chat_message
from src.database.db_validator import get_postgresql_validator
from src.database.sql_client import get_sql_client
from src.logging.logger import logger
from src.llm_functions.schema_conversion import convert_schema


# Initialize client (cached to avoid recreating)
@st.cache_resource
def initialize_client():
    return get_client()


# Initialize the database connection
@st.cache_resource
def initialize_db_validator():
    return get_postgresql_validator()


# Initialize SQL client for executing queries
@st.cache_resource
def initialize_sql_client():
    return get_sql_client()


# Initialize Langfuse once at app startup
@st.cache_resource
def initialize_langfuse_client():
    return initialize_langfuse()


# Initialize table retriever for RAG
@st.cache_resource
def initialize_table_retriever():
    return TableRetriever(
        google_client=client,
        chroma_db_path=config.vector_database["persist_directory"],
    )


client = initialize_client()
db_validator = initialize_db_validator()
sql_client = initialize_sql_client()
langfuse_client = initialize_langfuse_client()
table_retriever = initialize_table_retriever()

# Initialize session state
if "page" not in st.session_state:
    st.session_state.page = "data_generation"

if "generated_data" not in st.session_state:
    st.session_state.generated_data = None

if "ddl_schema" not in st.session_state:
    st.session_state.ddl_schema = None

if "original_schema" not in st.session_state:
    st.session_state.original_schema = None

if "is_valid" not in st.session_state:
    st.session_state.is_valid = False

if "chat_history" not in st.session_state:
    st.session_state.chat_history = []

if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = []

if "generation_status" not in st.session_state:
    st.session_state.generation_status = None

if "modification_status" not in st.session_state:
    st.session_state.modification_status = None

if "schema_upload_status" not in st.session_state:
    st.session_state.schema_upload_status = None

if "schema_conversion_status" not in st.session_state:
    st.session_state.schema_conversion_status = None


st.set_page_config(page_title="Data Assistant", layout="wide")

with st.sidebar:
    st.markdown("# Data Assistant")
    st.markdown("---")

    if st.button("⛁ Data Generation", width="stretch"):
        st.session_state.page = "data_generation"

    if st.button("💬 Talk to your data", width="stretch"):
        st.session_state.page = "talk_to_data"

if st.session_state.page == "data_generation":
    # First Container: Prompt and Parameters
    with st.container(border=True):
        # Prompt Input
        st.subheader("Prompt")
        prompt_input = st.text_area(
            "Prompt",
            placeholder="Enter your prompt here...",
            height=60,
            label_visibility="collapsed",
        )

        # DDL Schema Upload
        col1, col2 = st.columns([2, 5])
        with col1:
            uploaded_file = st.file_uploader(
                "📤 Upload DDL Schema",
                label_visibility="collapsed",
            )
            if uploaded_file is not None:
                new_schema = uploaded_file.read().decode("utf-8")
                # Only process if it's a different schema than what we've already processed
                if st.session_state.original_schema != new_schema:
                    st.session_state.schema_upload_status = None
                    st.session_state.schema_conversion_status = None
                    
                    # Convert schema to PostgreSQL format
                    with st.spinner("Converting schema to PostgreSQL format..."):
                        try:
                            converted_schema, was_converted = convert_schema(new_schema)
                            
                            if converted_schema is None:
                                st.error("❌ Schema conversion failed after maximum attempts. Please check your schema.")
                                st.session_state.original_schema = None
                                st.session_state.ddl_schema = None
                            else:
                                st.session_state.original_schema = new_schema  # Store original
                                st.session_state.ddl_schema = converted_schema  # Store converted
                                st.session_state.schema_upload_status = True
                                st.session_state.schema_conversion_status = {
                                    "converted": was_converted,
                                    "message": "Schema converted to PostgreSQL format" if was_converted 
                                              else "Schema already in PostgreSQL format"
                                }
                        except Exception as e:
                            st.error(f"❌ Error during schema conversion: {str(e)}")
                            st.session_state.original_schema = None
                            st.session_state.ddl_schema = None

        with col2:
            st.caption("Supported formats: SQL, JSON")

        # Display dismissible schema upload status
        if st.session_state.schema_upload_status:
            col_msg, col_btn = st.columns([10, 1])
            with col_msg:
                st.success("✅ Schema uploaded successfully!")
            with col_btn:
                if st.button("✕", key="close_schema", help="Dismiss"):
                    st.session_state.schema_upload_status = None
                    st.rerun()

        # Display dismissible schema conversion status
        if st.session_state.schema_conversion_status:
            col_msg, col_btn = st.columns([10, 1])
            with col_msg:
                conversion_info = st.session_state.schema_conversion_status
                if conversion_info["converted"]:
                    st.info(f"ℹ️ {conversion_info['message']}")
                else:
                    st.info(f"ℹ️ {conversion_info['message']} - no changes needed")
            with col_btn:
                if st.button("✕", key="close_conversion", help="Dismiss"):
                    st.session_state.schema_conversion_status = None
                    st.rerun()

        st.markdown("---")

        # Advanced Parameters
        st.subheader("Advanced Parameters")

        col_temp, col_tokens = st.columns(2)

        # Temperature Slider
        with col_temp:
            st.markdown("**Temperature**")
            temperature = st.slider(
                "Temperature", 0.0, 2.0, 1.0, 0.05, label_visibility="collapsed"
            )

        # Max Tokens Input
        with col_tokens:
            st.markdown("**Max Tokens**")
            max_tokens = st.number_input(
                "Max Tokens",
                min_value=100,
                max_value=None,
                value=25000,
                label_visibility="collapsed",
            )

        if st.button(
            "🚀 Generate Data",
            type="primary",
            width=250,
            disabled=not st.session_state.ddl_schema,
        ):
            # Clear previous statuses when generating new data
            st.session_state.generation_status = None
            st.session_state.modification_status = None

            if not db_validator:
                st.error(
                    "Database validator is unavailable. Please check the connection configuration."
                )
                st.stop()

            status_placeholder = st.empty()

            with status_placeholder:
                st.info(
                    f"🔄 LLM is generating and validating data with function calling..."
                )

            with st.spinner(
                f"LLM is iteratively generating and self-validating data..."
            ):
                # Generate data with function calling
                result_tuple = generate_synthetic_data_with_function_calling_sql(
                    client=client,
                    validator=db_validator,
                    ddl_schema=st.session_state.ddl_schema,
                    user_instructions=prompt_input,
                    num_rows=config.generation.get("default_num_rows", 5),
                    temperature=temperature,
                    max_tokens=max_tokens,
                )

                generated_data, is_valid, error_message, error_details = result_tuple
                st.session_state.is_valid = is_valid

            # Clear placeholder
            status_placeholder.empty()

            if generated_data and is_valid:
                st.session_state.generated_data = generated_data
                st.session_state.generation_status = {
                    "type": "success",
                    "message": f"✅ Generated {len(generated_data)} tables! Data passed PostgreSQL validation.",
                }
                st.rerun()
            elif generated_data and not is_valid:
                st.session_state.generation_status = {
                    "type": "warning",
                    "message": f"⚠️ Data generated but failed validation after LLM attempts.",
                    "error_message": error_message,
                    "error_details": error_details,
                }
                st.rerun()
            else:
                st.session_state.generation_status = {
                    "type": "error",
                    "message": f"❌ Failed to generate data. Please check your schema and try again. Consider more tokens or a different prompt.",
                    "error_message": error_message,
                    "error_details": error_details,
                }
                st.rerun()

        # Display dismissible generation status
        if st.session_state.generation_status:
            status = st.session_state.generation_status

            if status["type"] == "success":
                col_msg, col_btn = st.columns([10, 1])
                with col_msg:
                    st.success(status["message"])
                with col_btn:
                    if st.button("✕", key="close_generation", help="Dismiss"):
                        st.session_state.generation_status = None
                        st.rerun()

            elif status["type"] == "warning":
                col_msg, col_btn = st.columns([10, 1])
                with col_msg:
                    st.warning(status["message"])
                with col_btn:
                    if st.button("✕", key="close_generation", help="Dismiss"):
                        st.session_state.generation_status = None
                        st.rerun()
                st.error(f"Last Error: {status.get('error_message', '')}")
                st.markdown("---")
                st.markdown("**Detailed Validation Error:**")
                with st.expander("View Error Details", expanded=True):
                    st.json(status.get("error_details", {}))
                st.info(
                    "💡 The LLM tried multiple times but couldn't fix all validation errors."
                )

            elif status["type"] == "error":
                col_msg, col_btn = st.columns([10, 1])
                with col_msg:
                    st.error(status["message"])
                with col_btn:
                    if st.button("✕", key="close_generation", help="Dismiss"):
                        st.session_state.generation_status = None
                        st.rerun()
                if status.get("error_message"):
                    st.error(f"Error: {status['error_message']}")
                if status.get("error_details"):
                    with st.expander("View Error Details", expanded=True):
                        st.json(status["error_details"])

    st.markdown("")

    # Second Container: Data Preview and Quick Edit
    with st.container(border=True):
        if st.session_state.generated_data and st.session_state.is_valid:
            table_names = list(st.session_state.generated_data.keys())

            col_header, col_dropdown = st.columns([8, 1])
            with col_header:
                st.subheader("Data Preview")
            with col_dropdown:
                selected_table = st.selectbox(
                    "Table", table_names, label_visibility="collapsed"
                )

            # Display selected table data
            if selected_table:
                table_data = st.session_state.generated_data[selected_table]
                df = pd.DataFrame(table_data)
                st.dataframe(df, width="stretch", hide_index=True)

                st.markdown("---")

                edit_col, submit_col = st.columns([9, 1])
                with edit_col:
                    modification_feedback = st.text_input(
                        "Quick Edit Instructions",
                        placeholder="Enter quick edit instructions...",
                        label_visibility="collapsed",
                        help="🤖 LLM will use function calling to validate modifications",
                    )
                with submit_col:
                    if st.button("✏️ Submit", type="primary", width="stretch"):
                        if modification_feedback:
                            # Clear previous modification status when starting new modification
                            st.session_state.modification_status = None

                            if not db_validator:
                                st.error("Database validator is unavailable.")
                                st.stop()

                            with st.spinner(
                                "🤖 LLM is analyzing, modifying, and validating data..."
                            ):
                                # Modify data with function calling
                                (
                                    updated_data,
                                    is_updated_valid,
                                    error_message,
                                    error_details,
                                    modified_tables,
                                    relevant_tables_found,
                                ) = modify_data_with_rag_sql(
                                    client=client,
                                    validator=db_validator,
                                    ddl_schema=st.session_state.ddl_schema,
                                    user_feedback=modification_feedback,
                                    temperature=temperature,
                                    max_tokens=max_tokens,
                                    retriever=table_retriever,
                                    n_tables=config.rag.get("top_n", 5),
                                    use_rag=True,
                                )

                                if updated_data and is_updated_valid:
                                    st.session_state.generated_data = updated_data

                                    # Format table names for display
                                    tables_str = (
                                        ", ".join(modified_tables)
                                        if modified_tables
                                        else "unknown tables"
                                    )

                                    st.session_state.modification_status = {
                                        "type": "success",
                                        "message": f"✅ Data modified and validated successfully!",
                                        "modified_tables": modified_tables,
                                        "relevant_tables_found": relevant_tables_found,
                                    }
                                    st.rerun()
                                else:
                                    st.session_state.modification_status = {
                                        "type": "error",
                                        "message": "❌ Failed to apply modifications after validation.",
                                        "error_message": error_message,
                                        "error_details": error_details,
                                    }
                                    st.rerun()

                # Display dismissible modification status
                if st.session_state.modification_status:
                    mod_status = st.session_state.modification_status
                    if mod_status["type"] == "success":
                        col_msg, col_btn = st.columns([10, 1])
                        with col_msg:
                            modified_tables = mod_status.get("modified_tables", [])
                            relevant_tables = mod_status.get(
                                "relevant_tables_found", []
                            )
                            if modified_tables:
                                tables_str = ", ".join(modified_tables)
                                st.success(
                                    f"{mod_status['message']} Modified tables: **{tables_str}**"
                                )
                            else:
                                st.success(mod_status["message"])
                            if relevant_tables:
                                relevant_str = ", ".join(relevant_tables)
                                st.info(
                                    f"ℹ️ Relevant tables found by RAG: **{relevant_str}**"
                                )
                        with col_btn:
                            if st.button("✕", key="close_modification", help="Dismiss"):
                                st.session_state.modification_status = None
                                st.rerun()

                    elif mod_status["type"] == "error":
                        col_msg, col_btn = st.columns([10, 1])
                        with col_msg:
                            st.error(mod_status["message"])
                        with col_btn:
                            if st.button("✕", key="close_modification", help="Dismiss"):
                                st.session_state.modification_status = None
                                st.rerun()
                        if mod_status.get("error_message"):
                            st.error(f"Error: {mod_status['error_message']}")
                        if mod_status.get("error_details"):
                            with st.expander("View Error Details", expanded=True):
                                st.json(mod_status["error_details"])
                        st.info(
                            "💡 Original data is still displayed. The LLM couldn't fix all validation errors."
                        )

        else:
            # Show placeholder when no data is generated
            col_header, col_dropdown = st.columns([8, 1])
            with col_header:
                st.subheader("Data Preview")
            with col_dropdown:
                table_select = st.selectbox(
                    "Table", ["users"], label_visibility="collapsed"
                )

            # Sample data table
            sample_data = pd.DataFrame(
                {
                    "ID": ["001", "002", "003"],
                    "Name": ["Sample Data 1", "Sample Data 2", "Sample Data 3"],
                    "Category": ["Category A", "Category B", "Category A"],
                    "Value": [245.30, 127.80, 389.20],
                }
            )

            st.dataframe(sample_data, width="stretch", hide_index=True)

            st.markdown("---")

            # Quick edit instructions and submit button
            edit_col, submit_col = st.columns([9, 1])
            with edit_col:
                quick_edit = st.text_input(
                    "Quick Edit Instructions",
                    placeholder="Enter quick edit instructions...",
                    label_visibility="collapsed",
                )
            with submit_col:
                st.button("✏️ Submit", type="primary", width="stretch", disabled=True)

# Talk to your data page
elif st.session_state.page == "talk_to_data":
    # Initialize processing flag if not exists
    if "is_processing" not in st.session_state:
        st.session_state.is_processing = False

    # Top section: Selected Schema Display
    st.markdown("#### Selected Schema")

    # Display DDL schema if available
    if st.session_state.ddl_schema:
        with st.expander("View Schema", expanded=False):
            st.code(st.session_state.ddl_schema, language="sql")
    else:
        st.warning(
            "⚠️ No schema loaded. Please generate data first on the Data Generation page."
        )

    st.markdown("---")

    # Chat container - scrollable area for conversation
    chat_container = st.container(height=650)

    with chat_container:
        # Display chat history
        for i, message in enumerate(st.session_state.chat_history):
            if message["role"] == "user":
                # User message
                with st.chat_message("user", avatar="👤"):
                    st.markdown(message["content"])

            elif message["role"] == "assistant":
                # Assistant message
                with st.chat_message("assistant", avatar="🤖"):
                    # Display text content
                    if "text" in message:
                        st.markdown(message["text"])

                    # Display SQL query if present
                    if "sql_query" in message:
                        st.markdown("**SQL Query:**")
                        st.code(message["sql_query"], language="sql")

                    # Display query results as table
                    if "result_df" in message:
                        st.markdown("**Query Results:**")
                        result_df = message["result_df"]
                        if isinstance(result_df, pd.DataFrame) and not result_df.empty:
                            st.dataframe(result_df, width="stretch", hide_index=True)
                        elif isinstance(result_df, pd.DataFrame) and result_df.empty:
                            st.info("Query returned no results.")

                    # Display plot if present
                    if "plot_path" in message:
                        st.markdown("**📊 Visualization:**")
                        try:
                            st.image(message["plot_path"], width="stretch")
                        except Exception as e:
                            st.error(f"Error displaying plot: {e}")

                    # Display error if present
                    if "error" in message:
                        st.error(f"❌ {message['error']}")

        # If processing, show the assistant's response being generated
        if st.session_state.is_processing:
            with st.chat_message("assistant", avatar="🤖"):
                status_placeholder = st.empty()
                text_placeholder = st.empty()
                sql_placeholder = st.empty()
                result_placeholder = st.empty()
                plot_placeholder = st.empty()

                # Initialize assistant message
                assistant_message = {"role": "assistant"}

                # For streaming text
                streamed_text = ""

                try:
                    # Stream the response
                    for chunk in handle_chat_message(
                        client=client,
                        sql_client=sql_client,
                        ddl_schema=st.session_state.ddl_schema,
                        messages=st.session_state.chat_messages,
                        temperature=config.chat.get("chat_temperature", 0.7),
                        max_tokens=config.chat.get("max_tokens", 4000),
                    ):
                        if chunk["type"] == "function_call":
                            # Stream status message character by character
                            status_msg = f"🔄 {chunk['content']}"
                            temp_status = ""
                            for char in status_msg:
                                temp_status += char
                                status_placeholder.info(temp_status)
                                time.sleep(0.01)

                        elif chunk["type"] == "function_response":
                            function_name = chunk["function_name"]

                            if function_name == "sql_generation":
                                # Display SQL query with streaming effect
                                sql_placeholder.markdown("**SQL Query:**")
                                sql_query = chunk["sql_query"]
                                temp_sql = ""

                                # Stream SQL query
                                sql_code_placeholder = sql_placeholder.empty()
                                for char in sql_query:
                                    temp_sql += char
                                    sql_code_placeholder.code(temp_sql, language="sql")
                                    time.sleep(0.005)

                                # Display results
                                result_placeholder.markdown("**Query Results:**")
                                if not chunk["result_df"].empty:
                                    result_placeholder.dataframe(
                                        chunk["result_df"],
                                        width="stretch",
                                        hide_index=True,
                                    )
                                else:
                                    result_placeholder.info(
                                        "Query returned no results."
                                    )

                                # Save to assistant message
                                assistant_message["sql_query"] = chunk["sql_query"]
                                assistant_message["result_df"] = chunk["result_df"]

                            elif function_name == "plot_generation":
                                # Display plot
                                plot_placeholder.markdown("**📊 Visualization:**")
                                plot_placeholder.image(
                                    chunk["plot_path"], width="stretch"
                                )

                                # Save to assistant message
                                assistant_message["plot_path"] = chunk["plot_path"]

                            # Stream success message
                            success_msg = f"✅ {chunk['content']}"
                            temp_status = ""
                            for char in success_msg:
                                temp_status += char
                                status_placeholder.success(temp_status)
                                time.sleep(0.01)

                            # Clear status after a moment
                            time.sleep(0.5)
                            status_placeholder.empty()

                        elif chunk["type"] == "text":
                            # Stream text response character by character
                            text_content = chunk.get("content", "")
                            for char in text_content:
                                streamed_text += char
                                text_placeholder.markdown(streamed_text)
                                time.sleep(0.02)

                            assistant_message["text"] = streamed_text

                        elif chunk["type"] == "error":
                            # Stream error message
                            error_msg = f"❌ {chunk['content']}"
                            temp_error = ""
                            for char in error_msg:
                                temp_error += char
                                status_placeholder.error(temp_error)
                                time.sleep(0.01)

                            assistant_message["error"] = chunk["content"]

                        elif chunk["type"] == "complete":
                            status_placeholder.empty()
                            break

                    # Add assistant message to chat history (for display)
                    st.session_state.chat_history.append(assistant_message)

                    # Add assistant response to messages (for LLM context)
                    if (
                        "sql_query" in assistant_message
                        and "result_df" in assistant_message
                    ):
                        result_count = len(assistant_message["result_df"])
                        summary = f"I executed a SQL query and returned {result_count} result(s)."
                        st.session_state.chat_messages.append(
                            {"role": "assistant", "content": summary}
                        )
                        logger.info(f"Added SQL response to conversation: {summary}")

                    elif "plot_path" in assistant_message:
                        summary = "I created a visualization based on the data."
                        st.session_state.chat_messages.append(
                            {"role": "assistant", "content": summary}
                        )
                        logger.info(f"Added plot response to conversation: {summary}")

                    elif "text" in assistant_message:
                        st.session_state.chat_messages.append(
                            {"role": "assistant", "content": assistant_message["text"]}
                        )
                        logger.info(f"Added text response to conversation")

                    elif "error" in assistant_message:
                        summary = f"An error occurred: {assistant_message['error']}"
                        st.session_state.chat_messages.append(
                            {"role": "assistant", "content": summary}
                        )
                        logger.info(f"Added error response to conversation")
                    else:
                        summary = "Request completed."
                        st.session_state.chat_messages.append(
                            {"role": "assistant", "content": summary}
                        )
                        logger.info(f"Added generic response to conversation")

                    logger.info(
                        f"Conversation now has {len(st.session_state.chat_messages)} total messages"
                    )

                except Exception as e:
                    error_msg = f"Error processing request: {str(e)}"
                    # Stream error message
                    temp_error = ""
                    for char in error_msg:
                        temp_error += char
                        status_placeholder.error(temp_error)
                        time.sleep(0.01)

                    logger.error(f"Chat error: {error_msg}")

                    st.session_state.chat_messages.append(
                        {"role": "assistant", "content": f"Error: {str(e)}"}
                    )

                finally:
                    # Done processing
                    st.session_state.is_processing = False
                    st.rerun()

        # Show welcome message if no chat history
        if not st.session_state.chat_history and not st.session_state.is_processing:
            st.info(
                "👋 Ask me questions about your data! I can generate SQL queries and create visualizations for you.",
                icon="💬",
            )

    # Bottom section: Input area
    st.markdown("---")

    # Chat input
    col_input, col_send = st.columns([11, 1])

    with col_input:
        user_question = st.text_input(
            "Ask a question",
            placeholder="Ask a question about your data...",
            label_visibility="collapsed",
            key="chat_input",
            disabled=st.session_state.is_processing,  # Disable while processing
        )

    with col_send:
        send_button = st.button(
            "➤",
            type="primary",
            width="stretch",
            disabled=st.session_state.is_processing,  # Disable while processing
        )

    # Handle sending message
    if send_button and user_question and not st.session_state.is_processing:
        if not st.session_state.ddl_schema:
            st.error("Please generate data first before chatting.")
        else:
            # Add user message to chat history
            st.session_state.chat_history.append(
                {"role": "user", "content": user_question}
            )

            # Add to messages for LLM
            st.session_state.chat_messages.append(
                {"role": "user", "content": user_question}
            )

            # Debug logging
            logger.info(f"=== NEW USER MESSAGE ===")
            logger.info(
                f"Total messages in conversation: {len(st.session_state.chat_messages)}"
            )
            logger.info(f"User question: {user_question}")

            # Set processing flag
            st.session_state.is_processing = True

            # Rerun to show user message and start processing
            st.rerun()
