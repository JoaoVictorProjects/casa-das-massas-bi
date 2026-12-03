PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS clientes (
    canal TEXT NOT NULL,
    id TEXT NOT NULL,
    PRIMARY KEY (canal, id)
);

CREATE TABLE IF NOT EXISTS pedidos (
    canal TEXT NOT NULL,
    id TEXT NOT NULL,
    cliente_id TEXT,
    status TEXT NOT NULL CHECK (status IN ('confirmado', 'cancelado')),
    confirmado_em TEXT NOT NULL,
    atualizado_em TEXT NOT NULL,
    desconto_centavos INTEGER NOT NULL CHECK (desconto_centavos >= 0),
    PRIMARY KEY (canal, id),
    FOREIGN KEY (canal, cliente_id) REFERENCES clientes (canal, id)
);

CREATE TABLE IF NOT EXISTS itens_pedido (
    canal TEXT NOT NULL,
    pedido_id TEXT NOT NULL,
    id TEXT NOT NULL,
    produto TEXT NOT NULL,
    quantidade INTEGER NOT NULL CHECK (quantidade > 0),
    preco_unitario_centavos INTEGER NOT NULL CHECK (preco_unitario_centavos >= 0),
    PRIMARY KEY (canal, pedido_id, id),
    FOREIGN KEY (canal, pedido_id) REFERENCES pedidos (canal, id)
);

CREATE TABLE IF NOT EXISTS estornos (
    canal TEXT NOT NULL,
    id TEXT NOT NULL,
    pedido_id TEXT NOT NULL,
    data TEXT NOT NULL,
    valor_centavos INTEGER NOT NULL CHECK (valor_centavos > 0),
    motivo TEXT NOT NULL,
    PRIMARY KEY (canal, id),
    FOREIGN KEY (canal, pedido_id) REFERENCES pedidos (canal, id)
);

CREATE TABLE IF NOT EXISTS cargas (
    hash TEXT PRIMARY KEY,
    arquivo TEXT NOT NULL,
    carregado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE VIEW IF NOT EXISTS vendas_confirmadas AS
SELECT p.canal, p.id, p.cliente_id, p.confirmado_em, p.desconto_centavos,
       SUM(i.quantidade * i.preco_unitario_centavos) AS bruto_centavos
FROM pedidos p
JOIN itens_pedido i ON i.canal = p.canal AND i.pedido_id = p.id
WHERE p.status = 'confirmado'
GROUP BY p.canal, p.id;
