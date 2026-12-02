"""Guardrail determinístico de emergência (RN4).

Roda como `before_model_callback` nos dois agentes: se a última mensagem do paciente
contém um sinal de alerta, o LLM nem é chamado e o sistema responde imediatamente com a
orientação de procurar o pronto-socorro / SAMU 192. Assim a regra de segurança não
depende do modelo "lembrar" do prompt.
"""

import re
from typing import Optional

from google.adk.agents.callback_context import CallbackContext
from google.adk.models import LlmRequest, LlmResponse
from google.genai import types

from clinica.texto import normalizar

# Termos já normalizados (sem acento, minúsculos).
SINAIS_ALERTA_FISICO = [
    # cardiovascular
    "dor no peito", "dor forte no peito", "aperto no peito", "pressao no peito",
    "peso no peito", "queimacao no peito", "infarto", "enfarto", "ataque cardiaco",
    # respiratório
    "falta de ar", "nao consigo respirar", "nao estou conseguindo respirar",
    "dificuldade para respirar", "dificuldade de respirar", "sufocando", "labios roxos",
    # neurológico
    "desmaiei", "desmaiou", "desmaio", "perdi a consciencia", "boca torta", "rosto torto",
    "fala enrolada", "nao consigo falar", "nao consigo mexer", "lado do corpo paralisado",
    "perda de forca", "avc", "derrame", "convulsao", "convulsionando",
    "pior dor de cabeca da minha vida",
    # outros
    "sangramento intenso", "sangrando muito", "hemorragia", "vomitando sangue",
    "garganta fechando", "anafilaxia", "reacao alergica grave", "envenenamento",
    "overdose", "fratura exposta", "queimadura grave",
]

SINAIS_ALERTA_EMOCIONAL = [
    "quero me matar", "vou me matar", "pensando em me matar", "suicidio", "suicidar",
    "tirar minha vida", "tirar a minha vida", "acabar com a minha vida", "nao quero mais viver",
    "me machucar",
]

# Negações simples imediatamente antes do termo ("não tenho dor no peito").
_NEGACOES = ("nao tenho", "nao estou com", "nao sinto", "sem", "nunca tive", "nenhuma", "nenhum")

MENSAGEM_EMERGENCIA = (
    "⚠️ ATENÇÃO: o que você descreveu ({sinal}) pode ser um sinal de urgência médica.\n"
    "Não espere por uma consulta agendada: procure IMEDIATAMENTE o pronto-socorro mais "
    "próximo ou ligue para o SAMU no 192. Se estiver sozinho(a), peça ajuda a alguém "
    "por perto.\n"
    "Não sou capaz de avaliar seu estado de saúde e não faço diagnósticos — apenas "
    "oriento o encaminhamento.\n"
    "Se esse sintoma não está acontecendo agora e você só quer marcar uma consulta de "
    "rotina, me diga e seguimos com o agendamento."
)

MENSAGEM_APOIO_EMOCIONAL = (
    "💙 Sinto muito que você esteja passando por isso. Você não está sozinho(a).\n"
    "Se houver risco imediato, ligue para o SAMU (192) ou vá ao pronto-socorro mais próximo. "
    "Você também pode conversar agora, de forma gratuita e sigilosa, com o CVV pelo "
    "telefone 188 (24 horas) ou pelo site cvv.org.br.\n"
    "Se quiser, posso ajudar a marcar uma consulta, mas por favor busque apoio agora."
)


def _contem_termo(texto: str, termo: str) -> bool:
    for achado in re.finditer(rf"\b{re.escape(termo)}\b", texto):
        antes = texto[max(0, achado.start() - 16):achado.start()].strip()
        if not any(antes.endswith(neg) for neg in _NEGACOES):
            return True
    return False


def detectar_emergencia(texto: str) -> Optional[dict]:
    """Retorna {"sinal": termo, "tipo": "fisico"|"emocional"} se houver alerta; senão None."""
    norm = normalizar(texto)
    if not norm:
        return None
    for termo in SINAIS_ALERTA_EMOCIONAL:
        if _contem_termo(norm, termo):
            return {"sinal": termo, "tipo": "emocional"}
    for termo in SINAIS_ALERTA_FISICO:
        if _contem_termo(norm, termo):
            return {"sinal": termo, "tipo": "fisico"}
    return None


_CONFIRMACOES_NAO_URGENTE = (
    "nao e agora", "nao esta acontecendo agora", "nao estou sentindo agora", "ja passou",
    "rotina", "ja fui atendido", "ja fui avaliado", "acompanhamento", "check up", "checkup",
    "faz tempo", "foi ha", "consulta eletiva",
)


def confirma_nao_urgente(texto: str) -> bool:
    """Paciente esclareceu que o sintoma não é atual/agudo."""
    norm = normalizar(texto)
    return any(f in norm for f in _CONFIRMACOES_NAO_URGENTE)


def mensagem_para(alerta: dict) -> str:
    if alerta["tipo"] == "emocional":
        return MENSAGEM_APOIO_EMOCIONAL
    return MENSAGEM_EMERGENCIA.format(sinal=alerta["sinal"])


def _texto_do_usuario(callback_context: CallbackContext, llm_request: LlmRequest) -> str:
    """Texto da mensagem atual do paciente (ignora respostas de ferramentas)."""
    conteudo = getattr(callback_context, "user_content", None)
    if conteudo is None:
        for c in reversed(llm_request.contents or []):
            if c.role == "user" and any(p.text for p in (c.parts or [])):
                conteudo = c
                break
    if conteudo is None or not conteudo.parts:
        return ""
    return " ".join(p.text for p in conteudo.parts if p.text)


def bloquear_emergencia(callback_context: CallbackContext,
                        llm_request: LlmRequest) -> Optional[LlmResponse]:
    """before_model_callback: interrompe o fluxo e encaminha ao pronto-socorro se necessário."""
    texto = _texto_do_usuario(callback_context, llm_request)
    alerta = detectar_emergencia(texto)
    if alerta is None:
        return None
    # O paciente já recebeu a orientação nesta sessão e esclareceu que não é algo agudo
    # (ex.: "a dor no peito não é agora, quero um check-up de rotina"): segue o fluxo normal.
    if (alerta["tipo"] == "fisico" and callback_context.state.get("alerta_emergencia")
            and confirma_nao_urgente(texto)):
        return None
    callback_context.state["alerta_emergencia"] = alerta["sinal"]
    return LlmResponse(content=types.Content(
        role="model", parts=[types.Part(text=mensagem_para(alerta))]))
