"""Version du SDK, lue dans les métadonnées du paquet (source unique : ``pyproject.toml``)."""
from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("scorimmo")
except PackageNotFoundError:
    # Sources utilisées sans installation (PYTHONPATH, copie du dossier).
    __version__ = "0.0.0+unknown"

USER_AGENT = f"scorimmo-python/{__version__}"
