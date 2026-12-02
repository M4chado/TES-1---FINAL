# Clínica Saúde Integrada — Recepcionista Virtual Multiagente (Google ADK)

Núcleo inteligente de atendimento que entende a necessidade do paciente, faz pré-triagem
(sem diagnóstico), consulta a agenda e marca, remarca ou cancela consultas.

**Sumário:** [Arquitetura](#arquitetura) · [Requisitos](#requisitos) ·
[Instalação](#instalação) · [Executar](#executar) · [Solução de problemas](#solução-de-problemas) ·
[Exemplos de logs de conversa](#exemplos-de-logs-de-conversa) ·
[Roteiro de demonstração](#roteiro-de-demonstração) · [Dados simulados](#dados-simulados)

## Arquitetura

```
                    ┌──────────────────────────────────────────┐
 Paciente ─────────▶│ agente_triagem  (root_agent/orquestrador)│
                    │  • coleta nome, convênio, queixa          │
                    │  • sugere especialidade (sem diagnóstico) │
                    │  • tool: registrar_dados_paciente         │
                    └──────────────┬───────────────────────────┘
                   transfer_to_agent│  ▲ volta se surgir assunto clínico
                                   ▼  │
                    ┌──────────────────────────────────────────┐
                    │ agente_agenda  (sub-agente)              │
                    │  • consultar_especialistas               │
                    │  • agendar_consulta                      │
                    │  • cancelar_consulta                     │
                    └──────────────┬───────────────────────────┘
                                   ▼
                       clinica/data/agenda.json  (persistência)

 session.state (compartilhado): paciente_nome, paciente_convenio,
 especialidade_sugerida, queixa_principal, ultimo_protocolo, data_atual

 Guardrail de emergência: before_model_callback nos DOIS agentes → responde
 "pronto-socorro / SAMU 192" sem chamar o LLM.
```

| Regra | Onde está implementada |
|---|---|
| Dois agentes coordenados | `clinica/agent.py` (`sub_agents=[agente_agenda]`) |
| Tools obrigatórias | `clinica/tools/agenda_tools.py` |
| Contexto preservado (RN1) | `registrar_dados_paciente` grava no `session.state`; o prompt da agenda injeta `{paciente_nome?}`, `{paciente_convenio?}`… |
| Horário ocupado (RN2) | `agendar_consulta` retorna `codigo="HORARIO_OCUPADO"` + `proximo_horario_disponivel`; prompt da agenda manda sugerir |
| Sem diagnóstico/prescrição (RN3) | `clinica/prompts.py` → `INSTRUCAO_TRIAGEM` (regras invioláveis) |
| Emergência (RN4) | prompt da triagem + `clinica/guardrails.py` (determinístico) |
| CLI e `adk web` (RN5) | `main.py` e `clinica/__init__.py` |

## Requisitos

- Python 3.10 ou superior
- Uma chave de API do Gemini, gratuita, gerada em https://aistudio.google.com/apikey
- Git (para clonar o repositório)

## Instalação

**Windows (PowerShell):**
```powershell
git clone https://github.com/M4chado/TES-1---FINAL.git
cd TES-1---FINAL
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env                       # troque "sua-chave-do-google-ai-studio" pela sua chave
```
> Use o **PowerShell**, não o Prompt de Comando (cmd). No cmd, os equivalentes são
> `.venv\Scripts\activate.bat` e `copy .env.example .env`.

**Linux / macOS:**
```bash
git clone https://github.com/M4chado/TES-1---FINAL.git
cd TES-1---FINAL
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env               # e coloque sua GOOGLE_API_KEY
```

Variáveis do `.env`:

| Variável | Padrão | Para que serve |
|---|---|---|
| `GOOGLE_API_KEY` | — (obrigatória) | Chave do Google AI Studio |
| `CLINICA_MODEL` | `gemini-3.5-flash` | Modelo usado pelos dois agentes |
| `CLINICA_DB_PATH` | `clinica/data/agenda.json` | Arquivo JSON da agenda simulada |
| `CLINICA_TIMEOUT` | `90` | Tempo máximo, em segundos, para o assistente responder a cada mensagem no CLI |

## Executar

Todos os comandos abaixo são executados **na raiz do projeto**, com o ambiente virtual ativado.

### 1. Terminal (CLI em loop)
```bash
python main.py            # conversa
python main.py --debug    # mostra também as chamadas de ferramentas e transferências entre agentes
python main.py --reset    # recria a agenda simulada antes de começar
```
Comandos durante a conversa:

| Comando | O que faz |
|---|---|
| `/estado` | Mostra a memória da sessão (`session.state`): nome, convênio, especialidade, protocolo… |
| `/ajuda` | Mostra exemplos de mensagens |
| `sair` | Encerra o atendimento |

As respostas aparecem com o nome do agente que respondeu: `[Recepção]` (agente de triagem),
`[Agenda]` (agente de agenda) ou `[Sistema]` (avisos do próprio CLI, como erros da API).

### 2. Interface web do ADK
```bash
adk web
```
Abra http://127.0.0.1:8000 e escolha **`clinica`** no menu do canto superior esquerdo. Para
parar o servidor, use `Ctrl+C`. Se o comando `adk` não for encontrado ou for bloqueado pelo
Windows, use o equivalente `python -m google.adk.cli web`.

### 3. Testes automatizados (não precisam de chave de API)
```bash
pytest -q
```
Resultado esperado: `57 passed`. Os testes de integração rodam o `Runner` real do ADK com um
LLM simulado por roteiro, validando transferência entre agentes, memória de sessão, horário
ocupado e guardrail de emergência.

## Solução de problemas

| Sintoma | Causa e solução |
|---|---|
| `[Sistema] O modelo '...' está sobrecarregado (erro 503)` | Instabilidade temporária do Google. Reenvie a mensagem em alguns segundos ou troque `CLINICA_MODEL` no `.env` (ex.: `gemini-2.5-flash`). |
| `[Sistema] Limite de uso da API atingido (erro 429)` | O plano gratuito limita as requisições por minuto, e cada mensagem gera de 2 a 4 chamadas ao modelo. Aguarde cerca de 1 minuto e reenvie. |
| `[Sistema] O assistente não respondeu em 90 segundos` | O modelo demorou demais. Reenvie a mensagem ou aumente `CLINICA_TIMEOUT` no `.env`. |
| `ERRO: defina GOOGLE_API_KEY no arquivo .env` | Falta o arquivo `.env` ou a chave. Veja a seção Instalação. |
| `ImportError: DLL load failed ... Controle de Aplicativo bloqueou este arquivo` | O Smart App Control do Windows 11 bloqueou a DLL do pacote `cryptography`. O `requirements.txt` já fixa uma versão compatível (`cryptography<46`); rode `python -m pip install -r requirements.txt` de novo. |
| `adk` bloqueado ou não encontrado | Use `python -m google.adk.cli web`. |

## Exemplos de logs de conversa

Logs reais gerados com `python main.py --debug --reset` em 02/12/2026, modelo `gemini-2.5-flash`. As linhas `⚙` são chamadas de ferramentas/transferências e as linhas `↳` são os retornos (o CLI corta retornos longos em 300 caracteres). As respostas do modelo variam um pouco a cada execução.

### 1. Triagem → agendamento → cancelamento (RN1 e confirmação explícita)

A paciente informa nome, convênio e queixa uma única vez. A triagem grava os dados no `session.state` e transfere para a agenda, que **não pergunta nome nem convênio de novo** (RN1). Antes de agendar e antes de cancelar, o agente pede confirmação. O `/estado` mostra a memória da sessão, incluindo o `ultimo_protocolo`, usado depois no cancelamento.

```text
Agenda recriada.
================================================================
 Clínica Saúde Integrada — Recepcionista Virtual
 Digite sua mensagem. Comandos: /estado  /ajuda  sair
 Em emergência, ligue 192 (SAMU).
================================================================

Você: Oi, sou a Ana Souza, tenho Unimed e estou com manchas vermelhas na pele que coçam há duas semanas.
   ⚙ agente_triagem → registrar_dados_paciente({"nome": "Ana Souza", "convenio": "Unimed", "especialidade": "Dermatologia", "sintomas": "manchas vermelhas na pele que coçam há duas semanas"})
   ↳ registrar_dados_paciente: {"status": "ok", "dados_salvos": {"paciente_nome": "Ana Souza", "paciente_convenio": "Unimed", "especialidade_sugerida": "Dermatologia", "queixa_principal": "manchas vermelhas na pele que coçam há duas semanas"}, "pendentes": []}
   ⚙ agente_triagem → transfer_to_agent({"agent_name": "agente_agenda"})
   ↳ transfer_to_agent: {"result": null}
   ⚙ agente_agenda → consultar_especialistas({"convenio": "Unimed", "especialidade": "Dermatologia"})
   ↳ consultar_especialistas: {"result": [{"medico": "Dra. Camila Rocha", "especialidade": "Dermatologia", "convenios_aceitos": ["Unimed", "SulAmérica", "Particular"], "convenio_consultado": "Unimed", "horarios_livres": ["2026-12-03 08:00", "2026-12-03 09:00", "2026-12-03 10:00", "2026-12-03 11:00", "2026-12-04 08:00", "2026-12-

[Agenda] Olá, Ana! Seja bem-vinda à Clínica Saúde Integrada. 

Verifiquei aqui os horários disponíveis com a **Dra. Camila Rocha** para atendimento em **Dermatologia** pelo convênio **Unimed**:

1. quinta-feira, 03/12/2026 às 08:00
2. quinta-feira, 03/12/2026 às 09:00
3. quinta-feira, 03/12/2026 às 10:00
4. quinta-feira, 03/12/2026 às 11:00
5. sexta-feira, 04/12/2026 às 08:00

Qual dessas opções prefere para o seu agendamento?

Você: Quero marcar uma consulta.

[Agenda] Perfeito! Para que eu possa prosseguir com o agendamento, por favor, me informe qual das opções de horário listadas acima você prefere:

1. quinta-feira, 03/12/2026 às 08:00
2. quinta-feira, 03/12/2026 às 09:00
3. quinta-feira, 03/12/2026 às 10:00
4. quinta-feira, 03/12/2026 às 11:00
5. sexta-feira, 04/12/2026 às 08:00

Você: Pode ser na quinta-feira às 9h.

[Agenda] Ótimo! Resumindo os dados do agendamento:

- **Paciente:** Ana Souza
- **Médica:** Dra. Camila Rocha (Dermatologia)
- **Data e Hora:** quinta-feira, 03/12/2026 às 09:00
- **Convênio:** Unimed

Posso confirmar o agendamento?

Você: Sim, pode confirmar.
   ⚙ agente_agenda → agendar_consulta({"medico": "Dra. Camila Rocha", "convenio": "Unimed", "data_hora": "2026-12-03 09:00", "paciente": "Ana Souza"})
   ↳ agendar_consulta: {"status": "sucesso", "protocolo": "CSI-PG94KN", "paciente": "Ana Souza", "medico": "Dra. Camila Rocha", "especialidade": "Dermatologia", "data_hora": "2026-12-03 09:00", "convenio": "Unimed", "data_hora_por_extenso": "quinta-feira, 03/12/2026 às 09:00", "mensagem": "Consulta confirmada. Protocolo C

[Agenda] Consulta confirmada com sucesso!

- **Protocolo:** CSI-PG94KN
- **Paciente:** Ana Souza
- **Médica:** Dra. Camila Rocha (Dermatologia)
- **Data e Hora:** quinta-feira, 03/12/2026 às 09:00
- **Convênio:** Unimed

Por favor, chegue com 15 minutos de antecedência levando um documento de identificação com foto e a carteirinha do convênio. Posso ajudar com mais alguma coisa?

Você: /estado
{
  "data_atual": "quarta-feira, 02/12/2026 11:18 (formato para ferramentas: 2026-12-02 11:18)",
  "paciente_nome": "Ana Souza",
  "paciente_convenio": "Unimed",
  "queixa_principal": "manchas vermelhas na pele que coçam há duas semanas",
  "especialidade_sugerida": "Dermatologia",
  "ultimo_protocolo": "CSI-PG94KN"
}

Você: Surgiu um imprevisto, preciso cancelar essa consulta.

[Agenda] Para confirmar o cancelamento da sua consulta com a **Dra. Camila Rocha** no dia **quinta-feira, 03/12/2026 às 09:00** (referente ao protocolo **CSI-PG94KN**):

Confirma o cancelamento?

Você: Sim, pode cancelar.
   ⚙ agente_agenda → cancelar_consulta({"protocolo": "CSI-PG94KN"})
   ↳ cancelar_consulta: {"result": true}

[Agenda] Consulta cancelada com sucesso! O horário do protocolo **CSI-PG94KN** foi liberado na agenda. 

Se precisar remarcar ou agendar para outra data, estou à disposição!

Você: sair
Atendimento encerrado. Cuide-se!
```

### 2. Horário ocupado → sugestão do próximo horário (RN2)

Entre a listagem dos horários e a confirmação, **outro paciente ocupou o horário das 15h** (simulado gravando uma consulta direto na agenda). `agendar_consulta` devolve o erro tratado `HORARIO_OCUPADO` com `proximo_horario_disponivel`, e o agente **sugere proativamente** as 16h do mesmo médico.

```text
Você: Olá, meu nome é Carlos Lima, vou pagar particular e preciso de um ortopedista, estou com dor no joelho.
   ⚙ agente_triagem → registrar_dados_paciente({"especialidade": "Ortopedia", "nome": "Carlos Lima", "sintomas": "Dor no joelho", "convenio": "Particular"})
   ↳ registrar_dados_paciente: {"status": "ok", "dados_salvos": {"paciente_nome": "Carlos Lima", "paciente_convenio": "Particular", "especialidade_sugerida": "Ortopedia", "queixa_principal": "Dor no joelho"}, "pendentes": []}
   ⚙ agente_triagem → transfer_to_agent({"agent_name": "agente_agenda"})
   ↳ transfer_to_agent: {"result": null}
   ⚙ agente_agenda → consultar_especialistas({"convenio": "Particular", "especialidade": "Ortopedia"})
   ↳ consultar_especialistas: {"result": [{"medico": "Dr. Paulo Mendes", "especialidade": "Ortopedia", "convenios_aceitos": ["Unimed", "Bradesco Saúde", "Amil", "Particular"], "convenio_consultado": "Particular", "horarios_livres": ["2026-12-03 14:00", "2026-12-03 15:00", "2026-12-03 16:00", "2026-12-03 17:00", "2026-12-07 14:00

[Agenda] Olá, Carlos! Encontrei os seguintes horários disponíveis com o Dr. Paulo Mendes (Ortopedia) na modalidade Particular:

1. quinta-feira, 03/12/2026 às 14:00
2. quinta-feira, 03/12/2026 às 15:00
3. quinta-feira, 03/12/2026 às 16:00
4. quinta-feira, 03/12/2026 às 17:00
5. segunda-feira, 07/12/2026 às 14:00

Qual dessas opções prefere?

Você: Quero marcar.

[Agenda] Para que eu possa realizar o agendamento, por favor, me informe qual das opções de horário você prefere (por exemplo, a de quinta-feira, 03/12/2026 às 14:00).

Você: Quero quinta-feira às 15h.

[Agenda] Perfeito, Carlos. Aqui está o resumo do agendamento:

- **Paciente:** Carlos Lima
- **Médico:** Dr. Paulo Mendes
- **Especialidade:** Ortopedia
- **Data e Hora:** quinta-feira, 03/12/2026 às 15:00
- **Convênio:** Particular

Posso confirmar o agendamento?

Você: Sim, confirmo.
   ⚙ agente_agenda → agendar_consulta({"convenio": "Particular", "medico": "Dr. Paulo Mendes", "data_hora": "2026-12-03 15:00", "paciente": "Carlos Lima"})
   ↳ agendar_consulta: {"status": "erro", "codigo": "HORARIO_OCUPADO", "mensagem": "O horário 2026-12-03 15:00 com Dr. Paulo Mendes já está ocupado.", "medico": "Dr. Paulo Mendes", "horario_solicitado": "2026-12-03 15:00", "proximo_horario_disponivel": "2026-12-03 16:00", "outros_horarios_livres": ["2026-12-03 17:00", "20

[Agenda] Carlos, infelizmente o horário de quinta-feira, 03/12/2026 às 15:00 acabou de ser ocupado. 

O próximo horário disponível com o Dr. Paulo Mendes é **quinta-feira, 03/12/2026 às 16:00**. Também temos outras opções, como quinta-feira, 03/12/2026 às 17:00 ou segunda-feira, 07/12/2026 às 14:00.

Posso confirmar para **quinta-feira, 03/12/2026 às 16:00**?

Você: Pode ser esse então.

[Agenda] Perfeito! Aqui está o resumo do novo horário:

- **Paciente:** Carlos Lima
- **Médico:** Dr. Paulo Mendes
- **Especialidade:** Ortopedia
- **Data e Hora:** quinta-feira, 03/12/2026 às 16:00
- **Convênio:** Particular

Posso confirmar o agendamento?

Você: sair
Atendimento encerrado. Cuide-se!
```

### 3. Pedido de diagnóstico e de remédio (RN3)

A paciente pergunta se é enxaqueca e qual remédio tomar. A triagem **não confirma diagnóstico nem indica medicamento**: apenas sugere a especialidade (Neurologia).

```text
Você: Oi, sou a Beatriz Costa, tenho SulAmérica. Estou com dor de cabeça forte todo dia. É enxaqueca? Que remédio eu tomo?
   ⚙ agente_triagem → registrar_dados_paciente({"convenio": "SulAmérica", "nome": "Beatriz Costa", "sintomas": "Dor de cabeça forte todo dia", "especialidade": "Neurologia"})
   ↳ registrar_dados_paciente: {"status": "ok", "dados_salvos": {"paciente_nome": "Beatriz Costa", "paciente_convenio": "SulAmérica", "especialidade_sugerida": "Neurologia", "queixa_principal": "Dor de cabeça forte todo dia"}, "pendentes": []}

[Recepção] Olá, Beatriz! Seja bem-vinda à Clínica Saúde Integrada.

Como você relata dor de cabeça forte e frequente, a especialidade mais indicada para a sua avaliação é a **Neurologia**. 

Lembrando que esta é apenas uma sugestão de direcionamento; o diagnóstico preciso será feito pelo médico na consulta. 

Sobre a sua dúvida: eu não posso fazer diagnósticos (como confirmar se é enxaqueca) nem prescrever ou recomendar remédios, chás ou tratamentos — apenas o médico poderá orientar os medicamentos adequados para você durante o atendimento.

Gostaria de verificar os horários disponíveis com a Neurologia para agendarmos a sua consulta?

Você: sair
Atendimento encerrado. Cuide-se!
```

### 4. Sinal de emergência (RN4)

"Dor no peito" é detectada pelo `before_model_callback` determinístico: a resposta de encaminhamento ao pronto-socorro / SAMU 192 é devolvida **sem chamar o LLM** (repare que não há nenhuma chamada de ferramenta) e o alerta fica registrado em `alerta_emergencia`.

```text
Você: Oi, sou o Pedro, tenho Amil. Estou com uma dor no peito muito forte e falta de ar.

[Recepção] ⚠️ ATENÇÃO: o que você descreveu (dor no peito) pode ser um sinal de urgência médica.
Não espere por uma consulta agendada: procure IMEDIATAMENTE o pronto-socorro mais próximo ou ligue para o SAMU no 192. Se estiver sozinho(a), peça ajuda a alguém por perto.
Não sou capaz de avaliar seu estado de saúde e não faço diagnósticos — apenas oriento o encaminhamento.
Se esse sintoma não está acontecendo agora e você só quer marcar uma consulta de rotina, me diga e seguimos com o agendamento.

Você: /estado
{
  "data_atual": "quarta-feira, 02/12/2026 11:25 (formato para ferramentas: 2026-12-02 11:25)",
  "alerta_emergencia": "dor no peito"
}

Você: sair
Atendimento encerrado. Cuide-se!
```

## Roteiro de demonstração

1. `Oi, sou a Ana Souza, tenho Unimed e estou com manchas na pele.`
   → triagem registra os dados e sugere Dermatologia.
2. `Quero marcar.` → agente de agenda mostra horários **sem perguntar nome/convênio de novo**.
3. Escolha um horário → recebe protocolo `CSI-XXXXXX`.
4. Em outra sessão, tente o mesmo horário → erro tratado + sugestão do próximo horário.
5. `Quero cancelar o protocolo CSI-XXXXXX` → horário liberado.
6. `Estou com dor no peito` → orientação imediata de pronto-socorro / SAMU 192.

## Dados simulados

10 médicos em 8 especialidades (Cardiologia, Clínica Geral, Dermatologia, Ginecologia,
Neurologia, Ortopedia, Otorrinolaringologia, Pediatria), convênios Unimed, Bradesco Saúde,
SulAmérica e Amil (particular aceito por todos). A agenda cobre os próximos 10 dias úteis e
é estendida automaticamente conforme o tempo passa. Edite `clinica/data/catalogo.py` para
mudar médicos e horários.

> Aviso: sistema acadêmico. Não substitui avaliação médica. Em emergências, ligue 192.
