import sys
from pathlib import Path
from typing import Optional, Dict, Any, List
from datetime import datetime

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))

import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import text

from db import get_engine

st.set_page_config(page_title="Vendas Gestão", layout="wide")

engine = get_engine()

st.title("Vendas Gestão")
st.caption(f"Atualizado em: {datetime.now():%d/%m/%Y %H:%M}")


@st.cache_data(ttl=300)
def read_df(sql: str, params: Optional[Dict[str, Any]] = None) -> pd.DataFrame:
    return pd.read_sql(text(sql), engine, params=params or {})


@st.cache_data(ttl=300)
def read_scalar(sql: str, params: Optional[Dict[str, Any]] = None) -> Any:
    df = read_df(sql, params)
    return df.iloc[0, 0] if not df.empty else 0


def apply_fig_style(fig, height: int = 320):
    fig.update_layout(
        template="plotly_dark",
        height=height,
        margin=dict(l=10, r=10, t=35, b=10),
        legend_title_text="",
    )
    fig.update_xaxes(title_text="")
    fig.update_yaxes(title_text="")
    return fig


# ------------------------
# Filtros
# ------------------------
q_anos = """
select distinct extract(year from d)::int as ano
from (
  select data_venda as d from cliente_servico where data_venda is not null
  union all
  select data_habilitacao as d from cliente_servico where data_habilitacao is not null
  union all
  select data_cancelamento as d from cliente_servico where data_cancelamento is not null
) x
order by ano desc
"""

df_anos = read_df(q_anos)
anos = df_anos["ano"].tolist() if not df_anos.empty else []

if not anos:
    st.warning("Não encontrei anos com dados em cliente_servico (data_venda/data_habilitacao/data_cancelamento).")
    st.stop()

ano_sel = st.selectbox("Ano", anos, index=0)

q_cidades = """
select distinct ci.nome as cidade
from cliente_servico_endereco cse
join endereco_numero en on en.id_endereco_numero = cse.id_endereco_numero
join cidade ci on ci.id_cidade = en.id_cidade
order by ci.nome
"""

df_cid = read_df(q_cidades)
cidades = ["Todos"] + (df_cid["cidade"].tolist() if not df_cid.empty else [])
cidade_sel = st.selectbox("Cidade", cidades, index=0)

tipo_pessoa_sel = st.selectbox("Tipo Pessoa", ["Todos", "Física", "Jurídica"], index=0)

where_city = ""
params: Dict[str, Any] = {"ano": int(ano_sel)}

if cidade_sel != "Todos":
    where_city = "and ci.nome = :cidade"
    params["cidade"] = cidade_sel

where_tp = ""
if tipo_pessoa_sel == "Física":
    where_tp = "and c.tipo_pessoa = 'F'"
elif tipo_pessoa_sel == "Jurídica":
    where_tp = "and c.tipo_pessoa = 'J'"

# ids de "habilitado" (inclui cortesia)
status_df = read_df("select id_servico_status, descricao from servico_status")
habilitado_ids = status_df[
    status_df["descricao"].str.contains("habilitado", case=False, na=False)
]["id_servico_status"].tolist()

params["habilitado_ids"] = habilitado_ids or [0]

q_base = f"""
with base as (
  select distinct on (cs.id_cliente_servico)
    cs.id_cliente_servico,
    cs.id_servico_status,
    cs.data_cadastro,
    cs.data_venda,
    cs.data_habilitacao,
    cs.data_cancelamento,
    c.tipo_pessoa,
    ci.nome as cidade
  from cliente_servico cs
  join cliente c on c.id_cliente = cs.id_cliente
  left join cliente_servico_endereco cse on cse.id_cliente_servico = cs.id_cliente_servico
  left join endereco_numero en on en.id_endereco_numero = cse.id_endereco_numero
  left join cidade ci on ci.id_cidade = en.id_cidade
  order by cs.id_cliente_servico, cse.id_cliente_servico_endereco
)
"""

q_base_where = f"""
from base b
where 1=1
  {where_city.replace("ci.nome", "b.cidade")}
  {where_tp.replace("c.tipo_pessoa", "b.tipo_pessoa")}
"""

q_base_ativos_hab = f"""
  and b.data_cancelamento is null
  and b.id_servico_status = any(:habilitado_ids)
"""

