import logging
import sys
from pathlib import Path

def setup_logger(
    name: str = "app",
    level: int = logging.DEBUG,
    log_file: str = None,
    format_string: str = None
) -> logging.Logger:
    """
    Configure and return a global logger instance.
    
    Args:
        name (str): Logger name, default is "app"
        level (int): Logging level, default is logging.INFO
        log_file (str): Optional path to log file
        format_string (str): Custom format string for log messages
    
    Returns:
        Configured logger instance
    """
    # Create logger
    logger = logging.getLogger(name)
    logger.setLevel(level)
    
    # Prevent duplicate handlers if function is called multiple times
    if logger.handlers:
        return logger
    
    # Default format with timestamp, level, and message
    if format_string is None:
        format_string = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    
    formatter = logging.Formatter(format_string)
    
    # Console handler (stdout)
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)
    
    # File handler (optional)
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        
        file_handler = logging.FileHandler(log_file)
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    
    return logger


# Initialize the global logger
logger = setup_logger(
    name="app",
    level=logging.DEBUG,
)

