"""Etapas 4 e 5 — estrutura dos agentes e prompts."""

from clinica.agent import criar_agentes, root_agent
from clinica.guardrails import bloquear_emergencia
from clinica.prompts import INSTRUCAO_AGENDA, INSTRUCAO_TRIAGEM


def _nomes_tools(agente):
    return {t.__name__ for t in agente.tools}


def test_hierarquia_multiagente():
    assert root_agent.name == "agente_triagem"
    assert [a.name for a in root_agent.sub_agents] == ["agente_agenda"]
    assert root_agent.sub_agents[0].parent_agent is root_agent


def test_agenda_tem_exatamente_as_tools_de_agenda():
    agenda = root_agent.sub_agents[0]
    assert _nomes_tools(agenda) == {"consultar_especialistas", "agendar_consulta", "cancelar_consulta"}


def test_triagem_nao_acessa_a_agenda_diretamente():
    assert _nomes_tools(root_agent) == {"registrar_dados_paciente"}


def test_guardrail_registrado_nos_dois_agentes():
    for agente in (root_agent, root_agent.sub_agents[0]):
        assert agente.before_model_callback is bloquear_emergencia


def test_prompt_triagem_proibe_diagnostico_e_prescricao():
    assert "NUNCA feche diagnósticos" in INSTRUCAO_TRIAGEM
    assert "NUNCA prescreva" in INSTRUCAO_TRIAGEM
    assert "SUGERIR A ESPECIALIDADE" in INSTRUCAO_TRIAGEM
    assert "SAMU 192" in INSTRUCAO_TRIAGEM


def test_prompts_usam_estado_da_sessao():
    for chave in ("{paciente_nome?}", "{paciente_convenio?}", "{especialidade_sugerida?}",
                  "{ultimo_protocolo?}", "{data_atual?}"):
        assert chave in INSTRUCAO_AGENDA
    assert "NUNCA pergunte de novo" in INSTRUCAO_AGENDA
    assert "proximo_horario_disponivel" in INSTRUCAO_AGENDA


def test_fabrica_aceita_modelo_customizado():
    agente = criar_agentes(model="gemini-teste")
    assert agente.model == "gemini-teste" and agente.sub_agents[0].model == "gemini-teste"
