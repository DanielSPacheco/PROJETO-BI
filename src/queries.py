# queries.py
Q_LIST_STATUS = """
select ss.id_servico_status, ss.descricao
from servico_status ss
where ss.ativo = true
order by ss.descricao
"""

Q_LIST_CIDADES = """
select distinct c.id_cidade, c.nome
from cidade c
where c.ativo = true
order by c.nome
"""

Q_LIST_PLANOS = """
select s.id_servico, coalesce(nullif(s.nome_exibicao,''), s.descricao) as plano
from servico s
where s.ativo = true
order by plano
"""

# KPIs (com filtros)
Q_KPI_ATIVOS = """
select count(*) as servicos
from cliente_servico cs
where cs.data_cancelamento is null
  and (:status_id is null or cs.id_servico_status = :status_id)
  and (:servico_id is null or cs.id_servico = :servico_id)
  and (:tipo_pessoa is null or exists (
        select 1
        from cliente cli
        where cli.id_cliente = cs.id_cliente
          and cli.tipo_pessoa = :tipo_pessoa
  ))
  and (:cidade_id is null or exists (
        select 1
        from cliente_servico_endereco cse
        join endereco_numero en on en.id_endereco_numero = cse.id_endereco_numero
        where cse.id_cliente_servico = cs.id_cliente_servico
          and en.id_cidade = :cidade_id
  ))
"""

Q_KPI_CANCEL_MES = """
select count(*) as cancelamentos_mes
from cliente_servico cs
where cs.data_cancelamento >= date_trunc('month', now())
  and cs.data_cancelamento <  (date_trunc('month', now()) + interval '1 month')
  and (:status_id is null or cs.id_servico_status = :status_id)
"""

Q_KPI_CANCEL_MES_FILTRO = """
select count(*) as cancelamentos_mes
from cliente_servico cs
where cs.data_cancelamento >= (now() - interval '30 days')
  and cs.data_cancelamento < now()
  and (:status_id is null or cs.id_servico_status = :status_id)
  and (:servico_id is null or cs.id_servico = :servico_id)
  and (:tipo_pessoa is null or exists (
        select 1
        from cliente cli
        where cli.id_cliente = cs.id_cliente
          and cli.tipo_pessoa = :tipo_pessoa
  ))
  and (:cidade_id is null or exists (
        select 1
        from cliente_servico_endereco cse
        join endereco_numero en on en.id_endereco_numero = cse.id_endereco_numero
        where cse.id_cliente_servico = cs.id_cliente_servico
          and en.id_cidade = :cidade_id
  ))
"""

# KPI: Habilitados (ids informados pela camada de aplicação)
Q_KPI_HABILITADOS = """
select count(*) as servicos_habilitados
from cliente_servico cs
where cs.data_cancelamento is null
  and cs.id_servico_status = any(:status_ids)
  and (:servico_id is null or cs.id_servico = :servico_id)
  and (:tipo_pessoa is null or exists (
        select 1
        from cliente cli
        where cli.id_cliente = cs.id_cliente
          and cli.tipo_pessoa = :tipo_pessoa
  ))
  and (:cidade_id is null or exists (
        select 1
        from cliente_servico_endereco cse
        join endereco_numero en on en.id_endereco_numero = cse.id_endereco_numero
        where cse.id_cliente_servico = cs.id_cliente_servico
          and en.id_cidade = :cidade_id
  ))
"""

# Tabela: Cidade / Total / Valor / Ticket (parecido com seu modelo)
Q_CIDADE_RESUMO = """
with base as (
  select distinct on (cs.id_cliente_servico)
    cs.id_cliente_servico,
    cs.valor,
    c.id_cidade,
    c.nome as cidade
  from cliente_servico cs
  join cliente_servico_endereco cse
    on cse.id_cliente_servico = cs.id_cliente_servico
  join endereco_numero en
    on en.id_endereco_numero = cse.id_endereco_numero
  join cidade c
    on c.id_cidade = en.id_cidade
  join cliente cli
    on cli.id_cliente = cs.id_cliente
  join servico s
    on s.id_servico = cs.id_servico
  where cs.data_cancelamento is null
    and (:status_id is null or cs.id_servico_status = :status_id)
    and (:cidade_id is null or c.id_cidade = :cidade_id)
    and (:servico_id is null or cs.id_servico = :servico_id)
    and (:tipo_pessoa is null or cli.tipo_pessoa = :tipo_pessoa)
  order by cs.id_cliente_servico, cse.id_cliente_servico_endereco
)
select
  cidade,
  count(*) as total_servicos,
  sum(valor) as valor_servicos,
  case when count(*) = 0 then 0 else (sum(valor) / count(*)) end as ticket_medio
from base
group by cidade
order by total_servicos desc
limit 50
"""

