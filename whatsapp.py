import argparse
from contextlib import closing
import hashlib
import hmac
import json
import logging
import os
from pathlib import Path
import re
import sqlite3
from urllib.error import URLError
from urllib.parse import parse_qs
from urllib.request import Request, urlopen
from wsgiref.simple_server import WSGIRequestHandler, make_server

from chatbot import Atendimento, responder


PASTA = Path(__file__).parent
LIMITE_WEBHOOK = 1024 * 1024


def enviar_texto(versao, numero_id, token, contato, texto):
    payload = {"messaging_product": "whatsapp", "to": contato, "type": "text",
               "text": {"body": texto}}
    requisicao = Request(
        f"https://graph.facebook.com/{versao}/{numero_id}/messages",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(requisicao, timeout=8) as resposta:
        resultado = json.load(resposta)
    if not resultado.get("messages"):
        raise ValueError("A API não confirmou o envio.")


class WhatsApp:
    def __init__(self, atendimento, segredo, verificacao, numero_id, enviar):
        self.atendimento = atendimento
        self.segredo = segredo.encode("utf-8")
        self.verificacao = verificacao.encode("utf-8")
        self.numero_id = numero_id
        self.enviar = enviar
        with closing(self.atendimento.abrir_fila()) as banco:
            banco.execute(
                """CREATE TABLE IF NOT EXISTS mensagens_whatsapp (
                       id TEXT PRIMARY KEY,
                       protocolo TEXT,
                       contato TEXT
                   )"""
            )

    def processar(self, mensagem):
        id_mensagem = mensagem["id"]
        contato = mensagem["from"]
        if mensagem.get("type") == "text":
            texto, assunto = responder(
                mensagem["text"]["body"], self.atendimento.catalogo, self.atendimento.informacoes
            )
        else:
            texto, assunto = "Para consultar o cardápio ou falar com um atendente, envie uma mensagem de texto.", None
        with closing(self.atendimento.abrir_fila()) as banco, banco:
            banco.execute("BEGIN IMMEDIATE")
            if banco.execute("SELECT 1 FROM mensagens_whatsapp WHERE id = ?", (id_mensagem,)).fetchone():
                return
            protocolo = None
            if assunto:
                protocolo = self.atendimento.registrar(banco, assunto)
                texto = f"Registrei sua solicitação para atendimento humano. Seu protocolo é {protocolo}."
            banco.execute("INSERT INTO mensagens_whatsapp VALUES (?, ?, ?)",
                          (id_mensagem, protocolo, contato if protocolo else None))
            self.enviar(contato, texto)

    def receber(self, evento):
        if evento.get("object") != "whatsapp_business_account":
            return
        for entrada in evento.get("entry", []):
            for alteracao in entrada.get("changes", []):
                valor = alteracao.get("value", {})
                if alteracao.get("field") != "messages":
                    continue
                if valor.get("metadata", {}).get("phone_number_id") != self.numero_id:
                    continue
                for mensagem in valor.get("messages", []):
                    self.processar(mensagem)

    def __call__(self, ambiente, iniciar):
        status, corpo = self.atender(ambiente)
        iniciar(status, [("Content-Type", "text/plain; charset=utf-8"), ("Content-Length", str(len(corpo)))])
        return [corpo]

    def atender(self, ambiente):
        if ambiente["PATH_INFO"] != "/webhook":
            return "404 Not Found", b""
        metodo = ambiente["REQUEST_METHOD"]
        if metodo == "GET":
            consulta = parse_qs(ambiente.get("QUERY_STRING", ""))
            token = consulta.get("hub.verify_token", [""])[0].encode("utf-8")
            desafio = consulta.get("hub.challenge", [""])[0]
            if consulta.get("hub.mode") == ["subscribe"] and desafio and hmac.compare_digest(token, self.verificacao):
                return "200 OK", desafio.encode("utf-8")
            return "403 Forbidden", b""
        if metodo != "POST":
            return "405 Method Not Allowed", b""
        try:
            tamanho = int(ambiente.get("CONTENT_LENGTH") or "0")
        except ValueError:
            return "400 Bad Request", b""
        if tamanho < 1 or tamanho > LIMITE_WEBHOOK:
            return "413 Payload Too Large", b""
        corpo = ambiente["wsgi.input"].read(tamanho)
        assinatura = "sha256=" + hmac.new(self.segredo, corpo, hashlib.sha256).hexdigest()
        recebida = ambiente.get("HTTP_X_HUB_SIGNATURE_256", "")
        if not hmac.compare_digest(assinatura.encode(), recebida.encode()):
            return "403 Forbidden", b""
        try:
            evento = json.loads(corpo)
            self.receber(evento)
        except (KeyError, TypeError, AttributeError, json.JSONDecodeError, UnicodeDecodeError):
            return "400 Bad Request", b""
        except (URLError, TimeoutError, ValueError, sqlite3.Error) as erro:
            logging.warning("Falha ao processar webhook: %s", type(erro).__name__)
            return "503 Service Unavailable", b""
        return "200 OK", b""


def criar_aplicacao():
    nomes = ("WHATSAPP_APP_SECRET", "WHATSAPP_VERIFY_TOKEN", "WHATSAPP_PHONE_NUMBER_ID",
             "WHATSAPP_ACCESS_TOKEN", "WHATSAPP_GRAPH_VERSION")
    ausentes = [nome for nome in nomes if not os.environ.get(nome)]
    if ausentes:
        raise RuntimeError("Configure as variáveis: " + ", ".join(ausentes))
    segredo, verificacao, numero, token, versao = (os.environ[nome] for nome in nomes)
    if not re.fullmatch(r"v\d+\.\d+", versao) or not re.fullmatch(r"[0-9]+", numero):
        raise RuntimeError("Versão da Graph API ou ID do número em formato inválido.")
    banco = Path(os.environ.get("WHATSAPP_DB", PASTA / "atendimento.sqlite3"))
    return WhatsApp(Atendimento(banco), segredo, verificacao, numero,
                    lambda contato, texto: enviar_texto(versao, numero, token, contato, texto))


class HandlerLocal(WSGIRequestHandler):
    def log_request(self, code="-", size="-"):
        logging.info("%s %s", self.command, code)


def main():
    parser = argparse.ArgumentParser(description="Webhook do atendimento por WhatsApp")
    parser.add_argument("--porta", type=int, default=8080)
    parser.add_argument("--fila", action="store_true", help="Consulta protocolos recebidos por WhatsApp")
    args = parser.parse_args()
    if args.fila:
        banco = Path(os.environ.get("WHATSAPP_DB", PASTA / "atendimento.sqlite3"))
        with closing(sqlite3.connect(banco.resolve().as_uri() + "?mode=ro", uri=True)) as conexao:
            for registro in conexao.execute(
                """SELECT e.protocolo, e.assunto, e.criado_em_utc, m.contato
                   FROM mensagens_whatsapp m JOIN encaminhamentos e ON e.protocolo = m.protocolo
                   ORDER BY e.criado_em_utc DESC"""
            ):
                print(" · ".join(registro))
        return
    with make_server("127.0.0.1", args.porta, criar_aplicacao(), handler_class=HandlerLocal) as servidor:
        servidor.serve_forever()


if __name__ == "__main__":
    main()
