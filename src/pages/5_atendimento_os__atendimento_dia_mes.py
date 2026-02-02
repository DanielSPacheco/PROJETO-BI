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

st.set_page_config(page_title="Atendimento Dia/Mes", layout="wide")

engine = get_engine()

st.title("Atendimento Dia/Mes")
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


def list_options(sql: str) -> List[str]:
    df = read_df(sql)
    if df.empty:
        return []
    return [x for x in df.iloc[:, 0].dropna().tolist()]


# =========================
# Colunas
# =========================
at_cols = table_columns("atendimento")
AT_ID = pick_col(at_cols, ["id_atendimento", "id", "atendimento_id"])
AT_DT_ABERT = pick_col(at_cols, ["data_cadastro", "data_abertura", "dt_abertura", "data_inicio", "inicio", "created_at"])
AT_DT_FIM = pick_col(at_cols, ["data_fechamento", "dt_fechamento", "data_encerramento", "dt_encerramento", "data_finalizacao", "finalizado_em", "closed_at"])
AT_ID_CLIENTE = pick_col(at_cols, ["id_cliente"])
AT_ID_CLIENTE_SERVICO = pick_col(at_cols, ["id_cliente_servico"])
AT_TIPO = pick_col(at_cols, ["id_tipo_atendimento"])
AT_MOTIVO_F = pick_col(at_cols, ["id_motivo_fechamento_atendimento"])
AT_USER_AB = pick_col(at_cols, ["id_usuario_abertura"])
AT_USER_FE = pick_col(at_cols, ["id_usuario_fechamento"])
AT_SETOR = pick_col(at_cols, ["id_setor_responsavel"])

# tabelas para cidade
cse_cols = table_columns("cliente_servico_endereco")
en_cols = table_columns("endereco_numero")
ci_cols = table_columns("cidade")
ce_cols = table_columns("cliente_endereco_numero")

HAS_CSE = len(cse_cols) > 0
HAS_CE = len(ce_cols) > 0
HAS_EN = len(en_cols) > 0
HAS_CI = len(ci_cols) > 0
HAS_TA = len(table_columns("tipo_atendimento")) > 0
HAS_MFA = len(table_columns("motivo_fechamento_atendimento")) > 0
HAS_USERS = len(table_columns("users")) > 0
HAS_SETOR = len(table_columns("setor")) > 0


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

date_field_opts = []
if AT_DT_ABERT:
    date_field_opts.append(("Abertura", AT_DT_ABERT))
if AT_DT_FIM:
    date_field_opts.append(("Encerramento", AT_DT_FIM))

f1, f2, f3, f4, f5 = st.columns([1, 1, 1, 2, 1])

with f1:
    date_label = st.selectbox("Base Data", [x[0] for x in date_field_opts], index=0)
    date_col = dict(date_field_opts)[date_label]

year_q = f"""
select distinct extract(year from a.{date_col})::int as ano
from atendimento a
where a.{date_col} is not null
order by ano desc
"""
anos = read_df(year_q)["ano"].dropna().astype(int).tolist()
if not anos:
    st.warning("Nao encontrei anos com dados para atendimento.")
    st.stop()

with f2:
    current_year = datetime.now().year
    year_index = anos.index(current_year) if current_year in anos else 0
    ano_sel = st.selectbox("Ano", anos, index=year_index)

with f3:
    periodo_sel = st.selectbox("Periodo", ["Dia", "Mes", "Mes Anterior", "Mes Retrasado"], index=1)

with f4:
    if HAS_EN and HAS_CI and (HAS_CSE or HAS_CE):
        q_cidades = """
        select distinct ci.nome as cidade
        from cidade ci
        order by ci.nome
        """
        cidades = ["Todos"] + read_df(q_cidades)["cidade"].tolist()
    else:
        cidades = ["Todos"]
    cidade_sel = st.selectbox("Cidade", cidades, index=0)

with f5:
    tipo_pessoa_sel = st.selectbox("Tipo Pessoa", ["Todos", "Física", "Jurídica"], index=0)

tipo_abertura_sel = "Todos"
motivo_fech_sel = "Todos"
usuario_ab_sel = "Todos"
usuario_fe_sel = "Todos"
setor_sel = "Todos"

params: Dict[str, Any] = {"ano": int(ano_sel)}
where_city = ""
if cidade_sel != "Todos":
    where_city = "and ci.nome = :cidade"
    params["cidade"] = cidade_sel

where_tp = ""
if tipo_pessoa_sel == "Física":
    where_tp = "and c.tipo_pessoa = 'F'"
elif tipo_pessoa_sel == "Jurídica":
    where_tp = "and c.tipo_pessoa = 'J'"

