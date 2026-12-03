import argparse
from contextlib import closing
from datetime import date, timedelta
import json
from pathlib import Path
import sqlite3
import tempfile


CONSULTAS = {
    "Pedidos": """
        SELECT v.confirmado_em AS Data, v.canal AS Canal,
               json_array(v.canal, v.id) AS Pedido,
               CASE WHEN v.cliente_id IS NOT NULL THEN json_array(v.canal, v.cliente_id) END AS Cliente,
               (SELECT MIN(h.confirmado_em) FROM vendas_confirmadas h
                WHERE h.canal = v.canal AND h.cliente_id = v.cliente_id) AS PrimeiraCompra,
               v.bruto_centavos AS Bruto, v.desconto_centavos AS Desconto
        FROM vendas_confirmadas v ORDER BY Data, Canal, Pedido
    """,
    "Itens": """
        SELECT v.confirmado_em AS Data, v.canal AS Canal, i.produto AS Produto,
               i.quantidade AS Quantidade, i.quantidade * i.preco_unitario_centavos AS Bruto
        FROM vendas_confirmadas v
        JOIN itens_pedido i ON i.canal = v.canal AND i.pedido_id = v.id
        ORDER BY Data, Canal, v.id, i.id
    """,
    "Estornos": """
        SELECT data AS Data, canal AS Canal, json_array(canal, pedido_id) AS Pedido,
               motivo AS Motivo, valor_centavos AS Valor FROM estornos ORDER BY Data, Canal, id
    """,
    "Carga": """
        SELECT MAX(carregado_em) AS AtualizadoEmUTC FROM cargas
    """,
}


def extrair(arquivo):
    with closing(sqlite3.connect(arquivo.resolve().as_uri() + "?mode=ro", uri=True)) as banco:
        banco.row_factory = sqlite3.Row
        banco.execute("BEGIN")
        dados = {nome: [dict(linha) for linha in banco.execute(sql)] for nome, sql in CONSULTAS.items()}
    eventos = dados["Pedidos"] + dados["Estornos"]
    dias = [date.fromisoformat(linha["Data"]) for linha in eventos]
    dados["Calendario"] = []
    if dias:
        inicio = min(dias)
        dados["Calendario"] = [
            {"Data": (inicio + timedelta(days=dia)).isoformat()}
            for dia in range((max(dias) - inicio).days + 1)
        ]
    dados["Canais"] = [{"Canal": canal} for canal in sorted({linha["Canal"] for linha in eventos})]
    return dados


def publicar(arquivo, destino, *, permissoes=None):
    conteudo = json.dumps(extrair(arquivo), ensure_ascii=False, separators=(",", ":"))
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporario = None
    try:
        with tempfile.NamedTemporaryFile(dir=destino.parent, delete=False, mode="w", encoding="utf-8") as saida:
            temporario = Path(saida.name)
            saida.write(conteudo)
        if permissoes is not None:
            temporario.chmod(permissoes)
        temporario.replace(destino)
    finally:
        if temporario is not None:
            temporario.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Publica uma fotografia consistente do SQLite para o Power BI")
    parser.add_argument("--banco", type=Path, required=True)
    parser.add_argument("--destino", type=Path, required=True)
    args = parser.parse_args()
    publicar(args.banco, args.destino)
