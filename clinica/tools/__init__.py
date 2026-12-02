"""Ferramentas (tools) registradas nos agentes do ADK."""

from clinica.tools.agenda_tools import agendar_consulta, cancelar_consulta, consultar_especialistas
from clinica.tools.triagem_tools import registrar_dados_paciente

__all__ = [
    "consultar_especialistas",
    "agendar_consulta",
    "cancelar_consulta",
    "registrar_dados_paciente",
]
