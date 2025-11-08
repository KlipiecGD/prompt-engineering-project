def extract_from_markdown(code: str, language: str) -> str:
    """
    Extract code snippet from markdown formatted string.
    
    Args:
        code (str): Markdown formatted string   
        language (str): Language identifier (e.g., 'python', 'sql')
    Returns:
        str: Extracted code snippet as string
    """
    if code.startswith(f"```{language}"):
        code = code.split(f"```{language}")[1].split("```")[0].strip()
    elif code.startswith("```"):
        code = code.split("```")[1].split("```")[0].strip()
    return code