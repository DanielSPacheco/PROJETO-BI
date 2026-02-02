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

st.set_page_config(page_title="Faturamento", layout="wide")

engine = get_engine()

st.title("Faturamento")
st.caption(f"Atualizado em: {datetime.now():%d/%m/%Y %H:%M}")


# =========================
# Helpers
# =========================
@st.cache_data(ttl=300)
def read_df(sql: str, params: Optional[Dict[str, Any]] = None) -> pd.DataFrame:
    return pd.read_sql(text(sql), engine, params=params or {})


@st.cache_data(ttl=300)
def read_scalar(sql: str, params: Optional[Dict[str, Any]] = None) -> Any:
    df = read_df(sql, params)
    return df.iloc[0, 0] if not df.empty else 0


@st.cache_data(ttl=3600)
def table_columns(table: str, schema: str = "public") -> List[str]:
    q = """
    select column_name
    from information_schema.columns
    where table_schema = :schema and table_name = :table
    """
    df = read_df(q, {"schema": schema, "table": table})
    return df["column_name"].tolist() if not df.empty else []


def pick_col(cols: List[str], candidates: List[str]) -> Optional[str]:
    for c in candidates:
        if c in cols:
            return c
    return None


def safe_warning(msg: str):
    st.warning(msg, icon="⚠️")


def fmt_int(n: Any) -> str:
    try:
        return f"{int(n):,}".replace(",", ".")
    except Exception:
        return "0"


def fmt_money(n: Any) -> str:
    try:
        v = float(n or 0)
        s = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        return f"R$ {s}"
    except Exception:
        return "R$ 0,00"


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

def apply_money_axis(fig, axis: str = "x"):
    if axis == "x":
        fig.update_xaxes(tickprefix="R$ ", tickformat=",.2f")
    else:
        fig.update_yaxes(tickprefix="R$ ", tickformat=",.2f")
    return fig


def build_city_join() -> str:
    return """
    left join cliente_servico_endereco cse on cse.id_cliente_servico = cs.id_cliente_servico
    left join endereco_numero en on en.id_endereco_numero = cse.id_endereco_numero
    left join cidade ci on ci.id_cidade = en.id_cidade
    """


# =========================
# Descoberta de colunas
# =========================
fat_cols = table_columns("fatura")
cs_cols = table_columns("cliente_servico")
sv_cols = table_columns("servico")
cl_cols = table_columns("cliente")

FAT_VALOR = pick_col(fat_cols, ["valor", "valor_original"])
FAT_DT_VENC = pick_col(fat_cols, ["data_vencimento"])
FAT_DT_PAG = pick_col(fat_cols, ["data_pagamento", "data_credito"])
FAT_ID_CS = pick_col(fat_cols, ["id_cliente_servico"])
FAT_ATIVO = pick_col(fat_cols, ["ativo"])
FAT_DT_CANCEL = pick_col(fat_cols, ["data_cancelamento"])

CS_ID = pick_col(cs_cols, ["id_cliente_servico"])
CS_ID_CLIENTE = pick_col(cs_cols, ["id_cliente"])
CS_ID_SERVICO = pick_col(cs_cols, ["id_servico"])

SV_ID = pick_col(sv_cols, ["id_servico"])
SV_DESC = pick_col(sv_cols, ["nome_exibicao", "descricao"])
SV_DESC_EXPR = None
SV_DESC_EXPR_NO_ALIAS = None
if "nome_exibicao" in sv_cols and "descricao" in sv_cols:
    SV_DESC_EXPR = "coalesce(nullif(s.nome_exibicao,''), s.descricao)"
    SV_DESC_EXPR_NO_ALIAS = "coalesce(nullif(nome_exibicao,''), descricao)"
elif "descricao" in sv_cols:
    SV_DESC_EXPR = "s.descricao"
    SV_DESC_EXPR_NO_ALIAS = "descricao"
elif "nome_exibicao" in sv_cols:
    SV_DESC_EXPR = "s.nome_exibicao"
    SV_DESC_EXPR_NO_ALIAS = "nome_exibicao"

CL_ID = pick_col(cl_cols, ["id_cliente"])
CL_TP = pick_col(cl_cols, ["tipo_pessoa"])

join_servico = ""
if SV_ID and CS_ID_SERVICO:
    join_servico = f"left join servico s on s.{SV_ID} = cs.{CS_ID_SERVICO}"
