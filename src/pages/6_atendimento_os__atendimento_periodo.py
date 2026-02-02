import sys
from pathlib import Path
from typing import Optional, Dict, Any, List
from datetime import datetime, date, timedelta

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))

import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import text

from db import get_engine

st.set_page_config(page_title="Atendimento Periodo", layout="wide")

engine = get_engine()

st.title("Atendimento Periodo")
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


def fmt_int(n: Any) -> str:
    try:
        return f"{int(n):,}".replace(",", ".")
    except Exception:
        return "0"


def fmt_float(n: Any, digits: int = 2) -> str:
    try:
        v = float(n or 0)
        s = f"{v:,.{digits}f}".replace(",", "X").replace(".", ",").replace("X", ".")
        return s
    except Exception:
        return "0,00"


# =========================
# Colunas
# =========================
at_cols = table_columns("atendimento")
AT_ID = pick_col(at_cols, ["id_atendimento", "id", "atendimento_id"])
AT_DT_ABERT = pick_col(at_cols, ["data_cadastro", "data_abertura", "dt_abertura", "data_inicio", "inicio", "created_at"])
AT_DT_FIM = pick_col(at_cols, ["data_fechamento", "dt_fechamento", "data_encerramento", "dt_encerramento", "data_finalizacao", "finalizado_em", "closed_at"])
AT_TIPO = pick_col(at_cols, ["id_tipo_atendimento"])
AT_STATUS = pick_col(at_cols, ["id_atendimento_status"])
AT_MOTIVO_F = pick_col(at_cols, ["id_motivo_fechamento_atendimento"])
AT_ID_CLIENTE = pick_col(at_cols, ["id_cliente"])
AT_ID_CLIENTE_SERVICO = pick_col(at_cols, ["id_cliente_servico"])

# vinculo OS
AT_ID_OS = pick_col(at_cols, ["id_ordem_servico", "ordem_servico_id"])
os_cols = table_columns("ordem_servico")
OS_ID = pick_col(os_cols, ["id_ordem_servico", "id", "ordem_servico_id"])
OS_ID_AT = pick_col(os_cols, ["id_atendimento"])

# tabelas de referencia
HAS_TA = len(table_columns("tipo_atendimento")) > 0
HAS_MFA = len(table_columns("motivo_fechamento_atendimento")) > 0
HAS_USERS = len(table_columns("users")) > 0
HAS_STATUS = len(table_columns("atendimento_status")) > 0

# cidade
cse_cols = table_columns("cliente_servico_endereco")
en_cols = table_columns("endereco_numero")
ci_cols = table_columns("cidade")
ce_cols = table_columns("cliente_endereco_numero")

HAS_CSE = len(cse_cols) > 0
HAS_CE = len(ce_cols) > 0
HAS_EN = len(en_cols) > 0
HAS_CI = len(ci_cols) > 0


def build_city_join(prefix: str, id_cliente_col: Optional[str], id_cliente_servico_col: Optional[str]) -> str:
    joins = []
    joins.append("left join cliente c on c.id_cliente = {id_cliente_expr}".format(
        id_cliente_expr=(f"{prefix}.{id_cliente_col}" if id_cliente_col else "null")
    ))

    if not id_cliente_col and id_cliente_servico_col:
        joins[-1] = f"""
        left join cliente_servico cs on cs.id_cliente_servico = {prefix}.{id_cliente_servico_col}
        left join cliente c on c.id_cliente = cs.id_cliente
        """

    if HAS_CSE and HAS_EN and HAS_CI:
        if id_cliente_servico_col:
            joins.append(f"""
            left join cliente_servico_endereco cse on cse.id_cliente_servico = {prefix}.{id_cliente_servico_col}
            """)
        else:
            joins.append("left join cliente_servico_endereco cse on 1=0")
        joins.append("""
        left join endereco_numero en on en.id_endereco_numero = cse.id_endereco_numero
        left join cidade ci on ci.id_cidade = en.id_cidade
        """)
    elif HAS_CE and HAS_EN and HAS_CI:
        joins.append("""
        left join cliente_endereco_numero cen on cen.id_cliente = c.id_cliente
        left join endereco_numero en on en.id_endereco_numero = cen.id_endereco_numero
        left join cidade ci on ci.id_cidade = en.id_cidade
        """)
    else:
        joins.append("left join (select null::text as nome, null::int as id_cidade) ci on 1=0")

    return "\n".join(joins)


# =========================
# Filtros
# =========================
if not AT_DT_ABERT and not AT_DT_FIM:
    st.warning("Nao encontrei coluna de data em atendimento.")
    st.stop()

f1, f2, f3, f4 = st.columns([1.2, 1.2, 2, 1.2])

with f1:
    base_sel = st.selectbox("Base", ["Data de Abertura", "Data de Encerramento"], index=0)
    date_col = AT_DT_ABERT if base_sel == "Data de Abertura" else AT_DT_FIM

with f2:
    hoje = date.today()
    dt_ini = st.date_input("Data inicio", hoje - timedelta(days=30))

with f3:
    dt_fim = st.date_input("Data fim", hoje)

with f4:
    tipo_pessoa_sel = st.selectbox("Tipo Pessoa", ["Todos", "Física", "Jurídica"], index=0)

params: Dict[str, Any] = {
    "dt_ini": dt_ini,
    "dt_fim": dt_fim,
}

where_tp = ""
if tipo_pessoa_sel == "Física":
    where_tp = "and c.tipo_pessoa = 'F'"
elif tipo_pessoa_sel == "Jurídica":
    where_tp = "and c.tipo_pessoa = 'J'"

