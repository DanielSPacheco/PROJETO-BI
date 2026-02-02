# ISP BI - MVP (Streamlit)

Dashboard interno para provedores de internet (ISP), com foco em Servicos, Vendas Gestao, Atendimento/OS e Faturamento.
O objetivo e padronizar a leitura de dados operacionais e financeiros e permitir evolucao futura para consultas via API.

## Visao geral
Este projeto entrega uma camada de inteligencia de negocio para ISPs, centralizando indicadores de:
- Servicos ativos, habilitados, cancelamentos e ticket medio.
- Vendas e ativacoes com controle por datas (cadastro, venda, habilitacao).
- Atendimento e O.S com cortes por processo, operador, setor e cidade.
- Faturamento mensal, recebido e em aberto com base em faturas.

## Funcionalidades
- Interface unica (tema dark) com dashboards padronizados.
- Filtros globais por ano, mes, cidade, plano e tipo de pessoa.
- Cards de KPI, graficos de tendencia e rankings.
- Conexao read-only ao Postgres.

## Requisitos
- Python 3.9+
- PostgreSQL (acesso read-only)

## Instalacao
1) Crie e ative o ambiente virtual
2) Instale dependencias
3) Rode o Streamlit

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run src/app.py
```

## Variaveis de ambiente (.env)
Crie um arquivo `.env` na raiz do projeto com:
```
DB_HOST=...
DB_PORT=5432
DB_NAME=...
DB_USER=...
DB_PASS=...
```

## db.py
O arquivo `src/db.py` le as variaveis do `.env` e cria a conexao com o PostgreSQL.
Se precisar trocar a string de conexao, ajuste esse arquivo.

## Estrutura do projeto
```
src/
  app.py
  db.py
  queries.py
  ui.py
  pages/
```

## Dashboards (visao rapida)
- Servicos: ativos, habilitados, cancelamentos, ticket medio e ranking por cidade.
- Vendas Gestao: cadastros, habilitacoes, cancelamentos e funil de prospectos.
- Atendimento e O.S: encerrados por tipo, cidade e motivo; comparativo com O.S.
- Atendimento Dia/Mes: indicadores diarios ou mensais com cortes por processo/operador/setor/cidade.
- Atendimento Periodo: analise por data de abertura/encerramento com TMA e status.
- Faturamento: total, recebido, em aberto, por plano/cidade/vencimento e previsao.

## Banco de dados (tabelas base)

### Servicos
- cliente_servico
- cliente
- servico
- servico_status
- cliente_servico_endereco / endereco_numero / cidade

### Vendas Gestao
- cliente_servico
- cliente
- cliente_servico_endereco / endereco_numero / cidade
- users
- prospecto / prospecto_servico

### Atendimento e OS
- atendimento
- ordem_servico
- tipo_atendimento / tipo_ordem_servico
- motivo_fechamento_atendimento / motivo_fechamento
- cliente / cliente_servico / endereco / cidade

### Atendimento Dia/Mes
- atendimento
- tipo_atendimento
- motivo_fechamento_atendimento
- users
- setor
- cliente / cliente_servico / endereco / cidade

### Atendimento Periodo
- atendimento
- atendimento_status
- tipo_atendimento
- motivo_fechamento_atendimento
- users
- cliente / cliente_servico / endereco / cidade

### Faturamento
- fatura
- cobranca (para recebido/aberto)
- cliente_servico / servico / cliente / cidade

## Como funcionam as metricas
- Servicos Ativos: base em cliente_servico + status ativo.
- Servicos Habilitados: status de habilitacao conforme tabela servico_status.
- Vendas/Ativacoes/Cancelamentos: filtradas por data (cadastro, habilitacao, cancelamento).
- Faturamento: base em fatura (ativo) e separacao por recebido/em aberto via cobranca.

## Roadmap (curto prazo)
- Ajustes finos de metricas por data (abertura/encerramento).
- Mais subabas de Atendimento (reincidencias, e-mail/SMS).
- API para consultas sem espelho do banco.

## Observacoes
- Projeto Read-only (sem escrita no banco).
- Padrao visual unificado em tema dark.
