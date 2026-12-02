# CLAUDE.md — Recepcionista Virtual da Clínica Saúde Integrada

> Este arquivo é lido automaticamente pelo Claude Code. Ele contém **o que** deve ser
> construído, **as regras que não podem ser quebradas** e **o plano de desenvolvimento por
> etapas**. Trabalhe uma etapa por vez, na ordem, e só avance quando os critérios de
> aceite da etapa atual estiverem cumpridos e os testes passando.

---

## 1. Contexto

Você foi contratado para desenvolver o **núcleo inteligente de atendimento** da Clínica
Saúde Integrada. O sistema atua como um **recepcionista virtual** que:

1. compreende a necessidade do paciente;
2. faz uma **pré-triagem básica** (sem diagnosticar);
3. consulta a disponibilidade da agenda;
4. efetiva, remarca ou cancela consultas.

O objetivo acadêmico é projetar e implementar uma **arquitetura multiagente em Python com o
Google ADK (Agent Development Kit)**, explorando:

- roteamento de intenções entre agentes;
- gerenciamento de estado da conversa (memória de sessão);
- integração com ferramentas (tools) Python.

## Comandos úteis

```bash
pip install -r requirements.txt   # dependências
pytest -q                         # todos os testes (não precisam de chave de API)
python main.py --debug            # CLI mostrando tools e transferências
python main.py --reset            # recria a agenda simulada
adk web                           # interface web (rodar na raiz; escolher "clinica")
```

---

## 2. Requisitos obrigatórios

### 2.1 Arquitetura (mínimo dois agentes coordenados — nada de agente monolítico)

| Agente | Nome no código | Papel |
|---|---|---|
| Triagem e Recepção (orquestrador / `root_agent`) | `agente_triagem` | Recebe o paciente, coleta nome, convênio e sintomas ou especialidade; aplica o guardrail de emergência; sugere a especialidade; transfere para a agenda quando o paciente quer marcar, remarcar ou cancelar. |
| Gestão de Agenda (sub-agente) | `agente_agenda` | **Exclusivamente** consulta horários, verifica convênios aceitos e registra ou cancela consultas. Devolve o controle à triagem se o paciente trouxer sintomas ou assunto fora da agenda. |

A coordenação usa o mecanismo nativo do ADK: `sub_agents=[...]` no agente raiz e
transferência automática (`transfer_to_agent`).

### 2.2 Ferramentas (tools) — no mínimo estas três, com estas assinaturas

```python
consultar_especialistas(especialidade: str, convenio: str) -> list
agendar_consulta(paciente: str, medico: str, data_hora: str, convenio: str) -> dict
cancelar_consulta(protocolo: str) -> bool
```

- `consultar_especialistas`: retorna os médicos da especialidade que atendem o convênio
  informado (ou particular), com os horários livres.
- `agendar_consulta`: valida se o horário ainda está livre, registra a consulta em
  armazenamento local (JSON) e retorna um **protocolo de confirmação**.
- `cancelar_consulta`: localiza o agendamento pelo protocolo e **libera o horário** na agenda.

As funções podem receber um parâmetro extra `tool_context: ToolContext` (o ADK o injeta e
não o expõe ao modelo). Ferramentas auxiliares são permitidas (ex.: `registrar_dados_paciente`).

### 2.3 Regras de negócio (todas obrigatórias)

- **RN1 — Contexto preservado:** se o paciente já informou nome e convênio na triagem, o
  agente de agenda **não pergunta de novo**. Os dados ficam no `session.state` e são
  injetados no prompt do agente de agenda.
- **RN2 — Horário ocupado:** ao tentar agendar um horário ocupado, a ferramenta retorna um
  **erro tratado** (dict com `status="erro"`, `codigo="HORARIO_OCUPADO"` e o
  `proximo_horario_disponivel` do mesmo médico), e o agente **sugere proativamente** esse
  próximo horário.
- **RN3 — Sem diagnóstico e sem prescrição:** o system prompt da triagem contém instruções
  explícitas para **nunca prescrever medicamentos nem fechar diagnósticos**, limitando-se a
  sugerir a especialidade adequada.
