import streamlit as st
import pandas as pd 

from src.config.config import config
from src.client.client_setup import get_client
from src.llm_functions.function_calling import (
    generate_synthetic_data_with_function_calling,
    modify_data_with_function_calling
)
from src.database.db_validator import get_postgresql_validator
from src.database.sql_client import get_sql_client

# Initialize client (cached to avoid recreating)
@st.cache_resource
def initialize_client():
    return get_client()

# Initialize the database connection
@st.cache_resource
def initialize_db_validator():
    return get_postgresql_validator()

@st.cache_resource
def initialize_sql_client():
    return get_sql_client()


client = initialize_client()
db_validator = initialize_db_validator()
sql_client = initialize_sql_client()

# Initialize session state
if 'page' not in st.session_state:
    st.session_state.page = "data_generation"

if 'generated_data' not in st.session_state:
    st.session_state.generated_data = None

if 'ddl_schema' not in st.session_state:
    st.session_state.ddl_schema = None

if 'is_valid' not in st.session_state:
    st.session_state.is_valid = False

if 'chat_history' not in st.session_state:
    st.session_state.chat_history = []

if 'chat_messages' not in st.session_state:
    st.session_state.chat_messages = []


st.set_page_config(page_title="Data Assistant", layout="wide")

with st.sidebar:
    st.markdown("# Data Assistant")
    st.markdown("---")
    
    if st.button("⛁ Data Generation", width='stretch'):
        st.session_state.page = "data_generation"
    
    if st.button("💬 Talk to your data", width='stretch'):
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
            label_visibility="collapsed"
        )

        # DDL Schema Upload
        col1, col2 = st.columns([2, 5])
        with col1:
            uploaded_file = st.file_uploader(
                "📤 Upload DDL Schema",
                label_visibility="collapsed",
            )
            if uploaded_file:
                st.session_state.ddl_schema = uploaded_file.read().decode("utf-8")
                st.success("Schema uploaded!")

        with col2:
            st.caption("Supported formats: SQL, JSON")
        
        st.markdown("---")
        
        # Advanced Parameters
        st.subheader("Advanced Parameters")
        
        col_temp, col_tokens = st.columns(2)

        # Temperature Slider
        with col_temp:
            st.markdown("**Temperature**")
            temperature = st.slider("Temperature", 0.0, 2.0, 1.0, 0.05, label_visibility="collapsed")
        
        # Max Tokens Input
        with col_tokens:
            st.markdown("**Max Tokens**")
            max_tokens = st.number_input(
                "Max Tokens", 
                min_value=100, 
                max_value=None,
                value=16000,
                label_visibility="collapsed"
            )

        if st.button("🚀 Generate Data", type="primary", width=250, disabled = not st.session_state.ddl_schema):
            if not db_validator:
                st.error("Database validator is unavailable. Please check the connection configuration.")
                st.stop()
            
            status_placeholder = st.empty()
            
            with status_placeholder:
                st.info(f"🔄 LLM is generating and validating data with function calling...")
            
            with st.spinner(f"LLM is iteratively generating and self-validating data..."):
                
                # Generate data with function calling
                result_tuple = generate_synthetic_data_with_function_calling(
                    client=client,
                    validator=db_validator,
                    ddl_schema=st.session_state.ddl_schema,
                    user_instructions=prompt_input,
                    num_rows=config.generation['num_rows'],
                    temperature=temperature,
                    max_tokens=max_tokens
                )

                generated_data, is_valid, error_message, error_details = result_tuple
                st.session_state.is_valid = is_valid

            # Clear placeholder
            status_placeholder.empty()

            if generated_data and is_valid:
                st.session_state.generated_data = generated_data
                st.success(f"✅ Generated {len(generated_data)} tables! Data passed PostgreSQL validation.")
                st.info("💡 The LLM iteratively validated and fixed the data using function calling.")
            elif generated_data and not is_valid:
                st.warning(f"⚠️ Data generated but FAILED validation after LLM attempts.")
                st.error(f"Last Error: {error_message}")
                st.markdown("---")
                st.markdown("**Detailed Validation Error:**")
                with st.expander("View Error Details", expanded=True):
                    st.json(error_details)
                st.info("💡 The LLM tried multiple times but couldn't fix all validation errors.")
            else:
                st.error(f"❌ Failed to generate data. Please check your schema and try again.")
                if error_message:
                    st.error(f"Error: {error_message}")
                if error_details:
                    with st.expander("View Error Details", expanded=True):
                        st.json(error_details)
    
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
                    "Table", 
                    table_names, 
                    label_visibility="collapsed"
                )
            
            # Display selected table data
            if selected_table:
                table_data = st.session_state.generated_data[selected_table]
                df = pd.DataFrame(table_data)
                st.dataframe(df, width='stretch', hide_index=True)
                
                st.markdown("---")
                
                edit_col, submit_col = st.columns([9, 1])
                with edit_col:
                    modification_feedback = st.text_input(
                        "Quick Edit Instructions",
                        placeholder="Enter quick edit instructions...",
                        label_visibility="collapsed",
                        help="🤖 LLM will use function calling to validate modifications"
                    )
                with submit_col:
                    if st.button("✏️ Submit", type="primary", width='stretch'):
                        if modification_feedback:
                            if not db_validator:
                                st.error("Database validator is unavailable.")
                                st.stop()
                            
                            with st.spinner("🤖 LLM is analyzing, modifying, and validating data..."):
                                # Modify data with function calling
                                updated_data, is_valid, error_message, error_details = modify_data_with_function_calling(
                                    client=client,
                                    validator=db_validator,
                                    ddl_schema=st.session_state.ddl_schema,
                                    user_feedback=modification_feedback,
                                    temperature=temperature,
                                    max_tokens=max_tokens
                                )
                                
                                if updated_data and is_valid:
                                    st.session_state.generated_data = updated_data
                                    st.success(f"✅ Data modified and validated successfully!")
                                    st.info("💡 The LLM used function calling to validate modifications.")
                                    st.rerun()
                                else:
                                    st.error("❌ Failed to apply modifications after validation.")
                                    if error_message:
                                        st.error(f"Error: {error_message}")
                                    if error_details:
                                        with st.expander("View Error Details", expanded=True):
                                            st.json(error_details)
                                    st.info("💡 Original data is still displayed. The LLM couldn't fix all validation errors.")

        else:
            # Show placeholder when no data is generated
            col_header, col_dropdown = st.columns([8, 1])
            with col_header:
                st.subheader("Data Preview")
            with col_dropdown:
                table_select = st.selectbox("Table", ["users"], label_visibility="collapsed")
            
            # Sample data table
            sample_data = pd.DataFrame({
                "ID": ["001", "002", "003"],
                "Name": ["Sample Data 1", "Sample Data 2", "Sample Data 3"],
                "Category": ["Category A", "Category B", "Category A"],
                "Value": [245.30, 127.80, 389.20]
            })
            
            st.dataframe(sample_data, width='stretch', hide_index=True)
            
            st.markdown("---")

            # Quick edit instructions and submit button
            edit_col, submit_col = st.columns([9, 1])
            with edit_col:
                quick_edit = st.text_input(
                    "Quick Edit Instructions",
                    placeholder="Enter quick edit instructions...",
                    label_visibility="collapsed"
                )
            with submit_col:
                st.button("✏️ Submit", type="primary", width='stretch', disabled=True)