else:
    join_servico = "left join (select null::int as id_servico, null::text as descricao, null::text as nome_exibicao) s on 1=0"


# =========================
# Filtros
# =========================
if not FAT_DT_VENC or not FAT_VALOR or not FAT_ID_CS:
    safe_warning("Não encontrei colunas suficientes em fatura (preciso de data_vencimento, valor e id_cliente_servico).")
    st.stop()

q_anos = f"""
select distinct extract(year from f.{FAT_DT_VENC})::int as ano
from fatura f
where f.{FAT_DT_VENC} is not null
order by ano desc
"""
anos = read_df(q_anos)["ano"].dropna().astype(int).tolist()

if not anos:
    safe_warning("Não encontrei anos com dados em fatura.")
    st.stop()

meses = [
    ("Todos", None),
    ("jan", 1), ("fev", 2), ("mar", 3), ("abr", 4), ("mai", 5), ("jun", 6),
    ("jul", 7), ("ago", 8), ("set", 9), ("out", 10), ("nov", 11), ("dez", 12),
]

f1, f2, f3, f4, f5, f6 = st.columns([1, 1, 1.5, 2, 1, 1])

with f1:
    current_year = datetime.now().year
    year_index = anos.index(current_year) if current_year in anos else 0
    ano_sel = st.selectbox("Ano", anos, index=year_index)

with f2:
    current_month = datetime.now().month
    month_labels = [m[0] for m in meses]
    default_month_label = meses[current_month][0] if 1 <= current_month <= 12 else "Todos"
    month_index = month_labels.index(default_month_label) if default_month_label in month_labels else 0
    mes_sel_label = st.selectbox("Mês", month_labels, index=month_index)
    mes_sel = dict(meses)[mes_sel_label]

with f3:
    q_cidades = """
    select distinct ci.nome as cidade
    from cidade ci
    order by ci.nome
    """
    cidades = ["Todos"] + read_df(q_cidades)["cidade"].tolist()
    cidade_sel = st.selectbox("Cidade", cidades, index=0)

with f4:
    if SV_ID and SV_DESC_EXPR_NO_ALIAS:
        q_planos = f"""
        select {SV_ID} as id, {SV_DESC_EXPR_NO_ALIAS}::text as nome
        from servico
        order by 2
        """
        df_planos = read_df(q_planos)
        planos = [("Todos", None)] + list(zip(df_planos["nome"], df_planos["id"]))
    else:
        planos = [("Todos", None)]
    plano_sel_label = st.selectbox("Plano", [p[0] for p in planos], index=0)
    plano_sel = dict(planos)[plano_sel_label]

with f5:
    tipo_pessoa_sel = st.selectbox("Tipo Pessoa", ["Todos", "Física", "Jurídica"], index=0)

with f6:
    fonte_sel = st.selectbox("Fonte", ["Mensalidade (Serviços Ativos)", "Faturas"], index=0)

metric_sel = st.selectbox("Exibir Valor", ["Total", "Recebido", "Em Aberto"], index=0)

somente_ativas = False
if fonte_sel == "Faturas":
    somente_ativas = st.checkbox("Somente ativas", value=False)
else:
    crescimento_pct = st.slider("Crescimento anual (%)", min_value=-5.0, max_value=5.0, value=1.0, step=0.5)

params: Dict[str, Any] = {"ano": int(ano_sel)}
where_city = ""
where_plan = ""
where_tp = ""
where_mes = ""

if cidade_sel != "Todos":
    where_city = "and ci.nome = :cidade"
    params["cidade"] = cidade_sel

if plano_sel is not None:
    where_plan = "and cs.id_servico = :plano"
    params["plano"] = int(plano_sel)

if tipo_pessoa_sel == "Física":
    where_tp = "and c.tipo_pessoa = 'F'"
elif tipo_pessoa_sel == "Jurídica":
    where_tp = "and c.tipo_pessoa = 'J'"

if mes_sel:
    where_mes = "and extract(month from f.{FAT_DT_VENC}) = :mes".format(FAT_DT_VENC=FAT_DT_VENC)
    params["mes"] = int(mes_sel)

where_ativo = ""
if somente_ativas:
    if FAT_ATIVO:
        where_ativo = "and f.{FAT_ATIVO} = true".format(FAT_ATIVO=FAT_ATIVO)
    if FAT_DT_CANCEL:
        where_ativo += " and f.{FAT_DT_CANCEL} is null".format(FAT_DT_CANCEL=FAT_DT_CANCEL)

