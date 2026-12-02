"""Configurações globais do sistema (lidas do .env / variáveis de ambiente)."""

import os
from pathlib import Path

from dotenv import load_dotenv

PACOTE_DIR = Path(__file__).resolve().parent
RAIZ_PROJETO = PACOTE_DIR.parent

# Carrega o .env da raiz do projeto (e, se existir, um .env dentro do pacote).
load_dotenv(RAIZ_PROJETO / ".env")
load_dotenv(PACOTE_DIR / ".env")

APP_NAME = "clinica_saude_integrada"
MODEL = os.getenv("CLINICA_MODEL", "gemini-3.5-flash")


def get_db_path() -> Path:
    """Caminho do arquivo JSON da agenda (lido a cada chamada para facilitar testes)."""
    return Path(os.getenv("CLINICA_DB_PATH", str(PACOTE_DIR / "data" / "agenda.json")))


# Caminho da agenda no momento da importação (exigido pela Etapa 0 do CLAUDE.md).
# O código da agenda usa get_db_path(), que relê CLINICA_DB_PATH a cada chamada; assim os
# testes podem apontar a agenda para um arquivo temporário depois que o módulo foi importado.
DB_PATH = get_db_path()


# Quantidade de dias úteis gerados na agenda e limite de horários exibidos por médico.
DIAS_UTEIS_AGENDA = 10
MAX_HORARIOS_POR_MEDICO = 8
