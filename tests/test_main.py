"""Testes do tratamento de erros do CLI (main.py) — sem chamar a API."""

import asyncio
import logging

from google.genai import errors as genai_errors

import main


def _erro_api(codigo: int, status: str = "UNAVAILABLE") -> genai_errors.APIError:
    corpo = {"error": {"code": codigo, "message": "teste", "status": status}}
    classe = genai_errors.ServerError if codigo >= 500 else genai_errors.ClientError
    return classe(codigo, corpo)


def test_503_vira_mensagem_de_sobrecarga_sem_traceback():
    texto = main.mensagem_de_erro(_erro_api(503))
    assert "sobrecarregado" in texto and "503" in texto
    assert "CLINICA_MODEL" in texto
    assert "{'error'" not in texto  # não despeja o JSON bruto da API


def test_erro_da_api_embrulhado_pelo_adk_e_reconhecido():
    try:
        try:
            raise _erro_api(503)
        except genai_errors.APIError as interno:
            raise RuntimeError("Dynamic node agente_triagem failed") from interno
    except RuntimeError as externo:
        texto = main.mensagem_de_erro(externo)
    assert "sobrecarregado" in texto


def test_outros_codigos_tem_mensagens_especificas():
    assert "429" in main.mensagem_de_erro(_erro_api(429, "RESOURCE_EXHAUSTED"))
    assert "GOOGLE_API_KEY" in main.mensagem_de_erro(_erro_api(403, "PERMISSION_DENIED"))
    assert "não foi encontrado" in main.mensagem_de_erro(_erro_api(404, "NOT_FOUND"))


def test_timeout_e_erro_generico():
    assert "não respondeu" in main.mensagem_de_erro(asyncio.TimeoutError())
    assert "ValueError" in main.mensagem_de_erro(ValueError("falhou"))


def test_filtro_de_log_oculta_so_erros_da_api():
    filtro = main._SemTracebackDeErroDaApi()

    def registro(exc):
        return logging.LogRecord("google_adk", logging.ERROR, __file__, 1, "falhou", None,
                                 (type(exc), exc, None))

    assert filtro.filter(registro(_erro_api(503))) is False
    assert filtro.filter(registro(ValueError("bug"))) is True
