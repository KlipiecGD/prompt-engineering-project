import streamlit as st
import pandas as pd

from src.config.config import config
from src.client.client_setup import get_client
from src.client.no_validation import generate_synthetic_data, modify_data_based_on_feedback

# Initialize client (cached to avoid recreating)
@st.cache_resource
def initialize_client():
    return get_client()

client = initialize_client()

# Initialize session state
if 'page' not in st.session_state:
    st.session_state.page = "data_generation"

if 'generated_data' not in st.session_state:
    st.session_state.generated_data = None

if 'ddl_schema' not in st.session_state:
    st.session_state.ddl_schema = None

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
            with st.spinner("Generating data..."):
                generated_data = generate_synthetic_data(
                    client,
                    st.session_state.ddl_schema,
                    prompt_input,
                    config.generation['num_rows'],
                    temperature,
                    max_tokens
                )
                if generated_data:
                    st.session_state.generated_data = generated_data
                    st.success(f"Generated {len(generated_data)} tables!")
                else:
                    st.error("Failed to generate data. Please check your schema and try again.")
    
    st.markdown("")  
    
    # Second Container: Data Preview and Quick Edit
    with st.container(border=True):
        if st.session_state.generated_data:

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
                        "Edit Instructions",
                        placeholder="Enter quick edit instructions...",
                        label_visibility="collapsed"
                    )
                with submit_col:
                    if st.button("✏️ Submit", type="primary", width='stretch'):
                        if modification_feedback:
                            with st.spinner("Analyzing feedback and modifying data..."):
                                modified_tables = modify_data_based_on_feedback(
                                    client,
                                    st.session_state.generated_data,
                                    st.session_state.ddl_schema,
                                    modification_feedback,
                                    temperature,
                                    max_tokens
                                )
                                if modified_tables:
                                    # Update only the modified tables
                                    for table_name, new_data in modified_tables.items():
                                        st.session_state.generated_data[table_name] = new_data
                                    
                                    modified_table_names = ", ".join(modified_tables.keys())
                                    st.success(f"Updated tables: {modified_table_names}")
                                    st.rerun()
                                else:
                                    st.error("Failed to modify data. Please try rephrasing your request.")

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
                    "Edit Instructions",
                    placeholder="Enter quick edit instructions...",
                    label_visibility="collapsed"
                )
            with submit_col:
                st.button("✏️ Submit", type="primary", width='stretch', disabled=True)