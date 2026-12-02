"""Catálogo simulado da Clínica Saúde Integrada: especialidades, médicos, convênios e grade."""

from clinica.texto import normalizar

PARTICULAR = "Particular"
CONVENIOS = ["Unimed", "Bradesco Saúde", "SulAmérica", "Amil", PARTICULAR]

# Dias da semana: 0 = segunda ... 4 = sexta
MEDICOS = [
    {"nome": "Dra. Helena Duarte", "especialidade": "Clínica Geral",
     "convenios": ["Unimed", "Bradesco Saúde", "SulAmérica", "Amil"],
     "dias": [0, 1, 2, 3, 4], "horas": ["08:00", "09:00", "10:00", "11:00", "14:00", "15:00", "16:00"]},
    {"nome": "Dr. Marcos Vieira", "especialidade": "Clínica Geral",
     "convenios": ["Unimed", "Amil"],
     "dias": [0, 2, 4], "horas": ["13:00", "14:00", "15:00", "16:00", "17:00"]},
    {"nome": "Dr. Ricardo Almeida", "especialidade": "Cardiologia",
     "convenios": ["Unimed", "Bradesco Saúde"],
     "dias": [0, 2], "horas": ["08:00", "09:00", "10:00", "11:00"]},
    {"nome": "Dra. Fernanda Lopes", "especialidade": "Cardiologia",
     "convenios": ["SulAmérica", "Amil"],
     "dias": [1, 3], "horas": ["14:00", "15:00", "16:00", "17:00"]},
    {"nome": "Dra. Camila Rocha", "especialidade": "Dermatologia",
     "convenios": ["Unimed", "SulAmérica"],
     "dias": [1, 3, 4], "horas": ["08:00", "09:00", "10:00", "11:00"]},
    {"nome": "Dr. Paulo Mendes", "especialidade": "Ortopedia",
     "convenios": ["Unimed", "Bradesco Saúde", "Amil"],
     "dias": [0, 1, 3], "horas": ["14:00", "15:00", "16:00", "17:00"]},
    {"nome": "Dra. Juliana Costa", "especialidade": "Pediatria",
     "convenios": ["Unimed", "Bradesco Saúde", "SulAmérica", "Amil"],
     "dias": [0, 1, 2, 3, 4], "horas": ["08:00", "09:00", "10:00", "11:00"]},
    {"nome": "Dra. Beatriz Nunes", "especialidade": "Ginecologia",
     "convenios": ["Unimed", "SulAmérica"],
     "dias": [1, 2, 4], "horas": ["09:00", "10:00", "11:00", "14:00"]},
    {"nome": "Dr. André Faria", "especialidade": "Neurologia",
     "convenios": ["Bradesco Saúde"],
     "dias": [2, 4], "horas": ["14:00", "15:00", "16:00"]},
    {"nome": "Dr. Lucas Teixeira", "especialidade": "Otorrinolaringologia",
     "convenios": ["Unimed", "Amil"],
     "dias": [0, 3], "horas": ["08:00", "09:00", "10:00", "11:00"]},
]

ESPECIALIDADES = sorted({m["especialidade"] for m in MEDICOS})

# Apelidos aceitos (já normalizados) -> nome oficial
_APELIDOS_ESPECIALIDADE = {
    "clinica geral": "Clínica Geral", "clinico geral": "Clínica Geral", "clinico": "Clínica Geral",
    "geral": "Clínica Geral", "clinica medica": "Clínica Geral", "medico geral": "Clínica Geral",
    "cardiologia": "Cardiologia", "cardiologista": "Cardiologia", "cardio": "Cardiologia",
    "dermatologia": "Dermatologia", "dermatologista": "Dermatologia", "dermato": "Dermatologia",
    "ortopedia": "Ortopedia", "ortopedista": "Ortopedia", "orto": "Ortopedia",
    "pediatria": "Pediatria", "pediatra": "Pediatria",
    "ginecologia": "Ginecologia", "ginecologista": "Ginecologia", "gineco": "Ginecologia",
    "neurologia": "Neurologia", "neurologista": "Neurologia", "neuro": "Neurologia",
    "otorrinolaringologia": "Otorrinolaringologia", "otorrinolaringologista": "Otorrinolaringologia",
    "otorrino": "Otorrinolaringologia",
}

_APELIDOS_CONVENIO = {
    "unimed": "Unimed",
    "bradesco": "Bradesco Saúde", "bradesco saude": "Bradesco Saúde",
    "sulamerica": "SulAmérica", "sul america": "SulAmérica", "sulamerica saude": "SulAmérica",
    "amil": "Amil",
    "particular": PARTICULAR, "nenhum": PARTICULAR, "sem convenio": PARTICULAR,
    "nao tenho": PARTICULAR, "nao tenho convenio": PARTICULAR, "privado": PARTICULAR,
}


def normalizar_especialidade(especialidade: str) -> str | None:
    """Converte o texto informado no nome oficial da especialidade (ou None)."""
    chave = normalizar(especialidade)
    if not chave:
        return None
    if chave in _APELIDOS_ESPECIALIDADE:
        return _APELIDOS_ESPECIALIDADE[chave]
    for apelido, oficial in _APELIDOS_ESPECIALIDADE.items():
        if apelido in chave.split() or chave in apelido:
            return oficial
    return None


def normalizar_convenio(convenio: str) -> str | None:
    """Converte o texto informado no nome oficial do convênio (ou None se não atendido)."""
    chave = normalizar(convenio)
    if not chave:
        return PARTICULAR
    if chave in _APELIDOS_CONVENIO:
        return _APELIDOS_CONVENIO[chave]
    for apelido, oficial in _APELIDOS_CONVENIO.items():
        if apelido in chave:
            return oficial
    return None


def buscar_medico(nome: str) -> dict | None:
    """Encontra o médico pelo nome (aceita sem título, sem acento, nome parcial)."""
    alvo = normalizar(nome)
    for prefixo in ("dra ", "dr "):
        if alvo.startswith(prefixo):
            alvo = alvo[len(prefixo):]
    if not alvo:
        return None
    candidatos = [m for m in MEDICOS if alvo in normalizar(m["nome"])]
    return candidatos[0] if len(candidatos) == 1 else None


def medico_aceita(medico: dict, convenio_oficial: str) -> bool:
    """Particular é sempre aceito; convênios dependem do médico."""
    return convenio_oficial == PARTICULAR or convenio_oficial in medico["convenios"]
