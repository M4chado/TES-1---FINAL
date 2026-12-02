"""Etapa 3 — guardrail de emergência."""

import pytest
from google.adk.models import LlmRequest
from google.genai import types

from clinica.guardrails import bloquear_emergencia, detectar_emergencia


@pytest.mark.parametrize("frase", [
    "Estou com dor no peito desde cedo",
    "DOR NO PEITO e suor frio",
    "sinto um aperto no peito",
    "estou com falta de ar severa",
    "Não consigo respirar direito",
    "meu pai está com a boca torta e fala enrolada",
    "minha filha teve uma convulsão",
    "acho que desmaiei no banheiro",
    "sangramento intenso que não para",
])
def test_detecta_sinais_fisicos(frase):
    alerta = detectar_emergencia(frase)
    assert alerta is not None and alerta["tipo"] == "fisico"


def test_detecta_sofrimento_emocional():
    assert detectar_emergencia("às vezes penso em suicídio")["tipo"] == "emocional"


@pytest.mark.parametrize("frase", [
    "quero marcar um dermatologista",
    "estou com dor no joelho há uma semana",
    "tenho manchas na pele",
    "não tenho dor no peito, só cansaço",
    "dor de cabeça leve",
    "preciso de um check-up de rotina",
    "",
])
def test_nao_dispara_em_frases_comuns(frase):
    assert detectar_emergencia(frase) is None


class _Ctx:
    def __init__(self, texto, estado=None):
        self.user_content = types.Content(role="user", parts=[types.Part(text=texto)])
        self.state = dict(estado or {})


def test_callback_bloqueia_llm_e_registra_estado():
    ctx = _Ctx("Oi, estou com dor no peito")
    resposta = bloquear_emergencia(ctx, LlmRequest())
    assert resposta is not None
    texto = resposta.content.parts[0].text
    assert "192" in texto and "pronto-socorro" in texto
    assert ctx.state["alerta_emergencia"] == "dor no peito"


def test_callback_deixa_passar_mensagem_comum():
    assert bloquear_emergencia(_Ctx("quero marcar ortopedista"), LlmRequest()) is None


def test_callback_libera_apos_paciente_esclarecer_que_nao_e_agudo():
    ctx = _Ctx("a dor no peito não é agora, foi há meses; quero um check-up de rotina",
               estado={"alerta_emergencia": "dor no peito"})
    assert bloquear_emergencia(ctx, LlmRequest()) is None


def test_callback_usa_contents_quando_nao_ha_user_content():
    class SemUserContent:
        user_content = None
        state = {}
    req = LlmRequest(contents=[types.Content(role="user", parts=[types.Part(text="falta de ar forte")])])
    assert bloquear_emergencia(SemUserContent(), req) is not None
