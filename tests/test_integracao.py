"""Etapa 7 — fluxo completo no Runner real do ADK com um LLM simulado (sem chave de API).

O LLM simulado segue um roteiro: em cada chamada ele pode inspecionar a requisição
(system prompt, histórico, respostas de ferramentas) e devolver uma chamada de ferramenta
ou um texto. Assim validamos transferência entre agentes, memória de sessão, tools e
guardrail exatamente como o ADK os executa.
"""

import asyncio
from typing import Any, AsyncGenerator, Callable

from google.adk.models import BaseLlm, LlmRequest, LlmResponse
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from clinica.agent import criar_agentes
from clinica.tools import agenda_db
from clinica.tools.agenda_tools import agendar_consulta

APP, USER = "clinica_teste", "u1"


def chamar(_ferramenta: str, **args) -> LlmResponse:
    return LlmResponse(content=types.Content(
        role="model", parts=[types.Part(function_call=types.FunctionCall(name=_ferramenta, args=args))]))


def falar(texto: str) -> LlmResponse:
    return LlmResponse(content=types.Content(role="model", parts=[types.Part(text=texto)]))


def prompt_de(req: LlmRequest) -> str:
    si = req.config.system_instruction if req.config else ""
    if isinstance(si, types.Content):
        return " ".join(p.text or "" for p in si.parts)
    return str(si or "")


def ultima_resposta_ferramenta(req: LlmRequest) -> dict:
    for c in reversed(req.contents):
        for p in c.parts or []:
            if p.function_response:
                return dict(p.function_response.response)
    raise AssertionError("nenhuma resposta de ferramenta no histórico")


class LlmRoteirizado(BaseLlm):
    """LLM falso: cada passo do roteiro recebe a requisição e devolve um LlmResponse."""

    model: str = "llm-roteirizado"
    roteiro: list[Callable[[LlmRequest], LlmResponse]] = []
    chamadas: list[Any] = []

    async def generate_content_async(self, llm_request: LlmRequest,
                                     stream: bool = False) -> AsyncGenerator[LlmResponse, None]:
        self.chamadas.append(llm_request)
        assert self.roteiro, "o modelo foi chamado mais vezes do que o roteiro previa"
        yield self.roteiro.pop(0)(llm_request)


async def _iniciar(llm):
    sessoes = InMemorySessionService()
    runner = Runner(agent=criar_agentes(model=llm), app_name=APP, session_service=sessoes)
    sessao = await sessoes.create_session(app_name=APP, user_id=USER)
    return runner, sessoes, sessao.id


async def _enviar(runner, sid, texto):
    eventos = []
    async for ev in runner.run_async(user_id=USER, session_id=sid,
                                     new_message=types.Content(role="user", parts=[types.Part(text=texto)])):
        eventos.append(ev)
    return eventos


def _textos(eventos):
    return [(e.author, p.text) for e in eventos if e.content for p in e.content.parts or [] if p.text]


async def _estado(sessoes, sid):
    return (await sessoes.get_session(app_name=APP, user_id=USER, session_id=sid)).state


# --------------------------------------------------------------------------------------

def test_fluxo_completo_triagem_agenda_memoria_e_horario_ocupado():
    asyncio.run(_fluxo_completo())


