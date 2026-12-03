import argparse
from contextlib import closing
from datetime import date
from pathlib import Path
import sqlite3
import tkinter as tk
from tkinter import ttk

from metricas import painel, referencia


FUNDO = "#f5f2eb"
TEXTO = "#282820"
DESTAQUE = "#934527"


def moeda(centavos):
    if centavos is None:
        return "—"
    valor = f"{abs(centavos) / 100:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    sinal = "−" if centavos < 0 else ""
    return f"{sinal}R$ {valor}"


def percentual(proporcao):
    return "—" if proporcao is None else f"{proporcao:.1%}".replace(".", ",")


class Dashboard:
    def __init__(self, janela, arquivo):
        self.janela = janela
        self.arquivo = arquivo
        self.inicio = tk.StringVar()
        self.fim = tk.StringVar()
        self.canal = tk.StringVar(value="Todos")
        self.status = tk.StringVar()
        self.cartoes = []
        self.periodo_completo = True

        janela.title("Casa das Massas | Painel gerencial")
        janela.geometry("1080x760")
        janela.minsize(850, 690)
        janela.configure(background=FUNDO)
        estilo = ttk.Style(janela)
        estilo.configure("TFrame", background=FUNDO)
        estilo.configure("TLabel", background=FUNDO, foreground=TEXTO)

        corpo = ttk.Frame(janela, padding=(24, 20))
        corpo.pack(fill="both", expand=True)
        ttk.Label(corpo, text="Casa das Massas", foreground=DESTAQUE,
                  font=("Georgia", 30, "bold")).pack(anchor="w")

        filtros = ttk.Frame(corpo, padding=(0, 14))
        filtros.pack(fill="x")
        for texto, variavel in (("De (AAAA-MM-DD)", self.inicio), ("Até (AAAA-MM-DD)", self.fim)):
            ttk.Label(filtros, text=texto).pack(side="left", padx=(0, 6))
            entrada = ttk.Entry(filtros, textvariable=variavel, width=12)
            entrada.pack(side="left", padx=(0, 14))
            entrada.bind("<Return>", lambda _evento: self.atualizar())
            variavel.trace_add("write", self.editar_periodo)
        ttk.Label(filtros, text="Canal").pack(side="left", padx=(0, 6))
        self.seletor = ttk.Combobox(filtros, state="readonly", textvariable=self.canal, width=15)
        self.seletor.pack(side="left", padx=(0, 14))
        self.seletor.bind("<<ComboboxSelected>>", lambda _evento: self.atualizar())
        ttk.Button(filtros, text="Atualizar", command=self.atualizar).pack(side="left")
        ttk.Button(filtros, text="Todo o histórico", command=self.historico).pack(side="left", padx=6)

        grade = ttk.Frame(corpo)
        grade.pack(fill="x", pady=(0, 14))
        grupos = (
            ("Receita", ("Bruta", "Descontos da loja", "Após descontos e estornos")),
            ("Vendas", ("Pedidos confirmados", "Ticket médio bruto")),
            ("Clientes por canal", ("Identificados no período", "Novos", "Recorrentes", "Cobertura dos pedidos")),
            ("Estornos", ("Eventos", "Pedidos afetados", "Total devolvido", "Janela de 30 dias")),
        )
        for coluna, (titulo, rotulos) in enumerate(grupos):
            grade.columnconfigure(coluna, weight=1, uniform="cartoes")
            cartao = tk.Frame(grade, bg="#fffdf8", padx=14, pady=10)
            cartao.grid(row=0, column=coluna, sticky="nsew", padx=(0, 8))
            tk.Label(cartao, text=titulo, bg="#fffdf8", fg=DESTAQUE,
                     font=("Georgia", 15, "bold")).pack(anchor="w")
            valores = []
            for rotulo in rotulos:
                tk.Label(cartao, text=rotulo, bg="#fffdf8", fg=TEXTO).pack(anchor="w", pady=(5, 0))
                valor = tk.StringVar(value="—")
                tk.Label(cartao, textvariable=valor, bg="#fffdf8", fg=TEXTO,
                         font=("Segoe UI", 13, "bold")).pack(anchor="w")
                valores.append(valor)
            self.cartoes.append(valores)

        abas = ttk.Notebook(corpo)
        abas.pack(fill="both", expand=True)
        self.tabelas = []
        for titulo, colunas in (
            ("Produtos", ("Produto", "Unidades", "Receita bruta")),
            ("Canais", ("Canal", "Pedidos", "Receita bruta")),
            ("Motivos de estorno", ("Motivo", "Eventos", "Valor devolvido")),
        ):
            aba = ttk.Frame(abas)
            abas.add(aba, text=titulo)
            tabela = ttk.Treeview(aba, columns=colunas, show="headings", height=5)
            barra = ttk.Scrollbar(aba, orient="vertical", command=tabela.yview)
            tabela.configure(yscrollcommand=barra.set)
            barra.pack(side="right", fill="y")
            tabela.pack(side="left", fill="both", expand=True)
            for indice, coluna in enumerate(colunas):
                tabela.heading(coluna, text=coluna)
                tabela.column(coluna, width=240 if indice == 0 else 135,
                              anchor="w" if indice == 0 else "e")
            self.tabelas.append(tabela)

        rodape = ttk.Label(corpo, textvariable=self.status, wraplength=790)
        rodape.pack(anchor="w", pady=(10, 0))
        self.historico()
        janela.after(30_000, self.atualizacao_periodica)

    def historico(self):
        self.periodo_completo = True
        self.atualizar()

    def editar_periodo(self, *_args):
        self.periodo_completo = False

    def atualizacao_periodica(self):
        self.atualizar()
        self.janela.after(30_000, self.atualizacao_periodica)

    def atualizar(self):
        try:
            with closing(sqlite3.connect(self.arquivo.as_uri() + "?mode=ro", uri=True)) as banco:
                banco.execute("BEGIN")
                menor, maior, canais, carga = referencia(banco)
                self.seletor["values"] = ("Todos", *canais)
                hoje = date.today().isoformat()
                if self.periodo_completo:
                    self.inicio.set(menor or hoje)
                    self.fim.set(maior or hoje)
                    self.periodo_completo = True
                canal = self.canal.get()
                dados = painel(banco, self.inicio.get(), self.fim.get(), None if canal == "Todos" else canal)
        except ValueError:
            self.status.set("Informe um período válido no formato AAAA-MM-DD, com início até o fim.")
            return
        except sqlite3.Error as erro:
            self.status.set(f"Painel indisponível. Execute a primeira carga. Detalhe: {erro}")
            return

        valores = (
            (moeda(dados["receita_bruta_centavos"]), moeda(dados["descontos_centavos"]),
             moeda(dados["receita_apos_descontos_e_estornos_centavos"])),
            (dados["pedidos_confirmados"], moeda(dados["ticket"])),
            (dados["clientes"], dados["novos"], dados["recorrentes"], percentual(dados["cobertura"])),
            (dados["eventos_de_estorno"], dados["pedidos_com_devolucao_no_periodo"],
             moeda(dados["valor_estornado_centavos"]), f'{dados["estornos_30d"]} · {moeda(dados["valor_30d"])}'),
        )
        for cartao, grupo in zip(self.cartoes, valores):
            for campo, valor in zip(cartao, grupo):
                campo.set(valor)
        for tabela, chave in zip(self.tabelas, ("produtos", "canais", "motivos")):
            tabela.delete(*tabela.get_children())
            for rotulo, quantidade, valor in dados[chave]:
                tabela.insert("", "end", values=(rotulo, quantidade, moeda(valor)))
        horario = f"{carga} UTC" if carga else "sem carga"
        self.status.set(f"Última carga registrada {horario}  ·  Data mais recente na base {maior or '—'}")


def main():
    parser = argparse.ArgumentParser(description="Painel gerencial da Casa das Massas")
    parser.add_argument("--banco", type=Path, default=Path(__file__).with_name("casa.sqlite3"))
    args = parser.parse_args()
    janela = tk.Tk()
    Dashboard(janela, args.banco.resolve())
    janela.mainloop()


if __name__ == "__main__":
    main()
