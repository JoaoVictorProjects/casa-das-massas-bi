from datetime import date, timedelta

from pipeline import indicadores


def painel(banco, inicio, fim, canal=None):
    resumo = indicadores(banco, inicio, fim, canal)
    periodo = (inicio, fim, canal, canal)
    identificados, novos, recorrentes = banco.execute(
        """WITH historico AS (
               SELECT canal, cliente_id, MIN(confirmado_em) AS primeira_compra
               FROM vendas_confirmadas
               WHERE cliente_id IS NOT NULL
               GROUP BY canal, cliente_id
           ), ativos AS (
               SELECT v.canal, v.cliente_id, h.primeira_compra, COUNT(*) AS pedidos
               FROM vendas_confirmadas v
               JOIN historico h ON h.canal = v.canal AND h.cliente_id = v.cliente_id
               WHERE v.confirmado_em BETWEEN ? AND ? AND (? IS NULL OR v.canal = ?)
               GROUP BY v.canal, v.cliente_id, h.primeira_compra
           )
           SELECT COALESCE(SUM(pedidos), 0),
                  COUNT(CASE WHEN primeira_compra >= ? THEN 1 END),
                  COUNT(CASE WHEN primeira_compra < ? THEN 1 END)
           FROM ativos""",
        (*periodo, inicio, inicio),
    ).fetchone()
    produtos = banco.execute(
        """SELECT i.produto, SUM(i.quantidade), SUM(i.quantidade * i.preco_unitario_centavos)
           FROM vendas_confirmadas v
           JOIN itens_pedido i ON i.canal = v.canal AND i.pedido_id = v.id
           WHERE v.confirmado_em BETWEEN ? AND ? AND (? IS NULL OR v.canal = ?)
           GROUP BY i.produto ORDER BY 3 DESC, 1""",
        periodo,
    ).fetchall()
    canais = banco.execute(
        """SELECT canal, COUNT(*), SUM(bruto_centavos)
           FROM vendas_confirmadas
           WHERE confirmado_em BETWEEN ? AND ? AND (? IS NULL OR canal = ?)
           GROUP BY canal ORDER BY 3 DESC, 1""",
        periodo,
    ).fetchall()
    motivos = banco.execute(
        """SELECT motivo, COUNT(*), SUM(valor_centavos)
           FROM estornos WHERE data BETWEEN ? AND ? AND (? IS NULL OR canal = ?)
           GROUP BY motivo ORDER BY 3 DESC, 1""",
        periodo,
    ).fetchall()
    inicio_30d = (date.fromisoformat(fim) - timedelta(days=29)).isoformat()
    estornos_30d, valor_30d = banco.execute(
        """SELECT COUNT(*), COALESCE(SUM(valor_centavos), 0)
           FROM estornos WHERE data BETWEEN ? AND ? AND (? IS NULL OR canal = ?)""",
        (inicio_30d, fim, canal, canal),
    ).fetchone()
    pedidos = resumo["pedidos_confirmados"]
    return {
        **resumo,
        "clientes": novos + recorrentes,
        "novos": novos,
        "recorrentes": recorrentes,
        "cobertura": identificados / pedidos if pedidos else None,
        "ticket": resumo["receita_bruta_centavos"] / pedidos if pedidos else None,
        "estornos_30d": estornos_30d,
        "valor_30d": valor_30d,
        "produtos": produtos,
        "canais": canais,
        "motivos": motivos,
    }


def referencia(banco):
    inicio, fim = banco.execute(
        """SELECT MIN(data), MAX(data) FROM (
               SELECT confirmado_em AS data FROM vendas_confirmadas
               UNION ALL SELECT data FROM estornos
           )"""
    ).fetchone()
    canais = banco.execute("SELECT DISTINCT canal FROM pedidos ORDER BY canal").fetchall()
    ultima_carga = banco.execute("SELECT MAX(carregado_em) FROM cargas").fetchone()[0]
    return inicio, fim, [canal for canal, in canais], ultima_carga
