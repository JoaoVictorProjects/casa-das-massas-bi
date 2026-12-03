import argparse
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import unicodedata
from uuid import uuid4


PASTA = Path(__file__).parent
AJUDA = "Posso mostrar o cardápio, preços, horários e bairros atendidos. Digite atendente para pedir ajuda humana."


def normalizar(texto):
    texto = unicodedata.normalize("NFKD", texto.casefold())
    return " ".join(re.findall(r"[a-z0-9]+", texto.encode("ascii", "ignore").decode("ascii")))


def listar(itens):
    linhas = []
    categoria = None
    for item in itens:
        if item["categoria"] != categoria:
            categoria = item["categoria"]
            linhas.append(categoria)
        reais, centavos = divmod(item["preco_centavos"], 100)
        linhas.append(f'{item["codigo"]} · {item["nome"]} · R$ {reais},{centavos:02}')
    return "\n".join(linhas)


def responder(pergunta, catalogo, atendimento):
    consulta = normalizar(pergunta)
    palavras = set(consulta.split())
    if palavras & {"atendente", "humano"}:
        return "", "Solicitação de atendente"
    if palavras & {"estorno", "reembolso", "cancelar", "cancelamento",
                   "atrasado", "atrasou", "rastreamento"} or any(
        trecho in consulta for trecho in ("meu pedido", "minha entrega", "pedido errado", "status do pedido")
    ):
        return "", "Acompanhamento de pedido"
    if palavras & {"frete", "taxa", "cep", "prazo", "demora"}:
        return ("O frete e o prazo dependem do endereço e do canal de compra. "
                "Confira no fechamento do pedido. Se precisar de ajuda, digite atendente."), None
    if palavras & {"horario", "horarios", "horas", "aberto", "aberta", "abrem", "funciona", "fecha"}:
        return atendimento["horario"], None
    if palavras & {"entrega", "entregam", "entregas", "bairros", "bairro", "regiao", "delivery"}:
        bairros = ", ".join(atendimento["bairros"])
        return (f"Atendemos em {atendimento['cidade']}, nos bairros {bairros}. "
                "Consulte a disponibilidade para seu endereço no canal de compra."), None
    especificos = [
        item for item in catalogo
        if item["codigo"].lower() in palavras or normalizar(item["nome"]) in consulta
    ]
    if especificos:
        return listar(especificos), None
    if palavras & {"cardapio", "menu"}:
        return listar(catalogo), None
    termos = palavras - {"a", "as", "com", "da", "de", "e", "em", "o", "os", "por"}
    opcoes = [
        item for item in catalogo
        if termos & set(normalizar(item["nome"] + " " + item["categoria"]).split())
    ]
    return (listar(opcoes) if opcoes else AJUDA), None


class Atendimento:
    def __init__(self, arquivo):
        self.arquivo = arquivo
        self.catalogo = json.loads((PASTA / "dados/cardapio.json").read_text(encoding="utf-8"))
        self.informacoes = json.loads((PASTA / "dados/atendimento.json").read_text(encoding="utf-8"))

    def abrir_fila(self):
        banco = sqlite3.connect(self.arquivo)
        banco.execute(
            """CREATE TABLE IF NOT EXISTS encaminhamentos (
                   protocolo TEXT PRIMARY KEY,
                   assunto TEXT NOT NULL,
                   criado_em_utc TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
               )"""
        )
        return banco

    def perguntar(self, pergunta):
        resposta, assunto = responder(pergunta, self.catalogo, self.informacoes)
        if assunto is None:
            return resposta
        with closing(self.abrir_fila()) as banco, banco:
            protocolo = self.registrar(banco, assunto)
        return (f"Registrei a solicitação para atendimento humano. Seu protocolo é {protocolo}. "
                "Informe esse código no canal em que fez o pedido.")

    def registrar(self, banco, assunto):
        protocolo = f"CM-{uuid4().hex[:10].upper()}"
        banco.execute(
            "INSERT INTO encaminhamentos (protocolo, assunto) VALUES (?, ?)", (protocolo, assunto)
        )
        return protocolo

    def fila(self):
        with closing(self.abrir_fila()) as banco:
            return banco.execute(
                "SELECT protocolo, assunto, criado_em_utc FROM encaminhamentos ORDER BY criado_em_utc, protocolo"
            ).fetchall()