# Distribuição por Status (cards + detalhamento)
Q_STATUS_DISTRIB = """
select
  ss.descricao as status,
  count(*) as total
from cliente_servico cs
join servico_status ss
  on ss.id_servico_status = cs.id_servico_status
where cs.data_cancelamento is null
  and (:cidade_id is null or exists (
        select 1
        from cliente_servico_endereco cse
        join endereco_numero en on en.id_endereco_numero = cse.id_endereco_numero
        where cse.id_cliente_servico = cs.id_cliente_servico
          and en.id_cidade = :cidade_id
  ))
  and (:servico_id is null or cs.id_servico = :servico_id)
  and (:tipo_pessoa is null or exists (
        select 1
        from cliente cli
        where cli.id_cliente = cs.id_cliente
          and cli.tipo_pessoa = :tipo_pessoa
  ))
group by ss.descricao
order by total desc
"""

# Top vendedores (usando id_usuario_vendedor -> users)
Q_TOP_VENDEDORES = """
select
  u.name as vendedor,
  count(*) as total
from cliente_servico cs
join users u
  on u.id = cs.id_usuario_vendedor
where cs.data_cancelamento is null
  and cs.id_usuario_vendedor is not null
  and (:status_id is null or cs.id_servico_status = :status_id)
  and (:servico_id is null or cs.id_servico = :servico_id)
  and (:tipo_pessoa is null or exists (
        select 1
        from cliente cli
        where cli.id_cliente = cs.id_cliente
          and cli.tipo_pessoa = :tipo_pessoa
  ))
  and (:cidade_id is null or exists (
        select 1
        from cliente_servico_endereco cse
        join endereco_numero en on en.id_endereco_numero = cse.id_endereco_numero
        where cse.id_cliente_servico = cs.id_cliente_servico
          and en.id_cidade = :cidade_id
  ))
group by u.name
order by total desc
limit 15
"""

# Série mensal (novos x cancelados) - simples e útil p/ MVP
Q_SERIE_MENSAL = """
with base as (
  select
    date_trunc('month', cs.data_habilitacao)::date as mes,
    count(*) as novos
  from cliente_servico cs
  where cs.data_habilitacao is not null
    and cs.data_habilitacao >= (date_trunc('month', now()) - interval '18 months')
    and (:status_id is null or cs.id_servico_status = :status_id)
    and (:servico_id is null or cs.id_servico = :servico_id)
    and (:tipo_pessoa is null or exists (
          select 1
          from cliente cli
          where cli.id_cliente = cs.id_cliente
            and cli.tipo_pessoa = :tipo_pessoa
    ))
    and (:cidade_id is null or exists (
          select 1
          from cliente_servico_endereco cse
          join endereco_numero en on en.id_endereco_numero = cse.id_endereco_numero
          where cse.id_cliente_servico = cs.id_cliente_servico
            and en.id_cidade = :cidade_id
    ))
  group by 1
),
cancel as (
  select
    date_trunc('month', cs.data_cancelamento)::date as mes,
    count(*) as cancelados
  from cliente_servico cs
  where cs.data_cancelamento is not null
    and cs.data_cancelamento >= (date_trunc('month', now()) - interval '18 months')
    and (:status_id is null or cs.id_servico_status = :status_id)
    and (:servico_id is null or cs.id_servico = :servico_id)
    and (:tipo_pessoa is null or exists (
          select 1
          from cliente cli
          where cli.id_cliente = cs.id_cliente
            and cli.tipo_pessoa = :tipo_pessoa
    ))
    and (:cidade_id is null or exists (
          select 1
          from cliente_servico_endereco cse
          join endereco_numero en on en.id_endereco_numero = cse.id_endereco_numero
          where cse.id_cliente_servico = cs.id_cliente_servico
            and en.id_cidade = :cidade_id
    ))
  group by 1
)
select
  coalesce(b.mes, c.mes) as mes,
  coalesce(b.novos, 0) as novos,
  coalesce(c.cancelados, 0) as cancelados
from base b
full join cancel c using (mes)
order by mes;
"""