base_from = f"""
with base as (
  select distinct on (f.{pick_col(fat_cols, ['id_fatura']) or 'id_fatura'})
    f.{pick_col(fat_cols, ['id_fatura']) or 'id_fatura'} as id_fatura,
    f.{FAT_VALOR} as valor,
    f.{FAT_DT_VENC} as data_vencimento,
    {f"f.{FAT_DT_PAG} as data_pagamento," if FAT_DT_PAG else "null::date as data_pagamento,"}
    {f"f.{FAT_DT_CANCEL} as data_cancelamento," if FAT_DT_CANCEL else "null::date as data_cancelamento,"}
    {f"f.{FAT_ATIVO} as ativo," if FAT_ATIVO else "null::boolean as ativo,"}
    cs.{CS_ID} as id_cliente_servico,
    cs.{CS_ID_SERVICO} as id_servico,
    c.{CL_TP} as tipo_pessoa,
    ci.nome as cidade
  from fatura f
  join cliente_servico cs on cs.{CS_ID} = f.{FAT_ID_CS}
  join cliente c on c.{CL_ID} = cs.{CS_ID_CLIENTE}
  {build_city_join()}
  order by f.{pick_col(fat_cols, ['id_fatura']) or 'id_fatura'}, cse.id_cliente_servico_endereco
)
"""

base_where = f"""
from base b
where 1=1
  and b.data_vencimento is not null
  and extract(year from b.data_vencimento) = :ano
  {where_mes.replace(f"f.{FAT_DT_VENC}", "b.data_vencimento")}
  {where_city.replace("ci.nome", "b.cidade")}
  {where_plan.replace("cs.id_servico", "b.id_servico")}
  {where_tp.replace("c.tipo_pessoa", "b.tipo_pessoa")}
  {where_ativo.replace(f"f.{FAT_ATIVO}", "b.ativo").replace(f"f.{FAT_DT_CANCEL}", "b.data_cancelamento")}
"""


# =========================
# KPIs
# =========================
kpi_cols = st.columns([1, 1, 1, 1, 1])

q_valor = ""
q_serv = ""
q_pago = ""

if fonte_sel == "Mensalidade (Serviços Ativos)":
    # ids habilitados
    status_df = read_df("select id_servico_status, descricao from servico_status")
    hab_ids = status_df[
        status_df["descricao"].str.contains("habilitado", case=False, na=False)
    ]["id_servico_status"].tolist()
    params["hab_ids"] = hab_ids or [0]

    dt_ini = None
    dt_fim = None
    if mes_sel:
        params["mes"] = int(mes_sel)
        params["dt_ini"] = "make_date(:ano, :mes, 1)"
        params["dt_fim"] = "make_date(:ano, :mes, 1) + interval '1 month'"
    else:
        params["dt_ini"] = "make_date(:ano, 1, 1)"
        params["dt_fim"] = "make_date(:ano, 12, 31) + interval '1 day'"

    q_base_m = f"""
    with base as (
      select distinct on (cs.id_cliente_servico)
        cs.id_cliente_servico,
        cs.id_servico,
        cs.valor,
        c.tipo_pessoa,
        ci.nome as cidade,
        v.dia_vencimento
      from cliente_servico cs
      join cliente c on c.id_cliente = cs.id_cliente
      left join vencimento v on v.id_vencimento = cs.id_vencimento
      left join cliente_servico_endereco cse on cse.id_cliente_servico = cs.id_cliente_servico
      left join endereco_numero en on en.id_endereco_numero = cse.id_endereco_numero
      left join cidade ci on ci.id_cidade = en.id_cidade
      where cs.id_servico_status = any(:hab_ids)
        and (cs.data_cancelamento is null or cs.data_cancelamento >= {params['dt_ini']})
        and (cs.data_habilitacao is null or cs.data_habilitacao < {params['dt_fim']})
      order by cs.id_cliente_servico, cse.id_cliente_servico_endereco
    )
    """

    q_base_where_m = f"""
    from base b
    where 1=1
      {where_city.replace("ci.nome", "b.cidade")}
      {where_plan.replace("cs.id_servico", "b.id_servico")}
      {where_tp.replace("c.tipo_pessoa", "b.tipo_pessoa")}
    """

    q_valor = q_base_m + f"""
    select coalesce(sum(b.valor), 0) as total
    {q_base_where_m}
    """

    q_serv = q_base_m + f"""
    select count(*) as total
    {q_base_where_m}
    """

    q_pago = q_base_m + f"""
    select coalesce(sum(case when cb.id_cliente_servico is not null then b.valor else 0 end), 0) as total
    from base b
    left join (
      select distinct id_cliente_servico
      from cobranca
      where data_vencimento >= {params['dt_ini']}
        and data_vencimento < {params['dt_fim']}
        and data_pagamento is not null
    ) cb on cb.id_cliente_servico = b.id_cliente_servico
    where 1=1
      {where_city.replace("ci.nome", "b.cidade")}
      {where_plan.replace("cs.id_servico", "b.id_servico")}
      {where_tp.replace("c.tipo_pessoa", "b.tipo_pessoa")}
    """
