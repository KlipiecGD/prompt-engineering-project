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
        
        with open(config_file, 'r') as f:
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
        keys = key_path.split('.')
        value = self._config
        
        try:
            for key in keys:
                value = value[key]
            return value
        except (KeyError, TypeError):
            return default
    
    @property
    def model(self) -> dict[str, Any]:
        """Model configuration."""
        return self._config['model']
    
    @property
    def generation(self) -> dict[str, Any]:
        """Generation parameters."""
        return self._config['generation']

    @property
    def chat(self) -> dict[str, Any]:
        """Chat configuration."""
        return self._config['chat']

    @property
    def ui(self) -> dict[str, Any]:
        """User Interface configuration."""
        return self._config['ui']
    
    @property
    def limits(self) -> dict[str, Any]:
        """Token limits and warnings."""
        return self._config['limits']
    
    @property
    def sql(self) -> dict[str, Any]:
        """SQL generation configuration."""
        return self._config['sql']
    
    @property
    def plots(self) -> dict[str, Any]:
        """Plots configuration."""
        return self._config['plots']
    
    @property
    def feedback(self) -> dict[str, Any]:
        """Feedback configuration."""
        return self._config['feedback_messages']
    
    @property
    def vector_database(self) -> dict[str, Any]:
        """Vector Database configuration."""
        return self._config['vector_database']


# Create a global config instance
config = Config()