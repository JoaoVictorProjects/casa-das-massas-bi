# Casa das Massas · Niterói, RJ

Projeto de BI para uma dark kitchen com orçamento enxuto. Consolida pedidos e estornos do canal direto e do marketplace em SQLite e acompanha vendas, receita, produtos, clientes e devoluções no Power BI.

O repositório usa dados sintéticos. A carga, a conciliação e a recuperação do banco foram validadas em ambiente de teste. O [guia de implantação](implantacao/README.md) descreve a instalação na VM, a configuração do Power BI Service e a ativação do WhatsApp comercial.

## Teste rápido no Power BI

1. Abra `powerbi/Casa das Massas.pbip` no Power BI Desktop. Clique em **Atualizar agora** para carregar novembro de 2026. O parâmetro `CaminhoBase` vem configurado para a base incorporada.
2. Em **Vendas e receita**, confira **90 pedidos**, **R$ 5.904,90** de receita bruta e **R$ 5.645,10** após descontos e estornos.
3. Em **Produtos**, confira **200 unidades**. Selecione **Guaravita** no filtro **Item** para conferir **14 unidades** e **R$ 49,00** de receita bruta.
4. Em **Estornos**, confira **quatro eventos em três pedidos**, que somam **R$ 38,80**.

## Teste do pipeline

Na raiz do repositório, com Python 3.11 ou superior:

```powershell
python operacao.py --entrada dados/novembro-2026 --banco dados/operacional/casa.sqlite3 --exportacao dados/operacional/powerbi/base.json
python pipeline.py --banco dados/operacional/casa.sqlite3 indicadores 2026-11-01 2026-11-30
```

Repita o primeiro comando para conferir que os cinco lotes já processados são reconhecidos e os totais permanecem iguais. Para testar o relatório com a saída gerada, abra **Transformar dados → Editar parâmetros**, informe o caminho absoluto de `dados/operacional/powerbi/base.json` em `CaminhoBase` e atualize o relatório. O cartão **Referência da base** mostra a carga importada pelo modelo.

Execute `python chatbot.py` para testar preços e bairros. A pergunta **Quais bairros vocês atendem?** retorna a área de entrega definida para o cenário em Niterói. **Cadê meu pedido?** gera um protocolo consultável com `python chatbot.py --fila`.

## Como os dados percorrem o projeto

**A automação começa quando os arquivos chegam à pasta de entrada da VM.** A operação disponibiliza as exportações do canal direto e do marketplace até as 10h de Brasília. O serviço diário é responsável por importar os arquivos dessa pasta, atualizar o banco e publicar a fonte do relatório. O projeto usa integração por arquivo e prevê acesso às APIs como extensão.

```text
Canal direto e marketplace
  → Operação deposita os lotes JSON em /srv/casa-das-massas/entrada
  → systemd dispara a importação diária às 10h de Brasília
  → Pipeline valida e grava no SQLite da VM
  → Exportador publica /srv/casa-das-massas/powerbi/base.json
  → Power BI importa a nova versão após a carga
```

1. **Entrega dos arquivos.** O operador deposita os lotes completos no formato do contrato de entrada. Pedidos de qualquer canal podem trazer o ID do cliente quando disponível. O pipeline mantém a identidade por canal e preserva os pedidos sem ID nas métricas de vendas. Os lotes de novembro do portfólio estão agrupados por semana.
2. **Validação e tratamento.** O pipeline confere datas, quantidades, valores em centavos e vínculos. A combinação de canal e ID evita colisões entre origens. O horário de atualização determina qual versão do pedido prevalece. Quando a versão muda, os itens são substituídos pela lista completa do pedido.
3. **Carga e conciliação.** Cada lote tem uma transação e um registro de controle. Um estorno sem pedido correspondente interrompe e reverte aquele lote. Um arquivo já processado é identificado pelo hash. Após uma execução bem-sucedida, o exportador lê um retrato consistente do banco e substitui o JSON de saída.
4. **Modelo e consumo.** O Power Query tipa as tabelas importadas. No modelo, **Pedidos** tem uma linha por pedido confirmado, **Itens** tem uma linha por item do pedido e **Estornos** tem uma linha por evento. **Calendario** e **Canais** filtram essas três tabelas. **Carga** mostra a última importação registrada quando o relatório lê uma exportação do pipeline.

Para conferir a rotina, consulte `systemctl list-timers casa-das-massas.timer` para ver o próximo disparo e `journalctl -u casa-das-massas.service` para ver os arquivos importados, já processados ou rejeitados. Se houver apenas lotes conhecidos, a execução termina sem duplicar registros e o horário da última carga com dados novos pode permanecer igual. Se a pasta estiver vazia ou a carga encontrar um lote inválido, a execução termina com erro e preserva a exportação anterior.

## Contrato de entrada

Cada arquivo JSON, em UTF-8, contém dois arrays obrigatórios, `pedidos` e `estornos`. Use um array vazio quando o lote tiver apenas um tipo de registro. Os arquivos são processados em ordem de nome. Use o prefixo AAAA-MM-DD e entregue os pedidos antes de seus estornos ou no mesmo arquivo.

| Registro | Campos | Regra |
| --- | --- | --- |
| Pedido | `canal`, `id`, `cliente_id`, `status`, `confirmado_em`, `atualizado_em`, `desconto_centavos`, `itens` | Chave por canal e ID. Cliente pode ser nulo. Status aceitos: `confirmado` e `cancelado`. A data de confirmação usa AAAA-MM-DD. A versão usa ISO 8601 com fuso e deve avançar a cada alteração. |
| Item de pedido | `id`, `produto`, `quantidade`, `preco_unitario_centavos` | ID único dentro do pedido. Cada nova versão de pedido deve trazer sua lista completa de itens. A quantidade é um inteiro positivo. |
| Estorno | `canal`, `id`, `pedido_id`, `data`, `valor_centavos`, `motivo` | Chave por canal e ID. A data é a da devolução, em AAAA-MM-DD. Cada estorno parcial tem seu próprio ID. Neste contrato, estornos são eventos imutáveis. |