else:
    q_valor = base_from + f"""
    select coalesce(sum(b.valor), 0) as total
    {base_where}
    """

    q_serv = base_from + f"""
    select count(distinct b.id_cliente_servico) as total
    {base_where}
    """

    q_pago = None
    if FAT_DT_PAG:
        q_pago = base_from + f"""
        select coalesce(sum(case when b.data_pagamento is not null then b.valor else 0 end), 0) as total
        {base_where}
        """

valor_total = read_scalar(q_valor, params)
serv_total = read_scalar(q_serv, params)
valor_pago = read_scalar(q_pago, params) if q_pago else 0
valor_aberto = (float(valor_total or 0) - float(valor_pago or 0)) if q_pago else 0

if metric_sel == "Recebido":
    valor_total = valor_pago
elif metric_sel == "Em Aberto":
    valor_total = valor_aberto

with kpi_cols[0]:
    st.metric("Valor Faturamento", fmt_money(valor_total))
with kpi_cols[1]:
    st.metric("Total Serviços", fmt_int(serv_total))
with kpi_cols[2]:
    st.metric("Valor Pago", fmt_money(valor_pago))
with kpi_cols[3]:
    st.metric("Em Aberto", fmt_money(valor_aberto))
with kpi_cols[4]:
    st.metric("Ticket Médio", fmt_money(float(valor_total or 0) / float(serv_total or 1)))

st.divider()


# =========================
# Gráficos (topo)
# =========================
g1, g2, g3 = st.columns([1.2, 1.2, 1.2])

with g1:
    st.subheader("Faturamento por Cidade (TOP 10)")
    if fonte_sel == "Mensalidade (Serviços Ativos)":
        q_city = q_base_m + f"""
        select
          coalesce(b.cidade, 'Não informado') as cidade,
          sum(b.valor) as valor
        {q_base_where_m}
        group by 1
        order by valor desc
        limit 10
        """
    else:
        q_city = base_from + f"""
        select
          coalesce(b.cidade, 'Não informado') as cidade,
          sum(b.valor) as valor
        {base_where}
        group by 1
        order by valor desc
        limit 10
        """
    df_city = read_df(q_city, params)
    if not df_city.empty:
        fig = px.bar(df_city, y="cidade", x="valor", orientation="h", text="valor")
        fig.update_layout(yaxis=dict(autorange="reversed"))
        fig.update_traces(
            texttemplate="R$ %{text:,.2f}",
            textposition="outside",
            hovertemplate="Cidade=%{y}<br>Valor=R$ %{x:,.2f}<extra></extra>",
        )
        apply_fig_style(fig)
        apply_money_axis(fig, axis="x")
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Sem dados para o filtro atual.")