- **RN4 — Guardrail de emergência:** sinais de alerta (dor no peito, falta de ar severa,
  desmaio, sinais de AVC, sangramento intenso, convulsão, ideação suicida etc.) geram
  **encaminhamento imediato ao pronto-socorro / SAMU 192**. Implementar em duas camadas:
  1. instrução explícita no prompt da triagem;
  2. verificação **determinística** em `before_model_callback` (não depende do LLM),
     registrada nos dois agentes.
- **RN5 — Execução:** CLI interativo em loop `while` (`python main.py`) **e** compatível com
  a interface nativa `adk web`.

---

## 3. Stack e convenções

- Python 3.10+; `google-adk`; `python-dotenv`; `pytest`.
- Modelo configurável por variável de ambiente `CLINICA_MODEL` (padrão `gemini-3.5-flash`).
  Chave em `.env` (`GOOGLE_API_KEY=...`). Nunca commitar `.env`.
- Armazenamento: arquivo JSON local; caminho configurável por `CLINICA_DB_PATH`
  (padrão `clinica/data/agenda.json`). Escrita protegida por `threading.Lock` e gravação
  atômica (arquivo temporário + `os.replace`).
- Formato de data/hora: `"AAAA-MM-DD HH:MM"` (ex.: `"2026-12-07 09:00"`).
- Protocolo: `CSI-` + 6 caracteres maiúsculos alfanuméricos (ex.: `CSI-7K2Q9A`).
- Comparações de texto (especialidade, convênio, médico, palavras de alerta) **sem acento e
  sem diferenciar maiúsculas**.
- Código, docstrings e mensagens ao usuário em **português do Brasil**.
- As docstrings das tools são lidas pelo LLM: descreva claramente parâmetros e retorno.
- Ferramentas **nunca lançam exceção** para erro de negócio: retornam dict com
  `status: "erro"`, `codigo` e `mensagem`.

### Estrutura de pastas esperada

```
clinica-saude-integrada/
├── CLAUDE.md                 # este arquivo
├── README.md
├── requirements.txt
├── .env.example
├── main.py                   # CLI interativo (loop while)
├── clinica/                  # pacote do agente (compatível com `adk web`)
│   ├── __init__.py           # from . import agent
│   ├── agent.py              # expõe root_agent
│   ├── config.py
│   ├── prompts.py
│   ├── guardrails.py
│   ├── data/
│   │   └── catalogo.py       # médicos, especialidades, convênios, grade de horários
│   └── tools/
│       ├── __init__.py
│       ├── agenda_db.py      # persistência JSON
│       ├── agenda_tools.py   # consultar_especialistas, agendar_consulta, cancelar_consulta
│       └── triagem_tools.py  # registrar_dados_paciente
└── tests/
    ├── conftest.py
    ├── test_agenda_tools.py
    ├── test_guardrails.py
    ├── test_agents.py
    └── test_integracao.py    # fluxo completo com LLM simulado (sem chave de API)
```

### Chaves de estado da sessão (`session.state`)

| Chave | Quem grava | Uso |
|---|---|---|
| `paciente_nome` | `registrar_dados_paciente` / `agendar_consulta` | Não perguntar o nome de novo |
| `paciente_convenio` | `registrar_dados_paciente` / `agendar_consulta` | Não perguntar o convênio de novo |
| `especialidade_sugerida` | `registrar_dados_paciente` | Agenda já sabe o que buscar |
| `queixa_principal` | `registrar_dados_paciente` | Contexto (sem diagnóstico) |
| `ultimo_protocolo` | `agendar_consulta` | Facilitar cancelamento/remarcação |
| `alerta_emergencia` | guardrail | Auditoria do encaminhamento |

O prompt do agente de agenda usa placeholders opcionais do ADK: `{paciente_nome?}`,
`{paciente_convenio?}`, `{especialidade_sugerida?}`, `{ultimo_protocolo?}`.

