# Clínica Saúde Integrada — Recepcionista Virtual Multiagente (Google ADK)

Núcleo inteligente de atendimento que entende a necessidade do paciente, faz pré-triagem
(sem diagnóstico), consulta a agenda e marca, remarca ou cancela consultas.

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

## Instalação

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # e coloque sua GOOGLE_API_KEY (Google AI Studio)
```

Variáveis do `.env`:

| Variável | Padrão | Para que serve |
|---|---|---|
| `GOOGLE_API_KEY` | — (obrigatória) | Chave do Google AI Studio |
| `CLINICA_MODEL` | `gemini-3.5-flash` | Modelo usado pelos dois agentes |
| `CLINICA_DB_PATH` | `clinica/data/agenda.json` | Arquivo JSON da agenda simulada |
| `CLINICA_TIMEOUT` | `90` | Tempo máximo, em segundos, para o assistente responder a cada mensagem no CLI |

Se o modelo estiver sobrecarregado (erro 503) ou não responder dentro de `CLINICA_TIMEOUT`,
o CLI mostra um aviso curto e continua aberto: basta reenviar a mensagem. Se o problema
persistir, troque `CLINICA_MODEL` (ex.: `gemini-2.5-flash`).

## Executar

**Terminal (CLI em loop):**
```bash
python main.py            # conversa
python main.py --debug    # mostra chamadas de ferramentas
python main.py --reset    # recria a agenda simulada
```
Comandos no chat: `/estado` (memória da sessão), `/ajuda`, `sair`.

**Interface web do ADK:**
```bash
adk web                   # na raiz do projeto; abra http://localhost:8000 e escolha "clinica"
```

**Testes (não precisam de chave de API):**
```bash
pytest -q
```
Os testes de integração rodam o `Runner` real do ADK com um LLM simulado por roteiro,
validando transferência entre agentes, memória de sessão, horário ocupado e guardrail.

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