join_at = build_city_join("a", AT_ID_CLIENTE, AT_ID_CLIENTE_SERVICO)
join_at += """
left join tipo_atendimento ta on ta.id_tipo_atendimento = a.{at_tipo}
left join motivo_fechamento_atendimento mfa on mfa.id_motivo_fechamento_atendimento = a.{at_motivo}
""".format(
    at_tipo=AT_TIPO or "null",
    at_motivo=AT_MOTIVO_F or "null",
)

where_period = f"and a.{date_col}::date between :dt_ini and :dt_fim"

base_where = f"""
where 1=1
  {where_period}
  {where_tp}
"""


# =========================
# Cards principais
# =========================
q_total = f"""
select count(*) as qtd
from atendimento a
{join_at}
{base_where}
"""

q_abertos = f"""
select count(*) as qtd
from atendimento a
{join_at}
where 1=1
  and a.{AT_DT_ABERT or date_col}::date between :dt_ini and :dt_fim
  {where_tp}
"""

q_enc = f"""
select count(*) as qtd
from atendimento a
{join_at}
where 1=1
  and a.{AT_DT_FIM or date_col} is not null
  and a.{AT_DT_FIM or date_col}::date between :dt_ini and :dt_fim
  {where_tp}
"""

q_tma = f"""
select coalesce(avg(extract(epoch from (a.{AT_DT_FIM or date_col} - a.{AT_DT_ABERT or date_col})) / 3600.0), 0) as tma_h
from atendimento a
{join_at}
where 1=1
  and a.{AT_DT_ABERT or date_col} is not null
  and a.{AT_DT_FIM or date_col} is not null
  and a.{AT_DT_FIM or date_col}::date between :dt_ini and :dt_fim
  {where_tp}
"""

q_com_os = None
if AT_ID and OS_ID_AT:
    q_com_os = f"""
    select count(distinct a.{AT_ID}) as qtd
    from atendimento a
    left join ordem_servico o on o.{OS_ID_AT} = a.{AT_ID}
    {join_at}
    {base_where}
      and o.{OS_ID} is not null
    """

total = int(read_scalar(q_total, params))
abertos = int(read_scalar(q_abertos, params))
encerrados = int(read_scalar(q_enc, params))
tma = float(read_scalar(q_tma, params))
com_os = int(read_scalar(q_com_os, params)) if q_com_os else 0
sem_os = max(total - com_os, 0) if q_com_os else 0

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Total de Atendimentos", fmt_int(total))
if q_com_os:
    k2.metric("Com O.S", fmt_int(com_os))
else:
    k2.metric("Com O.S", "—")
k3.metric("Total Aberto", fmt_int(abertos))
k4.metric("Total Encerrado", fmt_int(encerrados))
k5.metric("TMA (h)", fmt_float(tma))

st.divider()


# =========================
# Status / Processo / Operador
# =========================
left, mid, right = st.columns([1, 1, 1])

with left:
    st.subheader("Atendimentos por Status")
    if HAS_STATUS and AT_STATUS:
        q_status = f"""
        select coalesce(ast.descricao, 'Nao informado') as status, count(*) as qtd
        from atendimento a
        left join atendimento_status ast on ast.id_atendimento_status = a.{AT_STATUS}
        {join_at}
        {base_where}
        group by 1
        order by qtd desc
        limit 15
        """
        df = read_df(q_status, params)
        if not df.empty:
            fig = px.bar(df, y="status", x="qtd", orientation="h")
            fig.update_layout(yaxis=dict(autorange="reversed"))
            apply_fig_style(fig)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Sem dados.")
    else:
        st.info("Sem status.")

with mid:
    st.subheader("Atendimentos por Processo")
    if HAS_TA:
        q_proc = f"""
        select coalesce(ta.descricao, 'Nao informado') as processo, count(*) as qtd
        from atendimento a
        {join_at}
        {base_where}
        group by 1
        order by qtd desc
        limit 15
        """
        df = read_df(q_proc, params)
        if not df.empty:
            fig = px.bar(df, y="processo", x="qtd", orientation="h")
            fig.update_layout(yaxis=dict(autorange="reversed"))
            apply_fig_style(fig)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Sem dados.")
    else:
        st.info("Sem processo.")

with right:
    st.subheader("Atendimentos por Operador de Abertura")
    if HAS_USERS and table_columns("users"):
        q_op = f"""
        select coalesce(u.name, 'Nao informado') as operador, count(*) as qtd
        from atendimento a
        left join users u on u.id = a.id_usuario_abertura
        {join_at}
        {base_where}
        group by 1
        order by qtd desc
        limit 15
        """
        df = read_df(q_op, params)
        if not df.empty:
            fig = px.bar(df, y="operador", x="qtd", orientation="h")
            fig.update_layout(yaxis=dict(autorange="reversed"))
            apply_fig_style(fig)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Sem dados.")
    else:
        st.info("Sem operador.")

st.divider()


# =========================
# Atendimentos por Dia
# =========================
st.subheader("Atendimentos por Dia")
q_dia = f"""
select extract(day from a.{date_col})::int as dia, count(*) as qtd
from atendimento a
{join_at}
{base_where}
group by 1
order by 1
"""
df_dia = read_df(q_dia, params)
if not df_dia.empty:
    fig = px.bar(df_dia, x="dia", y="qtd")
    apply_fig_style(fig, height=360)
    st.plotly_chart(fig, use_container_width=True)
else:
    st.info("Sem dados no periodo.")

st.caption("Read-only | Fonte: atendimento + cliente + endereco/cidade.")
