import yaml
from pathlib import Path
from typing import Any, Optional


class Config:
    """Configuration class that loads and provides access to config values."""

    def __init__(self, config_path: str = "src/config/config.yaml") -> None:
        """
        Initialize configuration from YAML file.

        Args:
            config_path (str): Path to the config YAML file, defaults to "src/config/config.yaml"
        """
        config_file = Path(config_path)

        if not config_file.exists():
            raise FileNotFoundError(f"Configuration file not found: {config_path}")

        with open(config_file, "r") as f:
            self._config = yaml.safe_load(f)

    def get(self, key_path: str, default: Optional[Any] = None) -> Optional[Any]:
        """
        Get a configuration value using dot notation.

        Args:
            key_path (str): Dot-separated path to config value (e.g., 'gcp.project_id')
            default: Default value if key not found

        Returns:
                Configuration value or default

        Example:
            >>> config.get('generation.temperature')
            0.7
        """
        keys = key_path.split(".")
        value = self._config

        try:
            for key in keys:
                value = value[key]
            return value
        except (KeyError, TypeError):
            return default

    @property
    def model(self) -> dict[str, Any]:
        """
        Model configuration.
        Returns:
            dict[str, Any]: Model configuration dictionary
        """
        return self._config["model"]

    @property
    def generation(self) -> dict[str, Any]:
        """
        Generation parameters.
        Returns:
            dict[str, Any]: Generation parameters dictionary
        """
        return self._config["generation"]

    @property
    def chat(self) -> dict[str, Any]:
        """
        Chat configuration.
        Returns:
            dict[str, Any]: Chat configuration dictionary
        """
        return self._config["chat"]

    @property
    def ui(self) -> dict[str, Any]:
        """
        User Interface configuration.
        Returns:
            dict[str, Any]: UI configuration dictionary
        """
        return self._config["ui"]

    @property
    def limits(self) -> dict[str, Any]:
        """
        Token limits and warnings.
        Returns:
            dict[str, Any]: Token limits and warnings dictionary
        """
        return self._config["limits"]

    @property
    def sql(self) -> dict[str, Any]:
        """
        SQL generation configuration.
        Returns:
            dict[str, Any]: SQL generation configuration dictionary
        """
        return self._config["sql"]

    @property
    def plots(self) -> dict[str, Any]:
        """
        Plots configuration.
        Returns:
            dict[str, Any]: Plots configuration dictionary
        """
        return self._config["plots"]

    @property
    def feedback(self) -> dict[str, Any]:
        """
        Feedback configuration.
        Returns:
            dict[str, Any]: Feedback configuration dictionary
        """
        return self._config["feedback_messages"]

    @property
    def vector_database(self) -> dict[str, Any]:
        """
        Vector Database configuration.
        Returns:
            dict[str, Any]: Vector Database configuration dictionary
        """
        return self._config["vector_database"]

    @property
    def rag(self) -> dict[str, Any]:
        """
        RAG configuration.
        Returns:
            dict[str, Any]: RAG configuration dictionary
        """
        return self._config["rag"]

    @property
    def tracing(self) -> dict[str, Any]:
        """
        Tracing configuration.
        Returns:
            dict[str, Any]: Tracing configuration dictionary
        """
        return self._config["tracing"]

    @property
    def function_calling_json(self) -> dict[str, Any]:
        """
        Function Calling configuration.
        Returns:
            dict[str, Any]: Function Calling configuration dictionary
        """
        return self._config["function_calling"]["json"]

    @property
    def function_calling_sql(self) -> dict[str, Any]:
        """
        Function Calling configuration.
        Returns:
            dict[str, Any]: Function Calling configuration dictionary
        """
        return self._config["function_calling"]["sql"]

    @property
    def function_calling_chat(self) -> dict[str, Any]:
        """
        Function Calling configuration.
        Returns:
            dict[str, Any]: Function Calling configuration dictionary
        """
        return self._config["function_calling"]["chat"]
    
    @property
    def schema_conversion(self) -> dict[str, Any]:
        """
        Schema Conversion configuration.
        Returns:
            dict[str, Any]: Schema Conversion configuration dictionary
        """
        return self._config["schema_conversion"]


# Create a global config instance
config = Config()