where_tipo = ""
where_motivo = ""
where_user_ab = ""
where_user_fe = ""
where_setor = ""


# =========================
# KPIs
# =========================
join_at = build_city_join("a", AT_ID_CLIENTE, AT_ID_CLIENTE_SERVICO)
join_at += """
left join tipo_atendimento ta on ta.id_tipo_atendimento = a.{at_tipo}
left join motivo_fechamento_atendimento mfa on mfa.id_motivo_fechamento_atendimento = a.{at_motivo}
left join users uab on uab.id = a.{at_user_ab}
left join users ufe on ufe.id = a.{at_user_fe}
left join setor se on se.id_setor = a.{at_setor}
""".format(
    at_tipo=AT_TIPO or "null",
    at_motivo=AT_MOTIVO_F or "null",
    at_user_ab=AT_USER_AB or "null",
    at_user_fe=AT_USER_FE or "null",
    at_setor=AT_SETOR or "null",
)
where_at = f"""
where 1=1
  and a.{date_col} is not null
  and extract(year from a.{date_col}) = :ano
  {where_tp}
  {where_city}
  {where_tipo}
  {where_motivo}
  {where_user_ab}
  {where_user_fe}
  {where_setor}
"""

# -------------------------
# Periodo (dia/mes)
# -------------------------
today = datetime.now().date()
if periodo_sel == "Dia":
    params["dt_ini"] = today
    params["dt_fim"] = today
elif periodo_sel == "Mes":
    params["dt_ini"] = datetime(today.year, today.month, 1).date()
    params["dt_fim"] = today
elif periodo_sel == "Mes Anterior":
    first = datetime(today.year, today.month, 1).date()
    prev_last = first - pd.Timedelta(days=1)
    params["dt_ini"] = datetime(prev_last.year, prev_last.month, 1).date()
    params["dt_fim"] = prev_last
else:
    first = datetime(today.year, today.month, 1).date()
    prev_last = first - pd.Timedelta(days=1)
    prev2_last = datetime(prev_last.year, prev_last.month, 1).date() - pd.Timedelta(days=1)
    params["dt_ini"] = datetime(prev2_last.year, prev2_last.month, 1).date()
    params["dt_fim"] = prev2_last

where_period = "and a.{dc}::date between :dt_ini and :dt_fim".format(dc=date_col)

q_total = f"""
select count(*) as qtd
from atendimento a
{join_at}
{where_at}
  {where_period}
"""

q_dias = f"""
select count(distinct date(a.{date_col})) as dias
from atendimento a
{join_at}
{where_at}
  {where_period}
"""

total_at = int(read_scalar(q_total, params))
dias = int(read_scalar(q_dias, params))
media_dia = (total_at / dias) if dias else 0

k1, k2, k3 = st.columns(3)
k1.metric("Atendimentos (periodo)", fmt_int(total_at))
k2.metric("Dias com Atend.", fmt_int(dias))
k3.metric("Media por Dia", fmt_int(round(media_dia)))

st.divider()

# =========================
# Cards de Abertos / Encerrados / Encerrados no Mesmo Periodo
# =========================
ab_col = AT_DT_ABERT or date_col
fe_col = AT_DT_FIM or date_col
where_at_ab = where_at.replace(f"a.{date_col}", f"a.{ab_col}")
where_at_fe = where_at.replace(f"a.{date_col}", f"a.{fe_col}")

q_abertos = f"""
select count(*) as qtd
from atendimento a
{join_at}
{where_at_ab}
  and a.{ab_col} is not null
  and a.{ab_col}::date between :dt_ini and :dt_fim
"""

q_enc = f"""
select count(*) as qtd
from atendimento a
{join_at}
{where_at_fe}
  and a.{fe_col} is not null
  and a.{fe_col}::date between :dt_ini and :dt_fim
"""

q_mesmo = f"""
select count(*) as qtd
from atendimento a
{join_at}
where 1=1
  and a.{ab_col} is not null
  and a.{fe_col} is not null
  and a.{ab_col}::date between :dt_ini and :dt_fim
  and a.{fe_col}::date between :dt_ini and :dt_fim
  {where_tp}
  {where_city}
"""

abertos = int(read_scalar(q_abertos, params))
encerrados = int(read_scalar(q_enc, params))
mesmo = int(read_scalar(q_mesmo, params))

c1, c2, c3 = st.columns(3)
c1.metric("Atendimentos Abertos", fmt_int(abertos))
c2.metric("Atendimentos Encerrados", fmt_int(encerrados))
c3.metric("Encerrados no Mesmo Periodo", fmt_int(mesmo))

st.divider()


# =========================
# Serie mensal
# =========================
q_mensal = f"""
select
  extract(month from a.{date_col})::int as mes,
  count(*) as qtd
from atendimento a
{join_at}
{where_at}
  {where_period}
group by 1
order by 1
"""

