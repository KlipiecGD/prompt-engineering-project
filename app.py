import streamlit as st
import pandas as pd
import os
from dotenv import load_dotenv

from src.config.config import config
from src.client.llm_client import get_client, generate_synthetic_data_with_validation, modify_data_with_validation
from src.database.db_validator import PostgreSQLValidator

load_dotenv()
host = os.getenv("POSTGRES_HOST")
port = os.getenv("POSTGRES_PORT")
database = os.getenv("POSTGRES_DB")
user = os.getenv("POSTGRES_USER")
password = os.getenv("POSTGRES_PASSWORD")

# Initialize client (cached to avoid recreating)
@st.cache_resource
def initialize_client():
    return get_client()

# Initialize the database connection
@st.cache_resource
def initialize_db_validator():
    validator = PostgreSQLValidator(
        host=host,
        port=port,
        database=database,
        user=user,
        password=password
    )
    if validator.connect():
        return validator
    else:
        st.error("Failed to connect to the database.")
        return None


client = initialize_client()
db_validator = initialize_db_validator()

# Initialize session state
if 'page' not in st.session_state:
    st.session_state.page = "data_generation"

if 'generated_data' not in st.session_state:
    st.session_state.generated_data = None

if 'ddl_schema' not in st.session_state:
    st.session_state.ddl_schema = None

if 'is_valid' not in st.session_state:
    st.session_state.is_valid = False

st.set_page_config(page_title="Data Assistant", layout="wide")

with st.sidebar:
    st.markdown("# Data Assistant")
    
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
                
            # Create a placeholder for dynamic updates
            status_placeholder = st.empty()
            progress_placeholder = st.empty()
                
            with status_placeholder:
                st.info(f"🔄 Generating data (attempt 1/{config.generation['max_retries']})...")
            
            # Track progress with a custom callback approach
            # Since we can't modify the function directly in real-time, we'll show spinner
            with st.spinner(f"Generating and validating data..."):
                
                # Generate data with validation
                result_tuple = generate_synthetic_data_with_validation(
                    client=client,
                    validator=db_validator, 
                    ddl_schema=st.session_state.ddl_schema,
                    user_instructions=prompt_input,
                    num_rows=config.generation['num_rows'],
                    temperature=temperature,
                    max_tokens=max_tokens,
                    max_retries=config.generation['max_retries'] 
                )

                generated_data, is_valid, error_message, error_details = result_tuple
                st.session_state.is_valid = is_valid

            # Clear placeholders
            status_placeholder.empty()
            progress_placeholder.empty()

            if generated_data and is_valid:
                st.session_state.generated_data = generated_data
                st.success(f"✅ Generated {len(generated_data)} tables! Data passed PostgreSQL validation.")
            elif generated_data and not is_valid:
                st.warning(f"❌ Data generated but FAILED validation after {config.generation['max_retries']} retries.")
                st.error(f"Last Error: {error_message}")
                st.markdown("---")
                st.markdown("**Detailed Validation Error:**")
                # Show exact error for debugging
                with st.expander("View Error Details", expanded=True):
                    st.json(error_details)
            else:
                # Generic failure (e.g., API error or initial JSON error)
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
                        label_visibility="collapsed"
                    )
                with submit_col:
                    if st.button("✏️ Submit", type="primary", width='stretch'):
                        if modification_feedback:
                            if not db_validator:
                                st.error("Database validator is unavailable.")
                                st.stop()
                            
                            with st.spinner("Analyzing feedback and modifying data..."):
                                # Modify data with validation (fetches from DB internally)
                                updated_data, is_valid, error_message, error_details = modify_data_with_validation(
                                    client=client,
                                    validator=db_validator,
                                    ddl_schema=st.session_state.ddl_schema,
                                    user_feedback=modification_feedback,
                                    temperature=temperature,
                                    max_tokens=max_tokens,
                                    max_retries=config.generation['max_retries']
                                )
                                
                                if updated_data and is_valid:
                                    # Update session state with validated data
                                    st.session_state.generated_data = updated_data
                                    st.rerun()
                                else:
                                    # Modification failed - keep displaying original data
                                    st.error("❌ Failed to apply modifications after validation.")
                                    if error_message:
                                        st.error(f"Error: {error_message}")
                                    if error_details:
                                        with st.expander("View Error Details", expanded=True):
                                            st.json(error_details)
                                    st.info("💡 Original data is still displayed. Please try rephrasing your request.")
                                if updated_data and is_valid:
                                    st.success(f"✅ Data modified and validated successfully!")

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