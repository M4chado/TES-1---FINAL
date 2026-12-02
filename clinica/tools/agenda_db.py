"""Persistência da agenda simulada em arquivo JSON local.

Estrutura do arquivo:
{
  "slots":     {"<médico>": {"AAAA-MM-DD HH:MM": null | "<protocolo>"}},
  "consultas": {"<protocolo>": {protocolo, paciente, medico, especialidade,
                                 data_hora, convenio, status, criado_em, ...}}
}
"""

import json
import os
import tempfile
import threading
from contextlib import contextmanager
from datetime import date, datetime, timedelta

from clinica import config
from clinica.data.catalogo import MEDICOS

FORMATO_DATA_HORA = "%Y-%m-%d %H:%M"
DIAS_SEMANA = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira",
               "sexta-feira", "sábado", "domingo"]
_LOCK = threading.RLock()


def agora() -> datetime:
    """Relógio do sistema (isolado em função para poder ser substituído nos testes)."""
    return datetime.now()


def descrever_data_hora(data_hora: str) -> str:
    """'2026-12-03 14:00' → 'quinta-feira, 03/12/2026 às 14:00'.

    O dia da semana é calculado aqui, em Python, para o LLM não precisar deduzi-lo
    (modelos erram esse cálculo com frequência).
    """
    instante = datetime.strptime(data_hora, FORMATO_DATA_HORA)
    return (f"{DIAS_SEMANA[instante.weekday()]}, {instante.strftime('%d/%m/%Y')} "
            f"às {instante.strftime('%H:%M')}")


def _proximos_dias_uteis(inicio: date, quantidade: int) -> list[date]:
    dias, dia = [], inicio
    while len(dias) < quantidade:
        if dia.weekday() < 5:
            dias.append(dia)
        dia += timedelta(days=1)
    return dias


def _garantir_horizonte(db: dict) -> bool:
    """Garante slots para os próximos dias úteis sem mexer nos já existentes."""
    alterou = False
    amanha = agora().date() + timedelta(days=1)
    dias = _proximos_dias_uteis(amanha, config.DIAS_UTEIS_AGENDA)
    for medico in MEDICOS:
        agenda = db["slots"].setdefault(medico["nome"], {})
        for dia in dias:
            if dia.weekday() not in medico["dias"]:
                continue
            for hora in medico["horas"]:
                chave = f"{dia.isoformat()} {hora}"
                if chave not in agenda:
                    agenda[chave] = None
                    alterou = True
    return alterou


def _novo_banco() -> dict:
    db = {"criado_em": agora().strftime(FORMATO_DATA_HORA), "slots": {}, "consultas": {}}
    _garantir_horizonte(db)
    return db


def _salvar(db: dict) -> None:
    caminho = config.get_db_path()
    caminho.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=caminho.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=2, sort_keys=True)
    os.replace(tmp, caminho)  # gravação atômica


def carregar() -> dict:
    """Lê a agenda do disco (criando-a na primeira execução)."""
    with _LOCK:
        caminho = config.get_db_path()
        if not caminho.exists():
            db = _novo_banco()
            _salvar(db)
            return db
        with open(caminho, encoding="utf-8") as f:
            db = json.load(f)
        db.setdefault("slots", {})
        db.setdefault("consultas", {})
        if _garantir_horizonte(db):
            _salvar(db)
        return db


@contextmanager
def transacao():
    """Abre a agenda para leitura/escrita e salva ao final (com trava)."""
    with _LOCK:
        db = carregar()
        yield db
        _salvar(db)


def resetar_agenda() -> dict:
    """Apaga tudo e gera uma agenda nova (uso em testes/demonstração)."""
    with _LOCK:
        db = _novo_banco()
        _salvar(db)
        return db


def parse_data_hora(texto: str) -> datetime | None:
    """Aceita 'AAAA-MM-DD HH:MM' (também com 'T' ou segundos)."""
    texto = (texto or "").strip().replace("T", " ")
    for formato in (FORMATO_DATA_HORA, "%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M"):
        try:
            return datetime.strptime(texto, formato)
        except ValueError:
            continue
    return None


def horarios_livres(db: dict, medico: str, a_partir: datetime | None = None,
                    limite: int | None = None) -> list[str]:
    """Horários livres e futuros do médico, em ordem cronológica."""
    referencia = a_partir or agora()
    livres = sorted(
        chave for chave, protocolo in db["slots"].get(medico, {}).items()
        if protocolo is None and datetime.strptime(chave, FORMATO_DATA_HORA) > referencia
    )
    return livres[:limite] if limite else livres