Use identificadores como texto e valores monetários como inteiros em centavos. O bruto é a soma de quantidade × preço unitário dos pedidos confirmados. Os limites do período são inclusivos. Os indicadores somam vendas pela data da confirmação e estornos pela data da devolução. O saldo apresentado considera os itens, o desconto da loja e as devoluções.

Cada arquivo tem sua própria transação. Se um registro inválido interromper a carga, o arquivo inteiro é revertido e os arquivos já concluídos continuam no banco. O comando retorna erro para que a falha seja observável no agendamento futuro. A tabela `cargas` guarda os arquivos concluídos e seus horários em UTC.

## Dicionário de medidas DAX

As expressões abaixo estão no [modelo semântico](powerbi/Casa%20das%20Massas.SemanticModel/model.bim). Por padrão, período e canal seguem a seleção da página. O filtro de item atua na aba **Produtos**. Vendas seguem a data da confirmação e estornos seguem a data da devolução. Os valores monetários são convertidos de centavos para reais ao calcular as medidas.

| Tabela | Medida | Expressão DAX | Regra |
| --- | --- | --- | --- |
| Pedidos | Pedidos confirmados | `COALESCE(COUNTROWS(Pedidos), 0)` | Um registro por pedido confirmado no recorte. |
| Pedidos | Receita bruta | `DIVIDE(COALESCE(SUM(Pedidos[Bruto]), 0), 100)` | Soma de quantidade × preço unitário antes de descontos e estornos. |
| Pedidos | Descontos da loja | `DIVIDE(COALESCE(SUM(Pedidos[Desconto]), 0), 100)` | Soma dos descontos registrados nos pedidos. |
| Pedidos | Receita após descontos e estornos | `[Receita bruta] - [Descontos da loja] - [Valor devolvido]` | Saldo após descontos e devoluções do recorte. A origem mede esses três componentes. |
| Pedidos | Ticket médio bruto | `DIVIDE([Receita bruta], [Pedidos confirmados])` | Receita bruta por pedido. Fica em branco quando não há pedidos no recorte. |
| Pedidos | Clientes identificados | `COALESCE(DISTINCTCOUNTNOBLANK(Pedidos[Cliente]), 0)` | Identidades distintas por canal, com ID preenchido. |
| Pedidos | Clientes novos | `VAR Inicio = MIN(Calendario[Data]) RETURN CALCULATE([Clientes identificados], Pedidos[PrimeiraCompra] >= Inicio)` | Clientes ativos no recorte cuja primeira compra no histórico disponível ocorreu desde o início da seleção. |
| Pedidos | Clientes recorrentes | `[Clientes identificados] - [Clientes novos]` | Clientes ativos no recorte com compra anterior ao início da seleção. |
| Pedidos | Cobertura de identificação | `DIVIDE(CALCULATE([Pedidos confirmados], NOT(ISBLANK(Pedidos[Cliente]))), [Pedidos confirmados])` | Proporção de pedidos associados a um cliente identificado. |
| Itens | Receita bruta por produto | `DIVIDE(SUM(Itens[Bruto]), 100)` | Soma do valor bruto das linhas dos itens filtrados. |
| Itens | Unidades vendidas | `SUM(Itens[Quantidade])` | Soma das quantidades dos itens de pedidos confirmados. |
| Estornos | Eventos de estorno | `COALESCE(COUNTROWS(Estornos), 0)` | Um registro por evento, inclusive devoluções parciais sucessivas. |
| Estornos | Pedidos afetados | `COALESCE(DISTINCTCOUNT(Estornos[Pedido]), 0)` | Contagem distinta de pedidos com devolução no recorte. |
| Estornos | Valor devolvido | `DIVIDE(COALESCE(SUM(Estornos[Valor]), 0), 100)` | Valor devolvido por data do evento. |
| Estornos | Eventos nos últimos 30 dias | `VAR Fim = MAX(Calendario[Data]) RETURN CALCULATE([Eventos de estorno], FILTER(ALL(Calendario), Calendario[Data] >= Fim - 29 && Calendario[Data] <= Fim))` | Janela inclusiva de 30 dias que termina na última data selecionada e mantém o filtro de canal. |
| Estornos | Valor nos últimos 30 dias | `VAR Fim = MAX(Calendario[Data]) RETURN CALCULATE([Valor devolvido], FILTER(ALL(Calendario), Calendario[Data] >= Fim - 29 && Calendario[Data] <= Fim))` | Valor devolvido na mesma janela móvel. |
| Carga | Última carga UTC | `VAR Carregada = SELECTEDVALUE(Carga[AtualizadoEmUTC]) RETURN IF(ISBLANK(Carregada), "Novembro de 2026", Carregada & " UTC")` | Exibe `Novembro de 2026` na base de portfólio ou o horário com indicação UTC quando a fonte é a exportação do pipeline. No painel, o cartão se chama **Referência da base**. |

## Implantação

O [guia de implantação e operação](implantacao/README.md) reúne orçamento, configuração da VM, instalação presencial em Niterói, agendamento, backup e homologação. A carga começa às **10h de Brasília**. Com o Power BI Service configurado, a atualização do modelo está prevista para **10h30**.