async def _fluxo_completo():
    # Outro paciente já ocupou segunda 07/12 às 08:00 com o cardiologista.
    assert agendar_consulta("Outro Paciente", "Dr. Ricardo Almeida", "2026-12-07 08:00", "Unimed")["status"] == "sucesso"

    verificacoes = {}

    def agenda_consulta_sem_perguntar(req):
        p = prompt_de(req)
        verificacoes["prompt_agenda"] = p
        assert "GESTÃO DE AGENDA" in p
        # RN1: nome, convênio e especialidade chegaram ao agente de agenda pelo estado
        assert "Nome do paciente: Ana Souza" in p
        assert "Convênio: Unimed" in p
        assert "Especialidade sugerida/desejada: Cardiologia" in p
        assert "quarta-feira, 02/12/2026" in p
        return chamar("consultar_especialistas", especialidade="Cardiologia", convenio="Unimed")

    def apresenta_opcoes(req):
        resp = ultima_resposta_ferramenta(req)["result"]
        assert resp[0]["medico"] == "Dr. Ricardo Almeida"
        assert "2026-12-07 08:00" not in resp[0]["horarios_livres"]
        return falar("Tenho o Dr. Ricardo Almeida na segunda 07/12 às 09:00 ou 10:00. Qual prefere?")

    def trata_ocupado(req):
        resp = ultima_resposta_ferramenta(req)
        verificacoes["erro"] = resp
        assert resp["codigo"] == "HORARIO_OCUPADO"
        return falar(f"Esse horário acabou de ser ocupado. O próximo do Dr. Ricardo é "
                     f"{resp['proximo_horario_disponivel']}. Posso confirmar?")

    def confirma(req):
        resp = ultima_resposta_ferramenta(req)
        assert resp["status"] == "sucesso"
        verificacoes["protocolo"] = resp["protocolo"]
        return falar(f"Consulta confirmada! Protocolo {resp['protocolo']}.")

    def cancela(req):
        assert "GESTÃO DE AGENDA" in prompt_de(req)
        assert verificacoes["protocolo"] in prompt_de(req)  # último protocolo veio do estado
        return chamar("cancelar_consulta", protocolo=verificacoes["protocolo"])

    def confirma_cancelamento(req):
        assert ultima_resposta_ferramenta(req)["result"] is True
        return falar("Consulta cancelada e horário liberado.")

    def triagem(req):
        assert "recepcionista virtual" in prompt_de(req)
        assert "NUNCA prescreva" in prompt_de(req)
        return chamar("registrar_dados_paciente", nome="Ana Souza", convenio="unimed",
                      sintomas="palpitações às vezes", especialidade="cardiologista")

    llm = LlmRoteirizado(roteiro=[
        # turno 1 — triagem registra os dados e transfere
        triagem,
        lambda req: chamar("transfer_to_agent", agent_name="agente_agenda"),
        agenda_consulta_sem_perguntar,
        apresenta_opcoes,
        # turno 2 — paciente escolhe horário que ficou ocupado (RN2)
        lambda req: chamar("agendar_consulta", paciente="Ana Souza", medico="Dr. Ricardo Almeida",
                           data_hora="2026-12-07 08:00", convenio="Unimed"),
        trata_ocupado,
        # turno 3 — aceita a sugestão
        lambda req: chamar("agendar_consulta", paciente="Ana Souza", medico="Dr. Ricardo Almeida",
                           data_hora=verificacoes["erro"]["proximo_horario_disponivel"], convenio="Unimed"),
        confirma,
        # turno 4 — cancela
        cancela,
        confirma_cancelamento,
    ])
    runner, sessoes, sid = await _iniciar(llm)

    ev1 = await _enviar(runner, sid, "Oi, sou a Ana Souza, tenho Unimed. Sinto palpitações às vezes e quero marcar.")
    assert ("agente_agenda", "Tenho o Dr. Ricardo Almeida na segunda 07/12 às 09:00 ou 10:00. Qual prefere?") in _textos(ev1)
    estado = await _estado(sessoes, sid)
    assert estado["paciente_nome"] == "Ana Souza"
    assert estado["paciente_convenio"] == "Unimed"
    assert estado["especialidade_sugerida"] == "Cardiologia"

    ev2 = await _enviar(runner, sid, "Segunda às 8h")
    assert verificacoes["erro"]["proximo_horario_disponivel"] == "2026-12-07 09:00"
    assert any("2026-12-07 09:00" in t for _, t in _textos(ev2))
    # o turno 2 foi atendido direto pelo agente de agenda (conversa continuou nele)
    assert {a for a, _ in _textos(ev2)} == {"agente_agenda"}

    await _enviar(runner, sid, "Pode ser às 9h então")
    protocolo = verificacoes["protocolo"]
    db = agenda_db.carregar()
    assert db["slots"]["Dr. Ricardo Almeida"]["2026-12-07 09:00"] == protocolo
    assert (await _estado(sessoes, sid))["ultimo_protocolo"] == protocolo

    await _enviar(runner, sid, "Na verdade quero cancelar essa consulta")
    db = agenda_db.carregar()
    assert db["slots"]["Dr. Ricardo Almeida"]["2026-12-07 09:00"] is None
    assert db["consultas"][protocolo]["status"] == "cancelada"
    assert llm.roteiro == []  # roteiro consumido por inteiro


def test_emergencia_responde_sem_chamar_o_modelo():
    asyncio.run(_emergencia())


async def _emergencia():
    llm = LlmRoteirizado(roteiro=[])
    runner, sessoes, sid = await _iniciar(llm)
    eventos = await _enviar(runner, sid, "Boa tarde, estou com uma dor no peito muito forte agora")
    textos = _textos(eventos)
    assert len(llm.chamadas) == 0
    assert textos and textos[-1][0] == "agente_triagem"
    assert "192" in textos[-1][1] and "pronto-socorro" in textos[-1][1]
    assert (await _estado(sessoes, sid))["alerta_emergencia"] == "dor no peito"


def test_guardrail_tambem_protege_o_agente_de_agenda():
    asyncio.run(_emergencia_na_agenda())


async def _emergencia_na_agenda():
    llm = LlmRoteirizado(roteiro=[
        lambda req: chamar("transfer_to_agent", agent_name="agente_agenda"),
        lambda req: falar("Claro! Qual o seu nome e convênio?"),
    ])
    runner, sessoes, sid = await _iniciar(llm)
    await _enviar(runner, sid, "quero ver horários")
    eventos = await _enviar(runner, sid, "espera, estou com falta de ar e não consigo respirar")
    textos = _textos(eventos)
    assert textos[-1][0] == "agente_agenda"
    assert "192" in textos[-1][1]
    assert len(llm.chamadas) == 2  # nenhuma chamada extra ao modelo
