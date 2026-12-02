"""CLI interativo da recepcionista virtual (loop while).

Uso:
    python main.py            # conversa normal
    python main.py --debug    # mostra chamadas de ferramentas e transferências
    python main.py --reset    # recria a agenda antes de começar

Comandos durante a conversa: /estado, /ajuda, sair
"""

import asyncio
import json
import logging
import os
import sys
import uuid

from typing import Optional

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import errors as genai_errors
from google.genai import types

from clinica import config
from clinica.agent import root_agent
from clinica.tools import agenda_db

USER_ID = "paciente_cli"
ROTULOS = {"agente_triagem": "Recepção", "agente_agenda": "Agenda"}

# Tempo máximo (s) para o assistente responder a uma mensagem. O cliente do Gemini não
# tem timeout por padrão: com o modelo sobrecarregado, o CLI poderia ficar travado.
TEMPO_LIMITE_RESPOSTA = float(os.getenv("CLINICA_TIMEOUT", "90"))


def _erro_da_api(erro: BaseException) -> Optional[genai_errors.APIError]:
    """Procura um erro da API do Gemini na cadeia de exceções (o ADK às vezes o embrulha)."""
    vistos = set()
    atual: Optional[BaseException] = erro
    while atual is not None and id(atual) not in vistos:
        if isinstance(atual, genai_errors.APIError):
            return atual
        vistos.add(id(atual))
        atual = atual.__cause__ or atual.__context__
    return None


def mensagem_de_erro(erro: BaseException) -> str:
    """Traduz uma falha ao falar com o modelo em uma mensagem curta para o usuário."""
    if isinstance(erro, asyncio.TimeoutError):
        return (f"O assistente não respondeu em {TEMPO_LIMITE_RESPOSTA:.0f} segundos. "
                "Envie a mensagem novamente; se continuar, troque CLINICA_MODEL no .env.")
    api = _erro_da_api(erro)
    if api is None:
        return f"Não consegui processar agora ({type(erro).__name__}: {erro}). Tente novamente."
    codigo = api.code
    if codigo in (500, 502, 503, 504):
        alternativa = "outro modelo" if config.MODEL == "gemini-2.5-flash" else "ex.: gemini-2.5-flash"
        return (f"O modelo '{config.MODEL}' está sobrecarregado no momento (erro {codigo}). "
                "Aguarde alguns segundos e envie a mensagem novamente. Se persistir, "
                f"troque CLINICA_MODEL no .env ({alternativa}).")
    if codigo == 429:
        return ("Limite de uso da API atingido (erro 429). Aguarde um pouco ou verifique a "
                "cota da sua chave no Google AI Studio.")
    if codigo in (401, 403):
        return (f"A chave da API foi recusada (erro {codigo}). Confira GOOGLE_API_KEY no .env.")
    if codigo == 404:
        return (f"O modelo '{config.MODEL}' não foi encontrado (erro 404). "
                "Confira CLINICA_MODEL no .env.")
    return f"Erro da API do modelo (código {codigo}): {api.message or api}. Tente novamente."


class _SemTracebackDeErroDaApi(logging.Filter):
    """Oculta os logs internos do ADK sobre erros da API que o CLI já trata e explica."""

    def filter(self, record: logging.LogRecord) -> bool:
        if record.exc_info and record.exc_info[1] is not None:
            return _erro_da_api(record.exc_info[1]) is None
        return True


def _tem_credencial() -> bool:
    # GOOGLE_GENAI_USE_ENTERPRISE substitui o antigo GOOGLE_GENAI_USE_VERTEXAI (ainda aceito).
    modo_enterprise = os.getenv("GOOGLE_GENAI_USE_ENTERPRISE",
                                os.getenv("GOOGLE_GENAI_USE_VERTEXAI", ""))
    if modo_enterprise.upper() in ("TRUE", "1"):
        return True
    return bool(os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY"))


async def conversar(debug: bool = False) -> None:
    sessoes = InMemorySessionService()
    runner = Runner(agent=root_agent, app_name=config.APP_NAME, session_service=sessoes)
    sessao = await sessoes.create_session(app_name=config.APP_NAME, user_id=USER_ID,
                                          session_id=str(uuid.uuid4()))

    print("=" * 64)
    print(" Clínica Saúde Integrada — Recepcionista Virtual")
    print(" Digite sua mensagem. Comandos: /estado  /ajuda  sair")
    print(" Em emergência, ligue 192 (SAMU).")
    print("=" * 64)

    while True:
        try:
            texto = input("\nVocê: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nAté logo!")
            break
        if not texto:
            continue
        if texto.lower() in ("sair", "exit", "quit"):
            print("Atendimento encerrado. Cuide-se!")
            break
        if texto == "/ajuda":
            print("Ex.: 'Oi, sou a Ana, tenho Unimed e estou com manchas na pele'")
            print("     'quero marcar para quinta de manhã'  |  'cancelar o protocolo CSI-XXXXXX'")
            continue
        if texto == "/estado":
            atual = await sessoes.get_session(app_name=config.APP_NAME, user_id=USER_ID,
                                              session_id=sessao.id)
            print(json.dumps(atual.state, ensure_ascii=False, indent=2))
            continue

        mensagem = types.Content(role="user", parts=[types.Part(text=texto)])

        async def processar() -> None:
            async for evento in runner.run_async(user_id=USER_ID, session_id=sessao.id,
                                                 new_message=mensagem):
                if not evento.content or not evento.content.parts:
                    continue
                for parte in evento.content.parts:
                    if parte.text and evento.author != "user":
                        rotulo = ROTULOS.get(evento.author, evento.author)
                        print(f"\n[{rotulo}] {parte.text.strip()}")
                    elif debug and parte.function_call:
                        fc = parte.function_call
                        print(f"   ⚙ {evento.author} → {fc.name}({json.dumps(fc.args, ensure_ascii=False)})")
                    elif debug and parte.function_response:
                        fr = parte.function_response
                        print(f"   ↳ {fr.name}: {json.dumps(fr.response, ensure_ascii=False)[:300]}")

        try:
            await asyncio.wait_for(processar(), timeout=TEMPO_LIMITE_RESPOSTA)
        except Exception as erro:  # erro de rede/credencial/sobrecarga não deve derrubar o CLI
            print(f"\n[Sistema] {mensagem_de_erro(erro)}")


def main() -> None:
    debug = "--debug" in sys.argv
    # Logs internos do ADK só aparecem no modo --debug (o CLI já mostra erros amigáveis).
    logging.basicConfig(level=logging.WARNING if debug else logging.CRITICAL)
    for nome in ("google_adk", "google.adk", "google_genai", "httpx"):
        logging.getLogger(nome).setLevel(logging.WARNING if debug else logging.CRITICAL)
    for handler in logging.getLogger().handlers:
        handler.addFilter(_SemTracebackDeErroDaApi())
    if "--reset" in sys.argv:
        agenda_db.resetar_agenda()
        print("Agenda recriada.")
    if not _tem_credencial():
        print("ERRO: defina GOOGLE_API_KEY no arquivo .env (veja .env.example).")
        sys.exit(1)
    asyncio.run(conversar(debug=debug))


if __name__ == "__main__":
    main()
