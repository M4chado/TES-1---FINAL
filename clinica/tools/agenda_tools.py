"""Ferramentas (tools) do Agente de Gestão de Agenda.

As docstrings são enviadas ao LLM como descrição das ferramentas, por isso estão
escritas pensando no modelo. Erros de negócio nunca lançam exceção: voltam como
dicionários com status="erro", codigo e mensagem.
"""

import secrets
import string
from datetime import datetime
from typing import Optional

from google.adk.tools import ToolContext

from clinica import config
from clinica.data.catalogo import (
    CONVENIOS, ESPECIALIDADES, MEDICOS, buscar_medico, medico_aceita,
    normalizar_convenio, normalizar_especialidade,
)
from clinica.tools import agenda_db

_ALFABETO_PROTOCOLO = "".join(c for c in string.ascii_uppercase + string.digits if c not in "O0I1")


def _gerar_protocolo(existentes: dict) -> str:
    while True:
        protocolo = "CSI-" + "".join(secrets.choice(_ALFABETO_PROTOCOLO) for _ in range(6))
        if protocolo not in existentes:
            return protocolo


def _por_extenso(horarios: list) -> dict:
    """{"2026-12-03 14:00": "quinta-feira, 03/12/2026 às 14:00", ...} (ignora valores vazios)."""
    return {h: agenda_db.descrever_data_hora(h) for h in horarios if h}


def _erro(codigo: str, mensagem: str, **extras) -> dict:
    resposta = {"status": "erro", "codigo": codigo, "mensagem": mensagem, **extras}
    # Horários sugeridos já vão com o dia da semana calculado, para o modelo não errá-lo.
    sugeridos = [extras.get("proximo_horario_disponivel"), *extras.get("outros_horarios_livres", [])]
    if any(sugeridos):
        resposta["horarios_por_extenso"] = _por_extenso(sugeridos)
    return resposta


def consultar_especialistas(especialidade: str, convenio: str) -> list:
    """Lista os médicos de uma especialidade que atendem o convênio informado, com horários livres.

    Args:
        especialidade: Especialidade desejada (ex.: "Cardiologia", "dermatologista", "ortopedia").
        convenio: Convênio do paciente (ex.: "Unimed", "Bradesco Saúde", "SulAmérica", "Amil")
            ou "Particular". Atendimento particular é aceito por todos os médicos.

    Returns:
        Lista de médicos. Cada item contém: medico, especialidade, convenios_aceitos,
        convenio_consultado, horarios_livres (formato "AAAA-MM-DD HH:MM", em ordem — use
        esse formato em agendar_consulta) e horarios_livres_por_extenso (cada horário →
        "quinta-feira, 03/12/2026 às 14:00"; use esse texto para informar o dia da semana).
        Lista vazia significa que nenhum médico da especialidade atende esse convênio
        (ofereça atendimento particular ou outro convênio).
        Se a especialidade ou o convênio não existirem na clínica, a lista terá um único
        item com a chave "erro" e as opções válidas.
    """
    esp = normalizar_especialidade(especialidade)
    if esp is None:
        return [{"erro": "ESPECIALIDADE_NAO_ENCONTRADA",
                 "mensagem": f"A clínica não possui a especialidade '{especialidade}'.",
                 "especialidades_disponiveis": ESPECIALIDADES}]
    conv = normalizar_convenio(convenio)
    if conv is None:
        return [{"erro": "CONVENIO_NAO_ATENDIDO",
                 "mensagem": f"A clínica não trabalha com o convênio '{convenio}'.",
                 "convenios_aceitos_pela_clinica": CONVENIOS}]

    db = agenda_db.carregar()
    resultado = []
    for medico in MEDICOS:
        if medico["especialidade"] != esp or not medico_aceita(medico, conv):
            continue
        livres = agenda_db.horarios_livres(db, medico["nome"], limite=config.MAX_HORARIOS_POR_MEDICO)
        resultado.append({
            "medico": medico["nome"],
            "especialidade": esp,
            "convenios_aceitos": medico["convenios"] + ["Particular"],
            "convenio_consultado": conv,
            "horarios_livres": livres,
            "horarios_livres_por_extenso": _por_extenso(livres),
        })
    return resultado