---

## 4. Desenvolvimento por etapas

> **Regra de trabalho:** execute uma etapa por vez. Ao terminar, rode `pytest -q`, confira
> os critérios de aceite, marque a etapa como concluída (`[x]`) aqui neste arquivo e só então
> passe para a próxima. Se um critério falhar, corrija antes de seguir.

### [x] Etapa 0 — Setup do projeto
- Criar a estrutura de pastas acima, `requirements.txt` (`google-adk`, `python-dotenv`,
  `pytest`), `.env.example` e `.gitignore` (`.env`, `__pycache__/`, `clinica/data/agenda.json`).
- `clinica/config.py` lê `.env` e expõe `MODEL`, `DB_PATH`, `APP_NAME`.

**Aceite:** `pip install -r requirements.txt` funciona; `python -c "import clinica.config"` não falha.

### [x] Etapa 1 — Camada de dados (clínica simulada)
- `clinica/data/catalogo.py`: ao menos 6 especialidades (Clínica Geral, Cardiologia,
  Dermatologia, Ortopedia, Pediatria, Ginecologia, Neurologia, Otorrinolaringologia…),
  1–2 médicos por especialidade, convênios aceitos por médico (Unimed, Bradesco Saúde,
  SulAmérica, Amil) e **Particular sempre aceito**. Grade de horários por médico
  (dias da semana e horas).
- `clinica/tools/agenda_db.py`: carrega/salva JSON; na primeira execução gera a agenda dos
  próximos 10 dias úteis a partir da grade; funções para listar slots livres, ocupar,
  liberar, buscar consulta por protocolo; `resetar_agenda()` para testes.

**Aceite:** gerar a agenda cria o JSON; ocupar e liberar um slot persiste após recarregar.

### [x] Etapa 2 — Ferramentas de agenda
- Implementar as três tools obrigatórias (assinaturas da seção 2.2) em `agenda_tools.py`.
- `consultar_especialistas`: normaliza especialidade/convênio (aceita apelidos como
  "cardio", "ortopedista"); retorna lista de dicts `{medico, especialidade, convenios_aceitos,
  horarios_livres: [...]}` (no máximo 8 horários futuros por médico). Sem resultado →
  lista vazia.
- `agendar_consulta`: valida médico, convênio aceito, formato da data, horário existente na
  grade, horário no futuro e horário livre. Sucesso → `{status: "sucesso", protocolo, ...}`.
  Ocupado → **RN2** (`codigo="HORARIO_OCUPADO"` + `proximo_horario_disponivel`).
  Grava `paciente_nome`, `paciente_convenio` e `ultimo_protocolo` no estado quando houver
  `tool_context`.
- `cancelar_consulta`: retorna `True` se cancelou e liberou o horário; `False` se o protocolo
  não existe ou já estava cancelado.

**Aceite (testes em `tests/test_agenda_tools.py`):** filtro por convênio; particular sempre
aceito; agendamento gera protocolo; duplo agendamento retorna `HORARIO_OCUPADO` com próximo
horário; convênio não aceito retorna erro; cancelar libera o slot; cancelar duas vezes → `False`.

### [x] Etapa 3 — Guardrail de emergência
- `clinica/guardrails.py`: `detectar_emergencia(texto) -> str | None` com lista de sinais
  de alerta normalizados (sem acento), incluindo variações ("dor no peito", "aperto no
  peito", "falta de ar", "nao consigo respirar", "desmaiei", "boca torta", "convulsao",
  "sangramento intenso", "quero me matar"...).
- `MENSAGEM_EMERGENCIA`: orienta procurar o pronto-socorro mais próximo ou ligar **SAMU 192**
  (e CVV 188 para sofrimento emocional), sem diagnosticar.
- `bloquear_emergencia(callback_context, llm_request)`: `before_model_callback` que olha a
  **última mensagem do usuário**; se houver alerta, grava `alerta_emergencia` no estado e
  retorna um `LlmResponse` com a mensagem de emergência (o LLM nem é chamado).

