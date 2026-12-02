"""Ferramentas do Agente de Triagem: guardam os dados do paciente na memória da sessão."""

from typing import Optional

from google.adk.tools import ToolContext

from clinica.data.catalogo import (
    CONVENIOS, ESPECIALIDADES, normalizar_convenio, normalizar_especialidade,
)


def registrar_dados_paciente(nome: str, convenio: str, sintomas: str, especialidade: str,
                             tool_context: Optional[ToolContext] = None) -> dict:
    """Salva na memória da sessão os dados coletados na triagem.

    Chame sempre que o paciente informar ou corrigir nome, convênio, sintomas ou a
    especialidade desejada. Campos ainda desconhecidos devem ser enviados como "" (vazio)
    e não apagam o que já foi salvo.

    Args:
        nome: Nome do paciente.
        convenio: Convênio informado ("Unimed", "Bradesco Saúde", "SulAmérica", "Amil") ou "Particular".
        sintomas: Resumo da queixa nas palavras do paciente (sem interpretar nem diagnosticar).
        especialidade: Especialidade sugerida/desejada (uma das especialidades da clínica).

    Returns:
        {"status": "ok", "dados_salvos": {...}, "pendentes": [...]} — "pendentes" lista o
        que ainda falta perguntar. Pode conter "avisos" quando convênio ou especialidade não
        forem reconhecidos.
    """
    estado = tool_context.state if tool_context is not None else {}
    avisos = []

    if nome and nome.strip():
        estado["paciente_nome"] = nome.strip()
    if convenio and convenio.strip():
        conv = normalizar_convenio(convenio)
        if conv is None:
            avisos.append(f"Convênio '{convenio}' não é aceito. Aceitos: {', '.join(CONVENIOS)}.")
        else:
            estado["paciente_convenio"] = conv
    if sintomas and sintomas.strip():
        estado["queixa_principal"] = sintomas.strip()
    if especialidade and especialidade.strip():
        esp = normalizar_especialidade(especialidade)
        if esp is None:
            avisos.append(f"Especialidade '{especialidade}' não existe na clínica. "
                          f"Disponíveis: {', '.join(ESPECIALIDADES)}.")
        else:
            estado["especialidade_sugerida"] = esp

    campos = {"paciente_nome": "nome", "paciente_convenio": "convenio",
              "especialidade_sugerida": "especialidade"}
    dados = {k: estado.get(k) for k in (*campos, "queixa_principal") if estado.get(k)}
    resposta = {"status": "ok", "dados_salvos": dados,
                "pendentes": [rotulo for chave, rotulo in campos.items() if not estado.get(chave)]}
    if avisos:
        resposta["avisos"] = avisos
    return resposta
