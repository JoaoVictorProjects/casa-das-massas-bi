# Implantação e operação

Os caminhos e comandos abaixo partem da raiz do repositório.

## Orçamento e licenciamento

A premissa comercial do case é um teto de **R$ 0 por mês em novos serviços de nuvem e licenças para a entrega base de dados e BI**. O cliente reaproveita capacidade de virtualização, rede, armazenamento e backup já disponíveis. O teto cobre novas despesas recorrentes com ferramentas e infraestrutura. O valor do serviço freelancer, o tempo da equipe e os custos da infraestrutura já existente são contabilizados à parte, sem valor definido no case.

| Recurso | Licenciamento e efeito no orçamento |
| --- | --- |
| Python, SQLite e systemd | Python e systemd têm código aberto. O SQLite está em domínio público. A configuração do projeto dispensa novas licenças para banco e agendamento. [Python](https://docs.python.org/3/license.html) · [SQLite](https://sqlite.org/copyright.html) · [systemd](https://github.com/systemd/systemd/blob/main/LICENSES/README.md) |
| VM Linux do cliente | A entrega base pressupõe capacidade disponível no host do cliente. Hospedagem contratada, armazenamento adicional e suporte externo exigem cotação própria. |
| Power BI Desktop | Produto proprietário com download gratuito para criar e abrir o relatório. Na entrega base, a carga e a publicação da fonte são automáticas, e a atualização do relatório é iniciada no Desktop. [Planos do Power BI](https://www.microsoft.com/en/power-platform/products/power-bi/pricing) |
| Power BI Service | Compartilhamento privado e atualização agendada são uma opção de implantação. A viabilidade dentro do teto depende das licenças ou da capacidade já disponíveis no cliente. [Licenciamento para compartilhamento](https://learn.microsoft.com/en-us/power-bi/collaborate-share/service-share-dashboards) |
| WhatsApp Business Platform | O teste de integração foi simulado. Em produção, a plataforma proprietária pode gerar despesas de mensageria, provedor ou hospedagem do webhook. A ativação comercial exige verificar os valores vigentes. [Preços do WhatsApp Business](https://whatsappbusiness.com/products/platform-pricing/) |
| PowerShell 7 | Ferramenta de código aberto sob licença MIT, usada na demonstração em Windows. [Licença do PowerShell](https://github.com/PowerShell/PowerShell/blob/master/LICENSE.txt) |

A decisão de usar SQLite em uma VM reaproveitada decorre desse teto. Um banco gerenciado, novas assinaturas do Power BI e despesas de mensageria entram como itens de orçamento separado.

## Instalação na infraestrutura do cliente

**Cenário de implantação.** A equipe de infraestrutura do cliente provisionaria uma VM Linux no host de virtualização já disponível e assumiria a administração, os acessos e os backups. O repasse inclui preparar o usuário de serviço, carregar os lotes de homologação e habilitar a rotina diária.

| Configuração inicial proposta | Especificação |
| --- | --- |
| Máquina virtual | 2 vCPUs, 4 GiB de RAM e 30 GiB de disco persistente. Dimensionamento inicial para a carga diária do case, a revisar com o volume e a retenção do cliente. |
| Sistema e dependências | Linux com systemd, Python 3.11+, SQLite e base de fusos horários. |
| Rede e acessos | VM na rede do cliente. A operação grava na pasta de entrada, a conta de serviço executa a carga e o BI tem leitura da pasta de exportação. |
| Relatório e gateway | Power BI Desktop na estação Windows de análise. Para atualização via Power BI Service, gateway em uma máquina Windows administrada pelo cliente, quando necessário, com acesso ao compartilhamento da exportação. |
| Atendimento | A ativação do WhatsApp comercial inclui webhook em HTTPS, credenciais no ambiente do cliente e validação da fila com a equipe. |

### Instalação presencial em Niterói

Disponibilidade para implantação presencial no estabelecimento em Niterói, mediante agendamento. A visita pode incluir configuração da VM no host do cliente, instalação das dependências, preparação dos acessos, carga inicial, configuração do timer das 10h, conexão do relatório e treinamento de repasse. Para concluir a homologação, a equipe do cliente confere uma carga completa, valida o relatório e recebe o procedimento de backup e recuperação. A publicação no Power BI Service e a ativação no WhatsApp podem entrar no escopo conforme os acessos e as assinaturas disponíveis.

A VM usa Python 3.11+, systemd e dados de fuso horário. O código fica em `/opt/casa-das-massas`. O serviço cria o banco persistente em `/var/lib/casa-das-massas/casa.sqlite3`. A entrada e a exportação ficam em `/srv/casa-das-massas`. O timer dispara todos os dias às **10h de Brasília** e recupera uma execução perdida quando volta a ficar ativo.

Em uma instalação inicial, execute a partir da raiz do pacote:

```sh
sudo useradd --system --user-group --no-create-home --shell /usr/sbin/nologin casa-massas
sudo groupadd --system casa-massas-entrada
sudo install -d -m 0755 /opt/casa-das-massas /srv/casa-das-massas
sudo install -d -o casa-massas -g casa-massas-entrada -m 2770 /srv/casa-das-massas/entrada
sudo install -d -o casa-massas -g casa-massas -m 2750 /srv/casa-das-massas/powerbi
sudo install -m 0644 pipeline.py exportar_powerbi.py operacao.py esquema.sql /opt/casa-das-massas/
sudo install -m 0644 implantacao/casa-das-massas.service implantacao/casa-das-massas.timer /etc/systemd/system/
sudo systemctl daemon-reload
```

Conceda ao operador de vendas acesso pelo grupo `casa-massas-entrada`. Publique os arquivos completos com permissão de leitura para o serviço, de preferência renomeando um arquivo temporário para `.json` depois do envio. Para o aceite com a base do portfólio, inicialize um ambiente de homologação com os lotes abaixo. Na implantação, use exclusivamente os lotes do cliente ou restaure a cópia privada do banco e disponibilize os arquivos de origem pelo canal combinado.

```sh
sudo install -o casa-massas -g casa-massas-entrada -m 0640 dados/novembro-2026/*.json /srv/casa-das-massas/entrada/
sudo systemd-analyze verify /etc/systemd/system/casa-das-massas.service /etc/systemd/system/casa-das-massas.timer
systemd-analyze calendar '*-*-* 10:00:00 America/Sao_Paulo'
sudo systemctl start casa-das-massas.service
sudo journalctl -u casa-das-massas.service -n 30 --no-pager
sudo systemctl enable --now casa-das-massas.timer
systemctl list-timers casa-das-massas.timer
```

No aceite, confira a criação do SQLite, a publicação de `/srv/casa-das-massas/powerbi/base.json` e o próximo disparo. Com os lotes de homologação, confira 90 pedidos, 200 unidades e R$ 5.645,10 após descontos e estornos. Para reprocessar um lote corrigido, inicie o mesmo serviço e confira o journal. O exportador substitui o JSON depois de completar a carga.

Para conectar o Power BI Service, disponibilize apenas a pasta `powerbi` em um compartilhamento privado de leitura administrado pelo cliente. A credencial do gateway do cliente deve conseguir ler a exportação. No modelo publicado, configure `CaminhoBase` com o caminho do arquivo visto pelo gateway, por exemplo `\\servidor\powerbi\base.json`, e configure a atualização das 10h30. Valide primeiro com uma atualização sob demanda. [Configuração do gateway e atualização](https://learn.microsoft.com/power-bi/connect-data/refresh-scheduled-refresh)

O cliente controla as contas, a retenção dos logs e o backup do SQLite. Para copiar o banco em uso, utilize o comando `.backup` da ferramenta SQLite em um destino privado. Para restauração, suspenda o timer, aguarde o serviço terminar, restaure a cópia com as permissões do usuário de serviço, execute uma carga de conferência e reative o agendamento. Dados operacionais e backups circulam pelo canal privado de repasse.

## Agendamento no Windows para teste

Use o PowerShell 7 em uma máquina configurada no fuso de Brasília. Prepare a pasta de entrada e execute uma carga antes de cadastrar a tarefa.

```powershell
New-Item -ItemType Directory -Path dados/operacional/entrada -Force
Copy-Item dados/novembro-2026/*.json dados/operacional/entrada/
./atualizar.ps1 -Origem dados/operacional/entrada -Banco dados/operacional/casa.sqlite3 -DestinoPowerBI dados/operacional/powerbi/base.json
./agendar.ps1 -SomenteConferir
./agendar.ps1
Get-ScheduledTaskInfo -TaskName 'Casa das Massas - Atualizacao diaria 10h'
```

A tarefa usa a sessão do usuário. Se o horário for perdido, o Agendador tenta executar assim que a sessão estiver disponível. Consulte `logs` para conferir o resultado. Para consultar o banco na interface auxiliar, execute `python dashboard.py --banco dados/operacional/casa.sqlite3`.

## Atendimento pelo WhatsApp Business

O arquivo `whatsapp.py` é validado localmente com envio simulado. Quando configurado no ambiente comercial, recebe mensagens de texto pelo webhook da [WhatsApp Cloud API](https://developers.facebook.com/documentation/business-messaging/whatsapp/overview) e responde na mesma conversa usando o cardápio e as regras de atendimento. Áudios, imagens e outros tipos recebem uma orientação para enviar texto. O sistema confere a assinatura da Meta e o ID do número. A fila de atendimento registra o contato somente quando é necessário retorno humano.

Configure estas variáveis no serviço de hospedagem:

| Variável | Origem |
| --- | --- |
| `WHATSAPP_PHONE_NUMBER_ID` | ID do número no painel da Meta |
| `WHATSAPP_ACCESS_TOKEN` | Token com permissão de mensageria |
| `WHATSAPP_APP_SECRET` | Segredo do app da Meta |
| `WHATSAPP_VERIFY_TOKEN` | Valor definido para a confirmação do webhook |
| `WHATSAPP_GRAPH_VERSION` | Versão da Graph API habilitada para o app |
| `WHATSAPP_DB` | Caminho opcional para o SQLite em disco persistente |

Para testar localmente, execute `python whatsapp.py`. Para ativar o canal, hospede a aplicação WSGI criada por `whatsapp.criar_aplicacao()` em HTTPS. Cadastre a URL pública terminada em `/webhook` na Meta, use o mesmo token de verificação e assine o evento `messages` para a conta do WhatsApp Business. Configure os logs de acesso para omitir a consulta da URL, que contém o token durante a verificação. Use `python whatsapp.py --fila` no mesmo ambiente para consultar os protocolos e os contatos que aguardam atendimento humano.

## Homologação e repasse

| Entrega | Evidência disponível no case | Evidência a coletar na implantação |
| --- | --- | --- |
| Origem e pipeline | Lotes de demonstração, contrato de entrada, carga e reprocessamento reproduzíveis. | Um arquivo exportado de cada canal, conferência de campos com a operação e conciliação de uma data de venda. |
| VM e execução diária | Serviço, timer das 10h de Brasília e comandos de instalação. | Registro do primeiro disparo automático, saída do journal e confirmação do responsável pela rotina. |
| Power BI | Projeto Power BI editável e KPIs conciliados. | No Service, registro da primeira atualização bem-sucedida e confirmação de acesso por um usuário do cliente.  |
| Backup e recuperação | Restauração SQLite testada localmente, com integridade e totais conferidos. | Registro do backup no destino privado do cliente, ensaio de restauração e tempo observado de recuperação. |
| WhatsApp | Webhook e fila de protocolos testados com envio simulado. | Se incluído no escopo, teste com o número comercial e confirmação de que a equipe recebeu e assumiu um protocolo. |

No repasse, a equipe de operações confere a chegada dos dois arquivos, a infraestrutura valida a VM e o backup, e a gestão aprova a conciliação e o acesso ao relatório. Registre data, ambiente, resultado, responsável e evidência de cada verificação. A aprovação da entrega em produção é registrada após essa conferência pelos responsáveis.

## Rotina operacional e repasse

| Responsável no cenário | Quando | Ação |
| --- | --- | --- |
| Operação da cozinha | Até 10h, horário de Brasília | Depositar os arquivos do dia anterior na pasta de origem. |
| Rotina de dados | 10h, todos os dias | Executar a carga e publicar o JSON somente se a execução for bem-sucedida. |
| Responsável pelo BI | A partir das 10h30 | No ambiente publicado, acompanhar a atualização do modelo e conferir o horário da carga, o histórico e os totais do último dia. Se a carga atrasar, confirmar a exportação antes de atualizar novamente. |
| Atendimento | Durante o expediente | Acompanhar protocolos e responder pelo canal comercial. |

Se a carga falhar, consulte o log, identifique o arquivo rejeitado, corrija a origem e execute novamente sobre a mesma pasta. A exportação anterior continua disponível até uma execução bem-sucedida. Se o Power BI falhar após a exportação, confira caminho, credenciais e gateway, quando aplicável, e faça uma nova atualização. O responsável pelo BI verifica a data da base antes de repassar os números à gestão.