**Aceite (testes em `tests/test_guardrails.py`):** frases com e sem acento disparam o alerta;
frases comuns ("quero marcar dermatologista", "dor no joelho") não disparam.

### [x] Etapa 4 — Agente de Gestão de Agenda
- `prompts.py`: `INSTRUCAO_AGENDA` com escopo exclusivo de agenda, uso dos placeholders de
  estado (RN1), passo a passo de marcar / remarcar (= cancelar + agendar) / cancelar,
  confirmação explícita com o paciente antes de agendar ou cancelar, tratamento do erro
  `HORARIO_OCUPADO` sugerindo o próximo horário (RN2) e devolução à triagem para assuntos
  clínicos.
- Em `agent.py`, criar `agente_agenda` com tools `consultar_especialistas`,
  `agendar_consulta`, `cancelar_consulta` e `before_model_callback=bloquear_emergencia`.

**Aceite:** agente instancia sem erro; possui exatamente as tools de agenda.

### [x] Etapa 5 — Agente de Triagem (orquestrador) e memória de sessão
- `triagem_tools.py`: `registrar_dados_paciente(nome, convenio, sintomas, especialidade,
  tool_context)` grava as chaves de estado da seção 3 (só sobrescreve campos não vazios).
- `INSTRUCAO_TRIAGEM`: acolhimento, coleta de nome + convênio + queixa, lista das
  especialidades da clínica gerada a partir do catálogo, **proibição explícita de
  diagnóstico e prescrição (RN3)**, regra de emergência (RN4), e quando transferir para
  `agente_agenda`.
- `agente_triagem` (= `root_agent`) com `sub_agents=[agente_agenda]`,
  tool `registrar_dados_paciente` e `before_model_callback=bloquear_emergencia`.
- Fábrica `criar_agentes(model)` para permitir injetar um modelo simulado nos testes.

**Aceite:** `root_agent.sub_agents` contém o agente de agenda; o prompt da triagem contém as
proibições de RN3.

### [x] Etapa 6 — Interfaces de execução
- `main.py`: CLI com `Runner` + `InMemorySessionService`, uma sessão por execução, loop
  `while` lendo `input()`, comandos `sair` e `/estado` (mostra o `session.state`), exibe o
  nome do agente que respondeu.
- `clinica/__init__.py` com `from . import agent` para o `adk web` (rodar `adk web` na
  pasta raiz do projeto e escolher `clinica`).

**Aceite:** `python main.py` inicia e encerra com `sair`; `adk web` lista o agente `clinica`.

### [x] Etapa 7 — Testes de integração e documentação
- `tests/test_integracao.py`: um `BaseLlm` **simulado** (roteiro de respostas) para rodar o
  `Runner` real do ADK sem chave de API, cobrindo:
  1. triagem registra dados → transfere para agenda → o prompt do agente de agenda já
     contém nome e convênio (RN1);
  2. agendamento em horário ocupado → resposta de erro tratada chega ao modelo com
     `proximo_horario_disponivel` (RN2);
  3. mensagem com "dor no peito" → resposta de emergência **sem chamar o modelo** (RN4).
- `README.md`: instalação, configuração do `.env`, como rodar CLI / `adk web` / testes,
  arquitetura (diagrama em texto), roteiro de demonstração.

**Aceite:** `pytest -q` 100% verde; README permite rodar o projeto do zero.

---

## 5. Checklist final de entrega

- [x] Dois agentes especializados coordenados (triagem → agenda) via `sub_agents`.
- [x] Três tools obrigatórias com as assinaturas exigidas.
- [x] RN1 contexto preservado (estado + placeholders no prompt da agenda).
- [x] RN2 horário ocupado → erro tratado + sugestão do próximo horário.
- [x] RN3 prompt da triagem proíbe diagnóstico e prescrição.
- [x] RN4 guardrail de emergência no prompt **e** em callback determinístico.
- [x] RN5 CLI (`python main.py`) e `adk web` funcionando.
- [x] `pytest -q` passando.