q_base_prospecto = f"""
with pbase as (
  select
    p.id_prospecto,
    p.created_at,
    p.updated_at,
    p.id_cliente,
    p.id_cliente_servico,
    p.id_motivo_perda_crm_prospecto,
    p.tipo_pessoa,
    coalesce(cs.data_habilitacao, csm.data_habilitacao) as data_habilitacao,
    ci.nome as cidade
  from prospecto p
  left join endereco_numero en on en.id_endereco_numero = p.id_endereco_numero
  left join cidade ci on ci.id_cidade = en.id_cidade
  left join cliente_servico cs on cs.id_cliente_servico = p.id_cliente_servico
  left join lateral (
    select min(cs2.data_habilitacao) as data_habilitacao
    from cliente_servico cs2
    where cs2.id_cliente = p.id_cliente
  ) csm on true
)
"""

q_p_where = f"""
from pbase p
where 1=1
  {where_city.replace("ci.nome", "p.cidade")}
  {where_tp.replace("c.tipo_pessoa", "p.tipo_pessoa")}
"""

q_vendas = q_base + f"""
select count(*) as cadastros
{q_base_where}
  {q_base_ativos_hab}
  and b.data_cadastro is not null
  and extract(year from b.data_cadastro) = :ano
"""

q_ativacoes = q_base + f"""
select count(*) as ativacoes
{q_base_where}
  {q_base_ativos_hab}
  and b.data_habilitacao is not null
  and extract(year from b.data_habilitacao) = :ano
"""

q_cancel = q_base + f"""
select count(*) as cancelamentos
{q_base_where}
  and b.data_cancelamento is not null
  and extract(year from b.data_cancelamento) = :ano
"""

vendas = int(read_scalar(q_vendas, params))
ativacoes = int(read_scalar(q_ativacoes, params))
cancelamentos = int(read_scalar(q_cancel, params))

k1, k2, k3 = st.columns(3)
k1.metric("Cadastros (ano)", f"{vendas:,}".replace(",", "."))
k2.metric("Habilitações (ano)", f"{ativacoes:,}".replace(",", "."))
k3.metric("Cancelamentos (ano)", f"{cancelamentos:,}".replace(",", "."))

st.divider()

q_mensal = q_base + f"""
select
  m.mes,
  coalesce(v.cadastros, 0) as cadastros,
  coalesce(a.ativacoes, 0) as ativacoes,
  coalesce(ca.cancelamentos, 0) as cancelamentos
from (
  select generate_series(1,12) as mes
) m
left join (
  select extract(month from b.data_cadastro)::int as mes, count(*) as cadastros
  {q_base_where}
    {q_base_ativos_hab}
    and b.data_cadastro is not null
    and extract(year from b.data_cadastro) = :ano
  group by 1
) v on v.mes = m.mes
left join (
  select extract(month from b.data_habilitacao)::int as mes, count(*) as ativacoes
  {q_base_where}
    {q_base_ativos_hab}
    and b.data_habilitacao is not null
    and extract(year from b.data_habilitacao) = :ano
  group by 1
) a on a.mes = m.mes
left join (
  select extract(month from b.data_cancelamento)::int as mes, count(*) as cancelamentos
  {q_base_where}
    and b.data_cancelamento is not null
    and extract(year from b.data_cancelamento) = :ano
  group by 1
) ca on ca.mes = m.mes
order by m.mes
"""

df_m = read_df(q_mensal, params)
df_m["mes_nome"] = df_m["mes"].map({
    1: "jan", 2: "fev", 3: "mar", 4: "abr", 5: "mai", 6: "jun",
    7: "jul", 8: "ago", 9: "set", 10: "out", 11: "nov", 12: "dez"
})

left, right = st.columns([2, 1])

with left:
    fig = px.line(
        df_m,
        x="mes_nome",
        y=["cadastros", "ativacoes", "cancelamentos"],
        markers=True,
        title="Cadastros x Habilitações x Cancelamentos (mensal)"
    )
    apply_fig_style(fig, height=360)
    st.plotly_chart(fig, use_container_width=True)

q_city = q_base + f"""
select
  b.cidade as cidade,
  coalesce(v.cadastros, 0) as cadastros,
  coalesce(a.ativacoes, 0) as ativacoes,
  coalesce(ca.cancelamentos, 0) as cancelamentos
from (
  select distinct b.cidade
  from base b
  where 1=1
    {where_city.replace("ci.nome", "b.cidade")}
    {where_tp.replace("c.tipo_pessoa", "b.tipo_pessoa")}
) b
left join (
  select b.cidade,
         count(*) as cadastros
  {q_base_where}
    {q_base_ativos_hab}
    and b.data_cadastro is not null
    and extract(year from b.data_cadastro)=:ano
  group by b.cidade
) v on v.cidade = b.cidade
left join (
  select b.cidade,
         count(*) as ativacoes
  {q_base_where}
    {q_base_ativos_hab}
    and b.data_habilitacao is not null
    and extract(year from b.data_habilitacao)=:ano
  group by b.cidade
) a on a.cidade = b.cidade
left join (
  select b.cidade,
         count(*) as cancelamentos
  {q_base_where}
    and b.data_cancelamento is not null
    and extract(year from b.data_cancelamento)=:ano
  group by b.cidade
) ca on ca.cidade = b.cidade
order by cadastros desc
limit 10
"""

