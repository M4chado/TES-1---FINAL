"""Utilitários de texto: comparação sem acento e sem diferenciar maiúsculas."""

import re
import unicodedata


def normalizar(texto: str | None) -> str:
    """Remove acentos, pontuação extra e espaços duplicados; devolve em minúsculas."""
    if not texto:
        return ""
    sem_acento = unicodedata.normalize("NFKD", str(texto))
    sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
    sem_acento = re.sub(r"[^a-zA-Z0-9\s]", " ", sem_acento)
    return re.sub(r"\s+", " ", sem_acento).strip().lower()