with g2:
    st.subheader("Faturamento por Plano (TOP 10)")
    if SV_DESC_EXPR:
        if fonte_sel == "Mensalidade (Serviços Ativos)":
            q_plano = q_base_m + f"""
            select
              coalesce({SV_DESC_EXPR}::text, 'Não informado') as plano,
              sum(b.valor) as valor
            from base b
            left join servico s on s.{SV_ID} = b.id_servico
            {q_base_where_m.replace("from base b", "")}
            group by 1
            order by valor desc
            limit 10
            """
        else:
            q_plano = base_from + f"""
            select
              coalesce({SV_DESC_EXPR}::text, 'Não informado') as plano,
              sum(b.valor) as valor
            from base b
            left join servico s on s.{SV_ID} = b.id_servico
            {base_where.replace("from base b", "")}
            group by 1
            order by valor desc
            limit 10
            """
        df_plano = read_df(q_plano, params)
        if not df_plano.empty:
            fig = px.bar(df_plano, y="plano", x="valor", orientation="h", text="valor")
            fig.update_layout(yaxis=dict(autorange="reversed"))
            fig.update_traces(
                texttemplate="R$ %{text:,.2f}",
                textposition="outside",
                hovertemplate="Plano=%{y}<br>Valor=R$ %{x:,.2f}<extra></extra>",
            )
            apply_fig_style(fig)
            apply_money_axis(fig, axis="x")
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Sem dados para o filtro atual.")
    else:
        st.info("Não encontrei coluna de descrição em servico.")

with g3:
    st.subheader("Faturamento por Dia de Vencimento")
    if fonte_sel == "Mensalidade (Serviços Ativos)":
        q_dia = q_base_m + f"""
        select
          b.dia_vencimento as dia,
          sum(b.valor) as valor
        {q_base_where_m}
        group by 1
        order by valor desc
        limit 15
        """
    else:
        q_dia = base_from + f"""
        select
          extract(day from b.data_vencimento)::int as dia,
          sum(b.valor) as valor
        {base_where}
        group by 1
        order by valor desc
        limit 15
        """
    df_dia = read_df(q_dia, params)
    if not df_dia.empty:
        fig = px.bar(df_dia, y="dia", x="valor", orientation="h", text="valor")
        fig.update_layout(yaxis=dict(autorange="reversed"))
        fig.update_traces(
            texttemplate="R$ %{text:,.2f}",
            textposition="outside",
            hovertemplate="Dia=%{y}<br>Valor=R$ %{x:,.2f}<extra></extra>",
        )
        apply_fig_style(fig)
        apply_money_axis(fig, axis="x")
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Sem dados para o filtro atual.")

st.divider()


# =========================
# Serie mensal + previsao
# =========================
st.subheader("Faturamento mês a mês e Previsão (próximos 6 meses)")

mes_map = {
    1: "jan", 2: "fev", 3: "mar", 4: "abr", 5: "mai", 6: "jun",
    7: "jul", 8: "ago", 9: "set", 10: "out", 11: "nov", 12: "dez",
}

base_from_no_month = base_from
base_where_no_month = f"""
from base b
where 1=1
  and b.data_vencimento is not null
  and extract(year from b.data_vencimento) = :ano
  {where_city.replace("ci.nome", "b.cidade")}
  {where_plan.replace("cs.id_servico", "b.id_servico")}
  {where_tp.replace("c.tipo_pessoa", "b.tipo_pessoa")}
  {where_ativo.replace(f"f.{FAT_ATIVO}", "b.ativo").replace(f"f.{FAT_DT_CANCEL}", "b.data_cancelamento")}
"""

