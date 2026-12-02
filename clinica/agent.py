"""Definição dos agentes da Clínica Saúde Integrada.

Arquitetura:
    agente_triagem  (root_agent / orquestrador)
        └── agente_agenda  (sub-agente especializado)

A transferência entre eles usa o mecanismo nativo do ADK (transfer_to_agent), habilitado
automaticamente quando um agente possui sub_agents. O estado da sessão (session.state) é
compartilhado pelos dois agentes, o que garante a memória da conversa (RN1).
"""

from typing import Optional, Union

from google.adk.agents import Agent
from google.adk.agents.callback_context import CallbackContext
from google.adk.models import BaseLlm

from clinica import config
from clinica.guardrails import bloquear_emergencia
from clinica.prompts import INSTRUCAO_AGENDA, INSTRUCAO_TRIAGEM
from clinica.tools import agenda_db
from clinica.tools.agenda_tools import agendar_consulta, cancelar_consulta, consultar_especialistas
from clinica.tools.triagem_tools import registrar_dados_paciente

def atualizar_data_atual(callback_context: CallbackContext) -> None:
    """before_agent_callback: grava a data/hora atual no estado (usada no prompt)."""
    agora = agenda_db.agora()
    callback_context.state["data_atual"] = (
        f"{agenda_db.DIAS_SEMANA[agora.weekday()]}, {agora.strftime('%d/%m/%Y %H:%M')} "
        f"(formato para ferramentas: {agora.strftime('%Y-%m-%d %H:%M')})"
    )
    return None


def criar_agentes(model: Optional[Union[str, BaseLlm]] = None) -> Agent:
    """Cria a hierarquia de agentes. `model` permite injetar um LLM simulado nos testes."""
    modelo = model or config.MODEL

    agente_agenda = Agent(
        name="agente_agenda",
        model=modelo,
        description=(
            "Gestão de agenda: consulta médicos e horários livres, verifica convênios aceitos, "
            "agenda, remarca e cancela consultas por protocolo."
        ),
        instruction=INSTRUCAO_AGENDA,
        tools=[consultar_especialistas, agendar_consulta, cancelar_consulta],
        before_agent_callback=atualizar_data_atual,
        before_model_callback=bloquear_emergencia,
    )

    agente_triagem = Agent(
        name="agente_triagem",
        model=modelo,
        description=(
            "Recepção e pré-triagem: acolhe o paciente, coleta nome, convênio e sintomas, "
            "sugere a especialidade (sem diagnosticar) e encaminha emergências."
        ),
        instruction=INSTRUCAO_TRIAGEM,
        tools=[registrar_dados_paciente],
        sub_agents=[agente_agenda],
        before_agent_callback=atualizar_data_atual,
        before_model_callback=bloquear_emergencia,
    )
    return agente_triagem


# Ponto de entrada esperado pelo `adk web` / `adk run`.
root_agent = criar_agentes()