df_m = read_df(q_mensal, params)
df_m["mes_nome"] = df_m["mes"].map({
    1: "jan", 2: "fev", 3: "mar", 4: "abr", 5: "mai", 6: "jun",
    7: "jul", 8: "ago", 9: "set", 10: "out", 11: "nov", 12: "dez"
})

left, right = st.columns([2, 1])

with left:
    fig = px.line(df_m, x="mes_nome", y="qtd", markers=True, title="Atendimentos por Mes")
    apply_fig_style(fig, height=360)
    st.plotly_chart(fig, use_container_width=True)


# =========================
# Serie diaria (mes atual)
# =========================
with right:
    st.subheader("Atendimentos por Dia (mes selecionado)")
    mes_map = {
        1: "jan", 2: "fev", 3: "mar", 4: "abr", 5: "mai", 6: "jun",
        7: "jul", 8: "ago", 9: "set", 10: "out", 11: "nov", 12: "dez"
    }
    mes_opts = df_m["mes"].tolist() if not df_m.empty else []
    mes_labels = [mes_map.get(m, str(m)) for m in mes_opts]
    mes_label = st.selectbox("Mes", mes_labels, index=0 if mes_labels else 0)
    mes_sel = mes_opts[mes_labels.index(mes_label)] if mes_labels else None
    if mes_sel:
        params["mes"] = int(mes_sel)
        q_dia = f"""
        select
          extract(day from a.{date_col})::int as dia,
          count(*) as qtd
        from atendimento a
        {join_at}
        {where_at}
          and extract(month from a.{date_col}) = :mes
        group by 1
        order by 1
        """
        df_d = read_df(q_dia, params)
        if not df_d.empty:
            fig = px.bar(df_d, x="dia", y="qtd")
            apply_fig_style(fig, height=360)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Sem dados para o mes selecionado.")

st.divider()

# =========================
# Quebras por processo/operador/setor/cidade (abertos, encerrados, ambos)
# =========================
def series_by(dim_select: str, title: str):
    q_open = f"""
    select {dim_select} as label, count(*) as qtd
    from atendimento a
    {join_at}
    where 1=1
      and a.{ab_col} is not null
      and a.{ab_col}::date between :dt_ini and :dt_fim
      {where_tp}
      {where_city}
    group by 1
    order by qtd desc
    limit 15
    """
    q_close = f"""
    select {dim_select} as label, count(*) as qtd
    from atendimento a
    {join_at}
    where 1=1
      and a.{fe_col} is not null
      and a.{fe_col}::date between :dt_ini and :dt_fim
      {where_tp}
      {where_city}
    group by 1
    order by qtd desc
    limit 15
    """
    df_open = read_df(q_open, params)
    df_close = read_df(q_close, params)
    df_both = pd.merge(df_open, df_close, on="label", how="outer", suffixes=("_ab", "_fe")).fillna(0)
    df_both["qtd"] = df_both["qtd_ab"] + df_both["qtd_fe"]
    df_both = df_both.sort_values("qtd", ascending=False).head(15)

    c1, c2, c3 = st.columns([1, 1, 1])
    with c1:
        st.subheader(f"Abertos por {title}")
        if not df_open.empty:
            fig = px.bar(df_open, y="label", x="qtd", orientation="h")
            fig.update_layout(yaxis=dict(autorange="reversed"))
            apply_fig_style(fig)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Sem dados.")
    with c2:
        st.subheader(f"Encerrados por {title}")
        if not df_close.empty:
            fig = px.bar(df_close, y="label", x="qtd", orientation="h")
            fig.update_layout(yaxis=dict(autorange="reversed"))
            apply_fig_style(fig)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Sem dados.")
    with c3:
        st.subheader(f"Abertos + Encerrados por {title}")
        if not df_both.empty:
            fig = px.bar(df_both, y="label", x="qtd", orientation="h")
            fig.update_layout(yaxis=dict(autorange="reversed"))
            apply_fig_style(fig)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Sem dados.")

if AT_TIPO and HAS_TA:
    series_by("coalesce(ta.descricao, 'Nao informado')", "Processo")
    st.divider()

if AT_USER_AB and HAS_USERS:
    series_by("coalesce(uab.name, 'Nao informado')", "Operador")
    st.divider()

if AT_SETOR and HAS_SETOR:
    series_by("coalesce(se.descricao, 'Nao informado')", "Setor")
    st.divider()

if HAS_CI:
    series_by("coalesce(ci.nome, 'Nao informado')", "Cidade")

st.caption("Read-only | Fonte: atendimento + cliente + endereco/cidade.")