with right:
    df_city = read_df(q_city, params).fillna(0)

    if not df_city.empty:
        df_long = df_city.melt(
            id_vars=["cidade"],
            value_vars=["cadastros", "ativacoes", "cancelamentos"],
            var_name="tipo",
            value_name="qtde"
        )
        fig2 = px.bar(
            df_long,
            y="cidade",
            x="qtde",
            color="tipo",
            barmode="group",
            orientation="h",
            title="Top 10 por Cidade"
        )
        fig2.update_layout(yaxis=dict(autorange="reversed"))
        apply_fig_style(fig2)
        st.plotly_chart(fig2, use_container_width=True)
    else:
        st.warning("Sem dados para o filtro atual.")

st.divider()

# ------------------------
# Prospectos e Conversoes
# ------------------------
st.subheader("Prospectos e Conversões")

q_prospectos = q_base_prospecto + f"""
select count(*) as prospectos
{q_p_where}
  and p.created_at is not null
  and extract(year from p.created_at) = :ano
"""

q_convertidos = q_base_prospecto + f"""
select count(*) as convertidos
{q_p_where}
  and p.id_cliente is not null
  and extract(year from p.created_at) = :ano
"""

q_perdidos = q_base_prospecto + f"""
select count(*) as perdidos
{q_p_where}
  and p.id_motivo_perda_crm_prospecto is not null
  and extract(year from p.created_at) = :ano
"""

q_aguardando = q_base_prospecto + f"""
select count(*) as aguardando
{q_p_where}
  and p.id_cliente is null
  and p.id_motivo_perda_crm_prospecto is null
  and extract(year from p.created_at) = :ano
"""

prospectos = int(read_scalar(q_prospectos, params))
convertidos = int(read_scalar(q_convertidos, params))
perdidos = int(read_scalar(q_perdidos, params))
aguardando = int(read_scalar(q_aguardando, params))
taxa = (convertidos / prospectos * 100) if prospectos else 0

k4, k5, k6, k7 = st.columns(4)
k4.metric("Prospectos (ano)", f"{prospectos:,}".replace(",", "."))
k5.metric("Convertidos (ano)", f"{convertidos:,}".replace(",", "."))
k6.metric("Perdidos (ano)", f"{perdidos:,}".replace(",", "."))
k7.metric("Taxa Conversão", f"{taxa:,.2f}%".replace(",", "X").replace(".", ",").replace("X", "."))

q_p_mensal = q_base_prospecto + f"""
select
  m.mes,
  coalesce(p.qtd, 0) as prospectos,
  coalesce(c.qtd, 0) as convertidos
from (select generate_series(1,12) as mes) m
left join (
  select extract(month from p.created_at)::int as mes, count(*) as qtd
  {q_p_where}
    and p.created_at is not null
    and extract(year from p.created_at) = :ano
  group by 1
) p on p.mes = m.mes
left join (
  select extract(month from p.created_at)::int as mes, count(*) as qtd
  {q_p_where}
    and p.id_cliente is not null
    and extract(year from p.created_at) = :ano
  group by 1
) c on c.mes = m.mes
order by m.mes
"""

df_p = read_df(q_p_mensal, params)
df_p["mes_nome"] = df_p["mes"].map({
    1: "jan", 2: "fev", 3: "mar", 4: "abr", 5: "mai", 6: "jun",
    7: "jul", 8: "ago", 9: "set", 10: "out", 11: "nov", 12: "dez"
})

fig_p = px.line(
    df_p,
    x="mes_nome",
    y=["prospectos", "convertidos"],
    markers=True,
    title="Prospectos x Convertidos (mensal)"
)
apply_fig_style(fig_p, height=360)
st.plotly_chart(fig_p, use_container_width=True)

st.caption("Read-only | Fontes: cliente_servico, cliente, cliente_servico_endereco, endereco_numero, cidade.")
