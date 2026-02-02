from datetime import datetime

import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import text

from db import get_engine
from queries import (
    Q_LIST_STATUS, Q_LIST_CIDADES, Q_LIST_PLANOS,
    Q_KPI_ATIVOS, Q_KPI_CANCEL_MES_FILTRO, Q_KPI_HABILITADOS,
    Q_CIDADE_RESUMO, Q_STATUS_DISTRIB, Q_TOP_VENDEDORES, Q_SERIE_MENSAL
)
from ui import fmt_int, fmt_money

st.set_page_config(page_title="Serviços", layout="wide")

st.title("SERVIÇOS")
st.caption(f"Atualizado em: {datetime.now():%d/%m/%Y %H:%M}")

engine = get_engine()

@st.cache_data(ttl=300)
def load_options():
    with engine.connect() as conn:
        status = pd.read_sql(text(Q_LIST_STATUS), conn)
        cidades = pd.read_sql(text(Q_LIST_CIDADES), conn)
        planos = pd.read_sql(text(Q_LIST_PLANOS), conn)
    return status, cidades, planos

status_df, cidades_df, planos_df = load_options()

# ----- Filtros topo -----
f1, f2, f3, f4 = st.columns([1.2, 1.2, 1.6, 1])

with f1:
    status_opt = st.selectbox(
        "Status do Serviço",
        options=[None] + status_df["id_servico_status"].tolist(),
        format_func=lambda x: "Todos" if x is None else status_df.loc[status_df["id_servico_status"] == x, "descricao"].values[0]
    )

with f2:
    cidade_opt = st.selectbox(
        "Cidade",
        options=[None] + cidades_df["id_cidade"].tolist(),
        format_func=lambda x: "Todas" if x is None else cidades_df.loc[cidades_df["id_cidade"] == x, "nome"].values[0]
    )

with f3:
    plano_opt = st.selectbox(
        "Plano (Serviço)",
        options=[None] + planos_df["id_servico"].tolist(),
        format_func=lambda x: "Todos" if x is None else planos_df.loc[planos_df["id_servico"] == x, "plano"].values[0]
    )

with f4:
    tipo_pessoa_opt = st.selectbox(
        "Tipo Pessoa",
        options=[None, "F", "J"],
        format_func=lambda x: "Todos" if x is None else ("Física" if x == "F" else "Jurídica")
    )

params = {
    "status_id": status_opt,
    "cidade_id": cidade_opt,
    "servico_id": plano_opt,
    "tipo_pessoa": tipo_pessoa_opt,
}

# ----- Helpers visuais -----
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

# ----- KPIs -----
col1, col2, col3, col4 = st.columns(4)

status_habilitado_ids = status_df[
    status_df["descricao"].str.contains("habilitado", case=False, na=False)
]["id_servico_status"].tolist()

with engine.connect() as conn:
    servicos_ativos = conn.execute(text(Q_KPI_ATIVOS), params).scalar()
    cancel_mes = conn.execute(text(Q_KPI_CANCEL_MES_FILTRO), params).scalar()
    servicos_habilitados = conn.execute(
        text(Q_KPI_HABILITADOS),
        {
            "status_ids": status_habilitado_ids or [0],
            "cidade_id": cidade_opt,
            "servico_id": plano_opt,
            "tipo_pessoa": tipo_pessoa_opt,
        },
    ).scalar()

col1.metric("Serviços Ativos", fmt_int(servicos_ativos))
col2.metric("Serviços Habilitados", fmt_int(servicos_habilitados))
col3.metric("Cancelamentos (30d)", fmt_int(cancel_mes))
col4.metric("VPN/DB", "Conectado ✅")

st.divider()

# ----- Cidade resumo (tabela + gráfico) -----
df_cidade = pd.read_sql(text(Q_CIDADE_RESUMO), engine, params=params)

# Ajustes de format na tabela
df_tab = df_cidade.copy()
df_tab["valor_servicos"] = df_tab["valor_servicos"].apply(fmt_money)
df_tab["ticket_medio"] = df_tab["ticket_medio"].apply(fmt_money)

left, right = st.columns([1.2, 1])

with left:
    st.subheader("Total de Serviços Habilitados por Cidade / Ticket Médio / Valor")
    st.dataframe(df_tab, use_container_width=True, hide_index=True)

with right:
    st.subheader("Top Cidades (por Total)")
    fig_city = px.bar(df_cidade.head(10), x="total_servicos", y="cidade", orientation="h")
    fig_city.update_layout(yaxis=dict(autorange="reversed"))
    apply_fig_style(fig_city)
    st.plotly_chart(fig_city, use_container_width=True)

st.divider()

# ----- Distribuição por Status + Top vendedores -----
colA, colB = st.columns([1, 1])

with colA:
    st.subheader("Total de Serviços por Status do Serviço")
    df_status = pd.read_sql(text(Q_STATUS_DISTRIB), engine, params=params)
    fig_status = px.bar(df_status, x="total", y="status", orientation="h")
    fig_status.update_layout(yaxis=dict(autorange="reversed"))
    apply_fig_style(fig_status)
    st.plotly_chart(fig_status, use_container_width=True)

with colB:
    st.subheader("Total de Serviços por Vendedor (Top 15)")
    df_vend = pd.read_sql(text(Q_TOP_VENDEDORES), engine, params=params)
    fig_v = px.bar(df_vend, x="total", y="vendedor", orientation="h")
    fig_v.update_layout(yaxis=dict(autorange="reversed"))
    apply_fig_style(fig_v)
    st.plotly_chart(fig_v, use_container_width=True)

st.divider()

# ----- Série mensal (novos x cancelados) -----
st.subheader("Novos x Cancelados (mensal) – últimos 18 meses")
df_m = pd.read_sql(text(Q_SERIE_MENSAL), engine, params=params)

df_m_long = df_m.melt(id_vars=["mes"], value_vars=["novos", "cancelados"], var_name="tipo", value_name="qtd")
fig_m = px.line(df_m_long, x="mes", y="qtd", color="tipo", markers=True)
apply_fig_style(fig_m, height=360)
st.plotly_chart(fig_m, use_container_width=True)

st.caption("Read-only. Consultas baseadas no mapeamento: cliente_servico + servico_status + cidade/endereço + cliente + servico.")