# Talk to your data page
elif st.session_state.page == "talk_to_data":
# Top section: Selected Schema Display
    st.markdown("#### Selected Schema")
    
    # Schema selector dropdown
    schema_options = ["What to put here?"]
    selected_schema = st.selectbox(
        "Select Schema",
        options=schema_options,
        label_visibility="collapsed"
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
                # Assistant message with SQL query
                with st.chat_message("assistant", avatar="🤖"):
                    if "sql" in message:
                        # Display SQL query in code block
                        st.code(message["sql"], language="sql")
                    
                    if "result" in message:
                        # Display query results as table
                        if isinstance(message["result"], pd.DataFrame):
                            st.dataframe(message["result"], width='stretch', hide_index=True)
                        else:
                            st.markdown(message["result"])
                    
                    if "plot" in message:
                        # Display plot
                        st.markdown("**📊 " + message["plot"]["title"] + "**")
                        # Placeholder for plot
                        st.info("Bar Plot Visualization", icon="📊")
        
        # Show welcome message if no chat history
        if not st.session_state.chat_history:
            st.info("👋 Ask me questions about your data! I can generate SQL queries and create visualizations for you.", icon="💬")
    
    # Bottom section: Input area
    st.markdown("---")
    
    # Chat input
    col_input, col_send = st.columns([11, 1])
    
    with col_input:
        user_question = st.text_input(
            "Ask a question",
            placeholder="Ask a question about your data...",
            label_visibility="collapsed",
            key="chat_input"
        )
    
    with col_send:
        send_button = st.button("➤", type="primary", use_container_width=True)
    
    # Handle sending message
    if send_button and user_question:
        # Add user message to chat
        st.session_state.chat_history.append({
            "role": "user",
            "content": user_question
        })
        
        # Simulate assistant response (placeholder for now)
        # This will be replaced with actual LLM logic later
        st.session_state.chat_history.append({
            "role": "assistant",
            "sql": "SELECT sale_week, dish_name, weekly_revenue\nFROM WeeklySales\nORDER BY sale_week DESC",
            "result": pd.DataFrame({
                "Week": ["2025-W18"],
                "Dish": ["Classic Burger"],
                "Revenue": ["$3,245"]
            })
        })
        
        # Rerun to show new messages
        st.rerun()