"""O Python lê este arquivo sozinho ao abrir. Só faz algo quando mede.py pede."""
import os

if os.environ.get("FREEFALL_PALCO"):
    import palco

    palco.arma()
