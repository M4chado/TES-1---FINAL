"""Etapas 1 e 2 — camada de dados e ferramentas de agenda."""

import json

from clinica.tools import agenda_db
from clinica.tools.agenda_tools import agendar_consulta, cancelar_consulta, consultar_especialistas
from clinica.tools.triagem_tools import registrar_dados_paciente

HELENA = "Dra. Helena Duarte"
AMANHA_8H = "2026-12-03 08:00"  # quinta-feira


# ---------- Etapa 1: dados ----------

def test_agenda_gerada_em_dias_uteis_futuros(agenda_isolada):
    db = json.loads(agenda_isolada.read_text(encoding="utf-8"))
    slots = db["slots"][HELENA]
    assert AMANHA_8H in slots and slots[AMANHA_8H] is None
    assert not any(k.startswith("2026-12-05") or k.startswith("2026-12-06") for k in slots)  # fim de semana
    assert not any(k.startswith("2026-12-02") for k in slots)  # hoje não entra


def test_ocupar_e_liberar_persistem():
    with agenda_db.transacao() as db:
        db["slots"][HELENA][AMANHA_8H] = "CSI-TESTE1"
    assert agenda_db.carregar()["slots"][HELENA][AMANHA_8H] == "CSI-TESTE1"
    with agenda_db.transacao() as db:
        db["slots"][HELENA][AMANHA_8H] = None
    assert agenda_db.carregar()["slots"][HELENA][AMANHA_8H] is None


# ---------- Etapa 2: consultar_especialistas ----------

def test_consulta_filtra_por_convenio():
    resultado = consultar_especialistas("Cardiologia", "Unimed")
    assert [m["medico"] for m in resultado] == ["Dr. Ricardo Almeida"]
    assert resultado[0]["horarios_livres"]


def test_particular_ve_todos_os_medicos_da_especialidade():
    nomes = {m["medico"] for m in consultar_especialistas("cardiologista", "particular")}
    assert nomes == {"Dr. Ricardo Almeida", "Dra. Fernanda Lopes"}


def test_apelidos_e_acentos():
    assert consultar_especialistas("DERMATO", "sul america")[0]["medico"] == "Dra. Camila Rocha"
    assert consultar_especialistas("clínico geral", "bradesco")[0]["medico"] == HELENA


def test_nenhum_medico_para_o_convenio_retorna_lista_vazia():
    assert consultar_especialistas("Neurologia", "Unimed") == []


def test_especialidade_inexistente():
    resultado = consultar_especialistas("Astrologia", "Unimed")
    assert resultado[0]["erro"] == "ESPECIALIDADE_NAO_ENCONTRADA"
    assert "Cardiologia" in resultado[0]["especialidades_disponiveis"]


def test_horarios_limitados_e_ordenados():
    horarios = consultar_especialistas("Clínica Geral", "Particular")[0]["horarios_livres"]
    assert len(horarios) <= 8 and horarios == sorted(horarios)
    assert horarios[0] == AMANHA_8H


# ---------- Etapa 2: agendar_consulta ----------

def test_agendar_gera_protocolo_e_ocupa_horario(ctx):
    r = agendar_consulta("Ana Souza", "Helena Duarte", AMANHA_8H, "Unimed", tool_context=ctx)
    assert r["status"] == "sucesso"
    assert r["protocolo"].startswith("CSI-") and len(r["protocolo"]) == 10
    assert r["medico"] == HELENA
    assert agenda_db.carregar()["slots"][HELENA][AMANHA_8H] == r["protocolo"]
    assert ctx.state["ultimo_protocolo"] == r["protocolo"]
    assert ctx.state["paciente_nome"] == "Ana Souza"
    assert AMANHA_8H not in consultar_especialistas("Clínica Geral", "Unimed")[0]["horarios_livres"]


def test_horario_ocupado_sugere_proximo_do_mesmo_medico():
    agendar_consulta("Ana Souza", HELENA, AMANHA_8H, "Unimed")
    r = agendar_consulta("Bruno Lima", HELENA, AMANHA_8H, "Particular")
    assert r["status"] == "erro"
    assert r["codigo"] == "HORARIO_OCUPADO"
    assert r["medico"] == HELENA
    assert r["proximo_horario_disponivel"] == "2026-12-03 09:00"


def test_proximo_horario_pula_horarios_ocupados():
    agendar_consulta("A", HELENA, "2026-12-03 08:00", "Unimed")
    agendar_consulta("B", HELENA, "2026-12-03 09:00", "Unimed")
    r = agendar_consulta("C", HELENA, "2026-12-03 08:00", "Unimed")
    assert r["proximo_horario_disponivel"] == "2026-12-03 10:00"


# ---------- Dia da semana calculado em Python (o LLM não deve deduzi-lo) ----------

