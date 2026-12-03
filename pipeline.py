import argparse
from datetime import date, datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3


def data_iso(valor):
    if date.fromisoformat(valor).isoformat() != valor:
        raise ValueError("Data deve seguir AAAA-MM-DD")
    return valor


def centavos(valor, minimo=0):
    if type(valor) is not int or valor < minimo:
        raise ValueError(f"Esperado inteiro maior ou igual a {minimo}: {valor!r}")
    return valor


def carregar_pedido(banco, pedido):
    canal, codigo = pedido["canal"], pedido["id"]
    cliente = pedido["cliente_id"]
    versao = datetime.fromisoformat(pedido["atualizado_em"])
    if versao.tzinfo is None:
        raise ValueError("atualizado_em exige fuso horário")
    versao = versao.astimezone(timezone.utc).isoformat(timespec="microseconds")
    existente = banco.execute(
        "SELECT atualizado_em FROM pedidos WHERE canal = ? AND id = ?", (canal, codigo)
    ).fetchone()
    if existente and existente[0] >= versao:
        return

    itens = [
        (canal, codigo, item["id"], item["produto"],
         centavos(item["quantidade"], 1), centavos(item["preco_unitario_centavos"]))
        for item in pedido["itens"]
    ]
    desconto = centavos(pedido["desconto_centavos"])
    if not itens or desconto > sum(item[4] * item[5] for item in itens):
        raise ValueError(f"Pedido {canal}/{codigo} sem itens ou com desconto acima do bruto")

    if cliente is not None:
        banco.execute("INSERT OR IGNORE INTO clientes VALUES (?, ?)", (canal, cliente))
    banco.execute(
        """INSERT INTO pedidos VALUES (?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT (canal, id) DO UPDATE SET
               cliente_id = excluded.cliente_id, status = excluded.status,
               confirmado_em = excluded.confirmado_em, atualizado_em = excluded.atualizado_em,
               desconto_centavos = excluded.desconto_centavos""",
        (canal, codigo, cliente, pedido["status"], data_iso(pedido["confirmado_em"]), versao, desconto),
    )
    banco.execute("DELETE FROM itens_pedido WHERE canal = ? AND pedido_id = ?", (canal, codigo))
    banco.executemany("INSERT INTO itens_pedido VALUES (?, ?, ?, ?, ?, ?)", itens)


def carregar_estorno(banco, estorno):
    registro = (
        estorno["canal"], estorno["id"], estorno["pedido_id"], data_iso(estorno["data"]),
        centavos(estorno["valor_centavos"], 1), estorno["motivo"],
    )
    existente = banco.execute(
        "SELECT * FROM estornos WHERE canal = ? AND id = ?", registro[:2]
    ).fetchone()
    if existente is None:
        banco.execute("INSERT INTO estornos VALUES (?, ?, ?, ?, ?, ?)", registro)
    elif existente != registro:
        raise ValueError(f"Estorno {registro[0]}/{registro[1]} reapareceu com valores diferentes")


def importar(banco, arquivo):
    conteudo = arquivo.read_bytes()
    identificador = hashlib.sha256(conteudo).hexdigest()
    lote = json.loads(conteudo)
    with banco:
        banco.execute("BEGIN IMMEDIATE")
        insercao = banco.execute(
            "INSERT OR IGNORE INTO cargas (hash, arquivo) VALUES (?, ?)",
            (identificador, arquivo.name),
        )
        if insercao.rowcount == 0:
            return False
        for pedido in lote["pedidos"]:
            carregar_pedido(banco, pedido)
        for estorno in lote["estornos"]:
            carregar_estorno(banco, estorno)
    return True


def indicadores(banco, inicio, fim, canal=None):
    periodo = (data_iso(inicio), data_iso(fim), canal, canal)
    if inicio > fim:
        raise ValueError("A data inicial deve ser anterior ou igual à data final")
    pedidos, bruto, descontos = banco.execute(
        """SELECT COUNT(*), COALESCE(SUM(bruto_centavos), 0),
                  COALESCE(SUM(desconto_centavos), 0)
           FROM vendas_confirmadas
           WHERE confirmado_em BETWEEN ? AND ? AND (? IS NULL OR canal = ?)""",
        periodo,
    ).fetchone()
    eventos, devolvido = banco.execute(
        """SELECT COUNT(*), COALESCE(SUM(valor_centavos), 0)
           FROM estornos WHERE data BETWEEN ? AND ? AND (? IS NULL OR canal = ?)""",
        periodo,
    ).fetchone()
    afetados = banco.execute(
        """SELECT COUNT(*) FROM (
               SELECT DISTINCT canal, pedido_id FROM estornos
               WHERE data BETWEEN ? AND ? AND (? IS NULL OR canal = ?)
           )""",
        periodo,
    ).fetchone()[0]
    return {
        "pedidos_confirmados": pedidos,
        "receita_bruta_centavos": bruto,
        "descontos_centavos": descontos,
        "eventos_de_estorno": eventos,
        "pedidos_com_devolucao_no_periodo": afetados,
        "valor_estornado_centavos": devolvido,
        "receita_apos_descontos_e_estornos_centavos": bruto - descontos - devolvido,
    }


def main():
    parser = argparse.ArgumentParser(description="Carga e indicadores da Casa das Massas")
    parser.add_argument("--banco", type=Path, default=Path("casa.sqlite3"))
    comandos = parser.add_subparsers(dest="comando", required=True)
    carga = comandos.add_parser("carregar")
    carga.add_argument("pasta", type=Path)
    resumo = comandos.add_parser("indicadores")
    resumo.add_argument("inicio")
    resumo.add_argument("fim")
    resumo.add_argument("--canal")
    args = parser.parse_args()

    banco = sqlite3.connect(args.banco)
    try:
        banco.executescript(Path(__file__).with_name("esquema.sql").read_text(encoding="utf-8"))
        if args.comando == "carregar":
            arquivos = sorted(args.pasta.glob("*.json"))
            if not arquivos:
                raise ValueError(f"Nenhum arquivo JSON em {args.pasta}")
            for arquivo in arquivos:
                importado = importar(banco, arquivo)
                print(f"{arquivo.name}: {'importado' if importado else 'ja processado'}")
        else:
            print(json.dumps(indicadores(banco, args.inicio, args.fim, args.canal), indent=2))
    except (ValueError, OSError, sqlite3.Error, KeyError, TypeError) as erro:
        parser.exit(1, f"Erro: {erro}\n")
    finally:
        banco.close()


if __name__ == "__main__":
    main()