def agendar_consulta(paciente: str, medico: str, data_hora: str, convenio: str,
                     tool_context: Optional[ToolContext] = None) -> dict:
    """Agenda uma consulta, validando se o horário ainda está livre.

    Args:
        paciente: Nome completo do paciente.
        medico: Nome do médico exatamente como retornado por consultar_especialistas
            (ex.: "Dra. Helena Duarte").
        data_hora: Data e hora no formato "AAAA-MM-DD HH:MM" (ex.: "2026-12-07 09:00").
        convenio: Convênio do paciente ou "Particular".

    Returns:
        Sucesso: {"status": "sucesso", "protocolo", "paciente", "medico", "especialidade",
                  "data_hora", "data_hora_por_extenso", "convenio", "mensagem"}.
        Erro: {"status": "erro", "codigo", "mensagem", ...}. Códigos possíveis:
            HORARIO_OCUPADO (inclui "proximo_horario_disponivel" do mesmo médico — sugira-o
            ao paciente), HORARIO_INEXISTENTE, HORARIO_PASSADO, DATA_INVALIDA,
            MEDICO_NAO_ENCONTRADO, CONVENIO_NAO_ACEITO, DADOS_INCOMPLETOS.
            Quando há horários sugeridos, "horarios_por_extenso" traz cada um com o dia da
            semana (ex.: "quinta-feira, 03/12/2026 às 14:00").
    """
    estado = tool_context.state if tool_context is not None else {}
    paciente = (paciente or "").strip() or estado.get("paciente_nome", "")
    convenio = (convenio or "").strip() or estado.get("paciente_convenio", "")
    if not paciente:
        return _erro("DADOS_INCOMPLETOS", "Informe o nome do paciente.")

    dados_medico = buscar_medico(medico)
    if dados_medico is None:
        return _erro("MEDICO_NAO_ENCONTRADO",
                     f"Médico '{medico}' não encontrado. Use o nome retornado por consultar_especialistas.",
                     medicos_cadastrados=[m["nome"] for m in MEDICOS])
    nome_medico = dados_medico["nome"]

    conv = normalizar_convenio(convenio)
    if conv is None or not medico_aceita(dados_medico, conv):
        return _erro("CONVENIO_NAO_ACEITO",
                     f"{nome_medico} não atende pelo convênio '{convenio}'.",
                     convenios_aceitos=dados_medico["convenios"] + ["Particular"])

    instante = agenda_db.parse_data_hora(data_hora)
    if instante is None:
        return _erro("DATA_INVALIDA", "Use o formato 'AAAA-MM-DD HH:MM', ex.: '2026-12-07 09:00'.")
    chave = instante.strftime(agenda_db.FORMATO_DATA_HORA)

    with agenda_db.transacao() as db:
        agenda_medico = db["slots"].get(nome_medico, {})

        def proximo(apos: datetime) -> Optional[str]:
            livres = agenda_db.horarios_livres(db, nome_medico, a_partir=max(apos, agenda_db.agora()))
            if livres:
                return livres[0]
            todos = agenda_db.horarios_livres(db, nome_medico)
            return todos[0] if todos else None

        if instante <= agenda_db.agora():
            return _erro("HORARIO_PASSADO", f"O horário {chave} já passou.",
                         proximo_horario_disponivel=proximo(agenda_db.agora()))
        if chave not in agenda_medico:
            return _erro("HORARIO_INEXISTENTE",
                         f"{nome_medico} não atende em {chave}.",
                         proximo_horario_disponivel=proximo(instante),
                         outros_horarios_livres=agenda_db.horarios_livres(db, nome_medico, limite=5))
        if agenda_medico[chave] is not None:
            sugestao = proximo(instante)
            return _erro("HORARIO_OCUPADO",
                         f"O horário {chave} com {nome_medico} já está ocupado.",
                         medico=nome_medico,
                         horario_solicitado=chave,
                         proximo_horario_disponivel=sugestao,
                         outros_horarios_livres=agenda_db.horarios_livres(
                             db, nome_medico, a_partir=instante, limite=4)[1:])

        protocolo = _gerar_protocolo(db["consultas"])
        consulta = {
            "protocolo": protocolo,
            "paciente": paciente,
            "medico": nome_medico,
            "especialidade": dados_medico["especialidade"],
            "data_hora": chave,
            "convenio": conv,
            "status": "agendada",
            "criado_em": agenda_db.agora().strftime(agenda_db.FORMATO_DATA_HORA),
        }
        agenda_medico[chave] = protocolo
        db["consultas"][protocolo] = consulta

    if tool_context is not None:
        tool_context.state["paciente_nome"] = paciente
        tool_context.state["paciente_convenio"] = conv
        tool_context.state["ultimo_protocolo"] = protocolo

    dados = {k: v for k, v in consulta.items() if k not in ("status", "criado_em")}
    return {"status": "sucesso", **dados,
            "data_hora_por_extenso": agenda_db.descrever_data_hora(chave),
            "mensagem": f"Consulta confirmada. Protocolo {protocolo}."}


def cancelar_consulta(protocolo: str, tool_context: Optional[ToolContext] = None) -> bool:
    """Cancela uma consulta pelo protocolo e libera o horário na agenda.

    Args:
        protocolo: Código de protocolo recebido no agendamento (ex.: "CSI-7K2Q9A").

    Returns:
        True se a consulta foi cancelada e o horário liberado; False se o protocolo não
        existe ou a consulta já estava cancelada.
    """
    codigo = (protocolo or "").strip().upper()
    if codigo and not codigo.startswith("CSI-"):
        codigo = "CSI-" + codigo
    with agenda_db.transacao() as db:
        consulta = db["consultas"].get(codigo)
        if consulta is None or consulta["status"] != "agendada":
            return False
        consulta["status"] = "cancelada"
        consulta["cancelado_em"] = agenda_db.agora().strftime(agenda_db.FORMATO_DATA_HORA)
        slots = db["slots"].setdefault(consulta["medico"], {})
        if slots.get(consulta["data_hora"]) == codigo:
            slots[consulta["data_hora"]] = None

    if tool_context is not None and tool_context.state.get("ultimo_protocolo") == codigo:
        tool_context.state["ultimo_protocolo"] = ""
    return True