if fonte_sel == "Mensalidade (Serviços Ativos)":
    df_m = pd.DataFrame({"mes": list(range(1, 13))})
    # sazonalidade baseada no ano anterior (cobranca)
    params["ano_prev"] = int(ano_sel) - 1
    q_sazonal = """
    select
      extract(month from cb.data_vencimento)::int as mes,
      sum(cb.valor) as valor
    from cobranca cb
    where cb.data_vencimento >= make_date(:ano_prev,1,1)
      and cb.data_vencimento < make_date(:ano_prev,12,31) + interval '1 day'
    group by 1
    """
    df_s = read_df(q_sazonal, params)
    if not df_s.empty and df_s["valor"].sum() > 0:
        # razao mensal baseada na media do ano anterior
        avg_prev = float(df_s["valor"].mean())
        if avg_prev > 0:
            df_s["ratio"] = df_s["valor"] / avg_prev
        else:
            df_s["ratio"] = 1.0
        df_m = df_m.merge(df_s[["mes", "ratio"]], on="mes", how="left")
        df_m["ratio"] = df_m["ratio"].fillna(1.0)
    else:
        df_m["ratio"] = 1.0

    # valores reais do ano atual (fatura)
    q_real = """
    select
      extract(month from f.data_vencimento)::int as mes,
      sum(f.valor) as total,
      sum(case when f.data_pagamento is not null then coalesce(f.valor_pago, f.valor) else 0 end) as recebido
    from fatura f
    join cliente_servico cs on cs.id_cliente_servico = f.id_cliente_servico
    join cliente c on c.id_cliente = cs.id_cliente
    where f.data_vencimento >= make_date(:ano,1,1)
      and f.data_vencimento < make_date(:ano,12,31) + interval '1 day'
      and f.ativo = true
      {where_city}
      {where_plan}
      {where_tp}
    group by 1
    """
    q_real = q_real.format(
        where_city=(
            "and exists (select 1 from cliente_servico_endereco cse "
            "join endereco_numero en on en.id_endereco_numero = cse.id_endereco_numero "
            "join cidade ci on ci.id_cidade = en.id_cidade "
            "where cse.id_cliente_servico = cs.id_cliente_servico "
            "and ci.nome = :cidade)"
            if where_city else ""
        ),
        where_plan=("and cs.id_servico = :plano" if where_plan else ""),
        where_tp=("and c.tipo_pessoa = :tipo_pessoa" if where_tp else ""),
    )
    df_real = read_df(q_real, params)
    if not df_real.empty:
        if metric_sel == "Recebido":
            df_real["valor_base"] = df_real["recebido"]
        elif metric_sel == "Em Aberto":
            df_real["valor_base"] = df_real["total"] - df_real["recebido"]
        else:
            df_real["valor_base"] = df_real["total"]
    else:
        df_real = pd.DataFrame({"mes": [], "valor_base": []})

    df_m = df_m.merge(df_real[["mes", "valor_base"]], on="mes", how="left")

    # usa mês real quando existe; projeta futuro com base no último mês real
    if not df_real.empty:
        last_real = df_real.sort_values("mes").iloc[-1]
        anchor_val = float(last_real["valor_base"] or 0)
        df_m["valor_proj"] = anchor_val * df_m["ratio"]
        df_m["valor"] = df_m["valor_base"].fillna(df_m["valor_proj"])
    else:
        df_m["valor"] = float(valor_total or 0) * df_m["ratio"]
else:
    q_mensal = base_from_no_month + f"""
    select
      m.mes,
      coalesce(x.valor, 0) as valor
    from (select generate_series(1,12) as mes) m
    left join (
      select extract(month from b.data_vencimento)::int as mes,
             sum(b.valor) as valor
      {base_where_no_month}
      group by 1
    ) x on x.mes = m.mes
    order by m.mes
    """
    df_m = read_df(q_mensal, params)
df_m["mes_nome"] = df_m["mes"].map(mes_map)

# Previsao
if fonte_sel == "Mensalidade (Serviços Ativos)":
    avg_recent = float(valor_total or 0)
    growth = (crescimento_pct or 0) / 100.0
else:
    recent = df_m["valor"].tail(3).replace(0, pd.NA).dropna()
    avg_recent = float(recent.mean()) if not recent.empty else 0.0
    growth = 0.0

future_months = []
if avg_recent > 0:
    base_year = int(ano_sel)
    base_month = 12
    for i in range(1, 7):
        m = base_month + i
        y = base_year + (m - 1) // 12
        mm = ((m - 1) % 12) + 1
        future_months.append({
            "ano": y,
            "mes": mm,
            "valor": avg_recent * ((1 + growth) ** i),
        })

df_hist = df_m.copy()
df_hist["ano"] = int(ano_sel)
df_hist["label"] = df_hist["mes"].apply(lambda x: f"{mes_map.get(x, x)} {ano_sel}")

df_future = pd.DataFrame(future_months)
if not df_future.empty:
    df_future["label"] = df_future.apply(lambda r: f"{mes_map.get(r['mes'], r['mes'])} {r['ano']}", axis=1)

fig = px.line(df_hist, x="label", y="valor", markers=True, title=None)
fig.update_traces(name="Faturamento", line=dict(color="#8bbf7a"))

if not df_future.empty:
    fig2 = px.line(df_future, x="label", y="valor", markers=True)
    for t in fig2.data:
        t.name = "Previsao"
        t.line = dict(color="#e0c86e", dash="dot")
        fig.add_trace(t)

apply_fig_style(fig, height=420)
apply_money_axis(fig, axis="y")
st.plotly_chart(fig, use_container_width=True)

st.caption("Read-only | Fonte: fatura + cliente_servico + servico + cliente + cidade.")