def test_descrever_data_hora_inclui_dia_da_semana_correto():
    assert agenda_db.descrever_data_hora("2026-12-03 14:00") == "quinta-feira, 03/12/2026 às 14:00"
    assert agenda_db.descrever_data_hora("2026-12-07 08:00") == "segunda-feira, 07/12/2026 às 08:00"


def test_consulta_traz_horarios_por_extenso_para_cada_horario_livre():
    medico = consultar_especialistas("Clínica Geral", "Particular")[0]
    por_extenso = medico["horarios_livres_por_extenso"]
    assert list(por_extenso) == medico["horarios_livres"]
    assert por_extenso[AMANHA_8H] == "quinta-feira, 03/12/2026 às 08:00"


def test_agendamento_e_erro_trazem_dia_da_semana():
    ok = agendar_consulta("Ana Souza", HELENA, AMANHA_8H, "Unimed")
    assert ok["data_hora_por_extenso"] == "quinta-feira, 03/12/2026 às 08:00"
    erro = agendar_consulta("Bruno Lima", HELENA, AMANHA_8H, "Unimed")
    assert erro["horarios_por_extenso"]["2026-12-03 09:00"] == "quinta-feira, 03/12/2026 às 09:00"


def test_convenio_nao_aceito():
    r = agendar_consulta("Ana", "Dr. André Faria", "2026-12-04 14:00", "Unimed")
    assert r["codigo"] == "CONVENIO_NAO_ACEITO"
    assert "Bradesco Saúde" in r["convenios_aceitos"]


def test_validacoes_de_data_e_medico():
    assert agendar_consulta("Ana", HELENA, "amanhã cedo", "Unimed")["codigo"] == "DATA_INVALIDA"
    assert agendar_consulta("Ana", HELENA, "2026-12-01 08:00", "Unimed")["codigo"] == "HORARIO_PASSADO"
    r = agendar_consulta("Ana", HELENA, "2026-12-03 12:00", "Unimed")
    assert r["codigo"] == "HORARIO_INEXISTENTE" and r["proximo_horario_disponivel"] == "2026-12-03 14:00"
    assert agendar_consulta("Ana", "Dr. House", AMANHA_8H, "Unimed")["codigo"] == "MEDICO_NAO_ENCONTRADO"


def test_usa_nome_e_convenio_da_sessao_quando_vazios(ctx):
    ctx.state.update({"paciente_nome": "Carla Dias", "paciente_convenio": "Amil"})
    r = agendar_consulta("", HELENA, AMANHA_8H, "", tool_context=ctx)
    assert r["status"] == "sucesso"
    assert r["paciente"] == "Carla Dias" and r["convenio"] == "Amil"


# ---------- Etapa 2: cancelar_consulta ----------

def test_cancelar_libera_horario(ctx):
    protocolo = agendar_consulta("Ana", HELENA, AMANHA_8H, "Unimed", tool_context=ctx)["protocolo"]
    assert cancelar_consulta(protocolo, tool_context=ctx) is True
    db = agenda_db.carregar()
    assert db["slots"][HELENA][AMANHA_8H] is None
    assert db["consultas"][protocolo]["status"] == "cancelada"
    assert ctx.state["ultimo_protocolo"] == ""
    # horário volta a ficar disponível para outro paciente
    assert agendar_consulta("Bruno", HELENA, AMANHA_8H, "Particular")["status"] == "sucesso"


def test_cancelar_protocolo_inexistente_ou_repetido():
    protocolo = agendar_consulta("Ana", HELENA, AMANHA_8H, "Unimed")["protocolo"]
    assert cancelar_consulta("CSI-NAOEXI") is False
    assert cancelar_consulta(protocolo.lower()) is True  # aceita minúsculas
    assert cancelar_consulta(protocolo) is False


# ---------- Triagem: memória de sessão ----------

def test_registrar_dados_paciente_grava_estado(ctx):
    r = registrar_dados_paciente("Ana Souza", "bradesco", "manchas na pele", "dermatologista", tool_context=ctx)
    assert ctx.state["paciente_nome"] == "Ana Souza"
    assert ctx.state["paciente_convenio"] == "Bradesco Saúde"
    assert ctx.state["especialidade_sugerida"] == "Dermatologia"
    assert r["pendentes"] == []
    # campos vazios não apagam o que já foi salvo
    registrar_dados_paciente("", "", "", "", tool_context=ctx)
    assert ctx.state["paciente_nome"] == "Ana Souza"


def test_registrar_dados_avisa_convenio_invalido(ctx):
    r = registrar_dados_paciente("Ana", "Hapvida", "", "", tool_context=ctx)
    assert "avisos" in r and "paciente_convenio" not in ctx.state
    assert set(r["pendentes"]) == {"convenio", "especialidade"}