def abrir_janela(atendimento):
    import tkinter as tk
    from tkinter import ttk
    from tkinter.scrolledtext import ScrolledText

    janela = tk.Tk()
    janela.title("Casa das Massas | Atendimento")
    janela.geometry("610x580")
    janela.minsize(480, 410)
    janela.configure(bg="#f5f2eb")
    ttk.Style(janela).configure("Chat.TFrame", background="#f5f2eb")
    corpo = ttk.Frame(janela, style="Chat.TFrame", padding=18)
    corpo.pack(fill="both", expand=True)
    tk.Label(corpo, text="Casa das Massas", bg="#f5f2eb", fg="#934527",
             font=("Georgia", 24, "bold")).pack(anchor="w", pady=(0, 12))
    conversa = ScrolledText(corpo, height=1, wrap="word", relief="flat", padx=12, pady=10,
                            font=("Segoe UI", 11), bg="#fffdf8", fg="#282820")
    conversa.tag_configure("cliente", foreground="#934527", font=("Segoe UI", 11, "bold"))
    conversa.tag_configure("casa", foreground="#282820")
    atalhos = ttk.Frame(corpo, style="Chat.TFrame")
    controles = ttk.Frame(corpo, style="Chat.TFrame")
    controles.pack(side="bottom", fill="x")
    atalhos.pack(side="bottom", fill="x", pady=9)
    conversa.pack(fill="both", expand=True)
    entrada = ttk.Entry(controles)
    entrada.pack(side="left", fill="x", expand=True, padx=(0, 8))

    def mostrar(mensagem, tag):
        conversa.configure(state="normal")
        conversa.insert("end", mensagem + "\n\n", tag)
        conversa.configure(state="disabled")
        conversa.see("end")

    def enviar(pergunta):
        if not pergunta.strip():
            return
        entrada.delete(0, "end")
        mostrar("Você · " + pergunta, "cliente")
        try:
            resposta = atendimento.perguntar(pergunta)
        except sqlite3.Error:
            resposta = "O atendimento humano está indisponível nesta janela. Procure o canal do seu pedido."
        mostrar(resposta, "casa")
        entrada.focus_set()

    for opcao in ("Cardápio", "Horários", "Bairros atendidos", "Atendente"):
        ttk.Button(atalhos, text=opcao, command=lambda texto=opcao: enviar(texto)).pack(side="left", padx=(0, 5))
    ttk.Button(controles, text="Enviar", command=lambda: enviar(entrada.get())).pack(side="right")
    entrada.bind("<Return>", lambda _evento: enviar(entrada.get()))
    mostrar(AJUDA, "casa")
    entrada.focus_set()
    janela.mainloop()


def main():
    parser = argparse.ArgumentParser(description="Atendimento da Casa das Massas")
    modo = parser.add_mutually_exclusive_group()
    modo.add_argument("--janela", action="store_true", help="Abre o chat em uma janela")
    modo.add_argument("--fila", action="store_true", help="Lista os encaminhamentos registrados")
    parser.add_argument("--banco", type=Path, default=PASTA / "atendimento.sqlite3")
    args = parser.parse_args()
    atendimento = Atendimento(args.banco)
    if args.janela:
        abrir_janela(atendimento)
        return
    if args.fila:
        for protocolo, assunto, horario in atendimento.fila():
            print(f"{protocolo} · {assunto} · {horario} UTC")
        return
    print(AJUDA + " Digite sair para encerrar.")
    while True:
        try:
            pergunta = input("> ")
        except (EOFError, KeyboardInterrupt):
            break
        if normalizar(pergunta) == "sair":
            break
        print(atendimento.perguntar(pergunta))


if __name__ == "__main__":
    main()
