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

st.set_page_config(page_title="Atendimento e OS", layout="wide")

engine = get_engine()

st.title("Atendimento e OS")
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

def fmt_float(n: Any, digits: int = 2) -> str:
    try:
        v = float(n or 0)
        s = f"{v:,.{digits}f}".replace(",", "X").replace(".", ",").replace("X", ".")
        return s
    except Exception:
        return "0,00"

def closed_status_sql(col: str) -> str:
    col_l = f"lower({col}::text)"
    return f"""
    (
      {col_l} like 'encerrad%%'
      or {col_l} like 'finaliz%%'
      or {col_l} like 'conclu%%'
      or {col_l} like 'fechad%%'
    )
    """.strip()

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


# =========================
# Descoberta de colunas (auto)
# =========================
at_cols = table_columns("atendimento")
os_cols = table_columns("ordem_servico")

# atendimento
AT_ID = pick_col(at_cols, ["id_atendimento", "id", "atendimento_id"])
AT_STATUS = pick_col(at_cols, ["status_fechamento", "status", "status_atendimento", "id_atendimento_status"])
AT_TIPO = pick_col(at_cols, ["id_tipo_atendimento", "tipo", "tipo_atendimento", "processo", "assunto", "categoria"])
AT_DT_ABERT = pick_col(at_cols, ["data_cadastro", "data_abertura", "dt_abertura", "data_inicio", "inicio", "created_at"])
AT_DT_FIM = pick_col(at_cols, ["data_fechamento", "dt_fechamento", "data_encerramento", "dt_encerramento", "data_finalizacao", "finalizado_em", "closed_at"])
AT_MOTIVO_F = pick_col(at_cols, ["id_motivo_fechamento_atendimento"])

# possível vínculo atendimento -> OS (no seu banco, OS tem id_atendimento)
AT_ID_OS = pick_col(at_cols, ["id_ordem_servico", "ordem_servico_id"])

# cliente / cidade (tentativas)
AT_ID_CLIENTE = pick_col(at_cols, ["id_cliente"])
AT_ID_CLIENTE_SERVICO = pick_col(at_cols, ["id_cliente_servico"])

# OS
OS_ID = pick_col(os_cols, ["id_ordem_servico", "id", "ordem_servico_id"])
OS_STATUS = pick_col(os_cols, ["status_fechamento", "status"])
OS_TIPO = pick_col(os_cols, ["id_tipo_ordem_servico", "tipo", "tipo_os"])
OS_DT_ABERT = pick_col(os_cols, ["data_cadastro", "data_inicio_executado", "data_inicio_programado", "data_abertura", "dt_abertura", "data_inicio", "inicio", "created_at"])
OS_DT_FIM = pick_col(os_cols, ["data_termino_executado", "data_termino_programado", "data_atualizacao", "data_fechamento", "dt_fechamento", "data_encerramento", "dt_encerramento", "data_finalizacao", "finalizado_em", "closed_at"])
OS_ID_CLIENTE = pick_col(os_cols, ["id_cliente"])
OS_ID_CLIENTE_SERVICO = pick_col(os_cols, ["id_cliente_servico"])
OS_ID_ATENDIMENTO = pick_col(os_cols, ["id_atendimento"])

# tabelas de referencia (tipos/motivos)
HAS_TA = len(table_columns("tipo_atendimento")) > 0
HAS_TOS = len(table_columns("tipo_ordem_servico")) > 0
HAS_MFA = len(table_columns("motivo_fechamento_atendimento")) > 0
HAS_OSMF = len(table_columns("ordem_servico_motivo_fechamento")) > 0
HAS_MF = len(table_columns("motivo_fechamento")) > 0

# tabelas para cidade (como você já usou em outras páginas)
cse_cols = table_columns("cliente_servico_endereco")
en_cols = table_columns("endereco_numero")
ci_cols = table_columns("cidade")
ce_cols = table_columns("cliente_endereco_numero")  # pode existir no seu banco

HAS_CSE = len(cse_cols) > 0
HAS_CE = len(ce_cols) > 0
HAS_EN = len(en_cols) > 0
HAS_CI = len(ci_cols) > 0


# =========================
# Filtros
# =========================
# anos: tenta pegar de atendimento e OS (data fim)
year_candidates = []
if AT_DT_FIM:
    year_candidates.append(f"select distinct extract(year from a.{AT_DT_FIM})::int as ano from atendimento a where a.{AT_DT_FIM} is not null")
if OS_DT_FIM:
    year_candidates.append(f"select distinct extract(year from o.{OS_DT_FIM})::int as ano from ordem_servico o where o.{OS_DT_FIM} is not null")

if year_candidates:
    q_anos = " union ".join(year_candidates) + " order by ano desc"
    anos = read_df(q_anos)["ano"].dropna().astype(int).tolist()
else:
    anos = []

if not anos:
    st.warning("Não encontrei anos com dados em atendimento/ordem_servico. Verifique colunas de data de encerramento.")
    st.stop()

top_filters = st.columns([1, 1, 2])

with top_filters[0]:
    ano_sel = st.selectbox("Ano", anos, index=0 if anos else 0)

with top_filters[1]:
    tipo_pessoa_sel = st.selectbox("Tipo Pessoa", ["Todos", "Física", "Jurídica"], index=0)

with top_filters[2]:
    # cidades (se tiver como chegar em cidade)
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


params: Dict[str, Any] = {}
if ano_sel:
    params["ano"] = int(ano_sel)

# tipo pessoa (depende de join com cliente)
where_tp = ""
if tipo_pessoa_sel == "Física":
    where_tp = "and c.tipo_pessoa = 'F'"
elif tipo_pessoa_sel == "Jurídica":
    where_tp = "and c.tipo_pessoa = 'J'"

where_city = ""
if cidade_sel != "Todos":
    where_city = "and ci.nome = :cidade"
    params["cidade"] = cidade_sel


# =========================
# Monta joins de cidade/cliente sem quebrar
# =========================
def build_city_join(prefix: str, id_cliente_col: Optional[str], id_cliente_servico_col: Optional[str]) -> str:
    """
    prefix: alias da tabela principal (a ou o)
    """
    joins = []
    joins.append("left join cliente c on c.id_cliente = {id_cliente_expr}".format(
        id_cliente_expr=(f"{prefix}.{id_cliente_col}" if id_cliente_col else "null")
    ))

    # Se não tiver id_cliente no atendimento/OS mas tiver id_cliente_servico,
    # tenta chegar no cliente via cliente_servico.
    if not id_cliente_col and id_cliente_servico_col:
        joins[-1] = f"""
        left join cliente_servico cs on cs.id_cliente_servico = {prefix}.{id_cliente_servico_col}
        left join cliente c on c.id_cliente = cs.id_cliente
        """

    # cidade via cliente_servico_endereco (cse -> en -> ci) quando existe
    if HAS_CSE and HAS_EN and HAS_CI:
        # se temos cliente_servico disponível via cs, usa cs; senão tenta direto pelo id_cliente_servico
        if id_cliente_servico_col:
            joins.append(f"""
            left join cliente_servico_endereco cse on cse.id_cliente_servico = {prefix}.{id_cliente_servico_col}
            """)
        else:
            joins.append("""
            left join cliente_servico_endereco cse on 1=0
            """)
        joins.append("""
        left join endereco_numero en on en.id_endereco_numero = cse.id_endereco_numero
        left join cidade ci on ci.id_cidade = en.id_cidade
        """)

    # cidade via cliente_endereco_numero (se existir) -> en -> ci
    elif HAS_CE and HAS_EN and HAS_CI:
        joins.append("""
        left join cliente_endereco_numero cen on cen.id_cliente = c.id_cliente
        left join endereco_numero en on en.id_endereco_numero = cen.id_endereco_numero
        left join cidade ci on ci.id_cidade = en.id_cidade
        """)

    else:
        joins.append("""
        left join (select null::text as nome, null::int as id_cidade) ci on 1=0
        """)

    return "\n".join(joins)


# =========================
# KPIs topo
# =========================
kpi_cols = st.columns([1, 1, 1, 1, 1, 1])

# Atendimentos encerrados
if not AT_DT_FIM:
    safe_warning("Não encontrei coluna de data de encerramento em atendimento.")
    atend_enc = 0
    tma_at = 0
    clientes_atendidos = 0
else:
    join_at = build_city_join("a", AT_ID_CLIENTE, AT_ID_CLIENTE_SERVICO)
    where_at = f"""
    where 1=1
      and a.{AT_DT_FIM} is not null
      and extract(year from a.{AT_DT_FIM}) = :ano
      {where_tp}
      {where_city}
    """

    # encerrados (por data de fechamento)
    q_at_enc = f"""
    select count(*) as qtd
    from atendimento a
    {join_at}
    {where_at}
    """
    atend_enc = read_scalar(q_at_enc, params)

    # clientes atendidos (distinct)
    q_cli_at = f"""
    select count(distinct c.id_cliente) as qtd
    from atendimento a
    {join_at}
    {where_at}
    """
    clientes_atendidos = read_scalar(q_cli_at, params)

    # TMA (horas) se tiver inicio e fim
    if AT_DT_ABERT and AT_DT_FIM:
        q_tma = f"""
        select coalesce(avg(extract(epoch from (a.{AT_DT_FIM} - a.{AT_DT_ABERT})) / 3600.0), 0) as tma_h
        from atendimento a
        {join_at}
        {where_at}
          and a.{AT_DT_ABERT} is not null
        """
        tma_at = float(read_scalar(q_tma, params))
    else:
        tma_at = 0
        safe_warning("Não encontrei colunas de início/fim em atendimento para calcular TMA (ex.: data_abertura e data_fechamento).")

# OS encerradas
if not OS_DT_FIM:
    safe_warning("Não encontrei coluna de data de encerramento em ordem_servico.")
    os_enc = 0
    tma_os = 0
else:
    join_os = build_city_join("o", OS_ID_CLIENTE, OS_ID_CLIENTE_SERVICO)
    where_os = f"""
    where 1=1
      and o.{OS_DT_FIM} is not null
      and extract(year from o.{OS_DT_FIM}) = :ano
      {where_tp}
      {where_city}
    """

    q_os_enc = f"""
    select count(*) as qtd
    from ordem_servico o
    {join_os}
    {where_os}
    """
    os_enc = read_scalar(q_os_enc, params)

    if OS_DT_ABERT and OS_DT_FIM:
        q_tma_os = f"""
        select coalesce(avg(extract(epoch from (o.{OS_DT_FIM} - o.{OS_DT_ABERT})) / 3600.0), 0) as tma_h
        from ordem_servico o
        {join_os}
        {where_os}
          and o.{OS_DT_ABERT} is not null
        """
        tma_os = float(read_scalar(q_tma_os, params))
    else:
        tma_os = 0
        safe_warning("Não encontrei colunas de início/fim em OS para calcular TMA.")

with kpi_cols[0]:
    st.metric("Atend. Encerrados", fmt_int(atend_enc))
with kpi_cols[1]:
    st.metric("Clientes (Atend.)", fmt_int(clientes_atendidos))
with kpi_cols[2]:
    st.metric("TMA Atend. (h)", fmt_float(tma_at))
with kpi_cols[3]:
    st.metric("OS Encerradas", fmt_int(os_enc))
with kpi_cols[4]:
    st.metric("TMA OS (h)", fmt_float(tma_os))
with kpi_cols[5]:
    # indicador simples: % atendimentos que geraram OS
    if AT_ID and OS_ID_ATENDIMENTO and AT_DT_FIM:
        join_at = build_city_join("a", AT_ID_CLIENTE, AT_ID_CLIENTE_SERVICO)
        where_at = f"""
        where 1=1
          and a.{AT_DT_FIM} is not null
          and extract(year from a.{AT_DT_FIM}) = :ano
          {where_tp}
          {where_city}
        """
        q_gerou = f"""
        select
          100.0 * count(distinct case when o.{OS_ID} is not null then a.{AT_ID} end)
          / nullif(count(distinct a.{AT_ID}),0) as pct
        from atendimento a
        left join ordem_servico o on o.{OS_ID_ATENDIMENTO} = a.{AT_ID}
        {join_at}
        {where_at}
        """
        pct = float(read_scalar(q_gerou, params) or 0)
        st.metric("Encerrados c/ OS (%)", f"{fmt_float(pct)}%")
    elif AT_ID_OS and AT_DT_FIM:
        join_at = build_city_join("a", AT_ID_CLIENTE, AT_ID_CLIENTE_SERVICO)
        where_at = f"""
        where 1=1
          and a.{AT_DT_FIM} is not null
          and extract(year from a.{AT_DT_FIM}) = :ano
          {where_tp}
          {where_city}
        """
        q_gerou = f"""
        select
          100.0 * sum(case when a.{AT_ID_OS} is not null then 1 else 0 end) / nullif(count(*),0) as pct
        from atendimento a
        {join_at}
        {where_at}
        """
        pct = float(read_scalar(q_gerou, params) or 0)
        st.metric("Encerrados c/ OS (%)", f"{fmt_float(pct)}%")
    else:
        st.metric("Encerrados c/ OS (%)", "—")

st.divider()


# =========================
# Gráficos
# =========================
left, right = st.columns([1, 1])

# 1) Atendimentos encerrados por Tipo de Abertura
with left:
    st.subheader("Atendimentos Encerrados por Tipo de Abertura")

    if AT_TIPO and AT_DT_FIM:
        join_at = build_city_join("a", AT_ID_CLIENTE, AT_ID_CLIENTE_SERVICO)
        where_at = f"""
        where 1=1
          and a.{AT_DT_FIM} is not null
          and extract(year from a.{AT_DT_FIM}) = :ano
          {where_tp}
          {where_city}
        """
        if HAS_TA:
            q_tipo = f"""
            select
              coalesce(ta.descricao, 'Não informado') as tipo,
              count(*) as qtd
            from atendimento a
            left join tipo_atendimento ta on ta.id_tipo_atendimento = a.{AT_TIPO}
            {join_at}
            {where_at}
            group by 1
            order by qtd desc
            limit 15
            """
        else:
            q_tipo = f"""
            select
              a.{AT_TIPO}::text as tipo,
              count(*) as qtd
            from atendimento a
            {join_at}
            {where_at}
            group by 1
            order by qtd desc
            limit 15
            """
        df_tipo = read_df(q_tipo, params).fillna("Não informado")
        if not df_tipo.empty:
            fig = px.bar(df_tipo, y="tipo", x="qtd", orientation="h")
            fig.update_layout(yaxis=dict(autorange="reversed"))
            apply_fig_style(fig)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Sem dados para o filtro atual.")
    else:
        st.info("Não encontrei coluna de tipo em atendimento (ex.: id_tipo_atendimento).")

# 2) OS encerradas por Tipo de Abertura
with right:
    st.subheader("O.S. Encerradas por Tipo")

    if OS_TIPO and OS_DT_FIM:
        join_os = build_city_join("o", OS_ID_CLIENTE, OS_ID_CLIENTE_SERVICO)
        where_os = f"""
        where 1=1
          and o.{OS_DT_FIM} is not null
          and extract(year from o.{OS_DT_FIM}) = :ano
          {where_tp}
          {where_city}
        """
        if HAS_TOS:
            q_os_tipo = f"""
            select
              coalesce(tos.descricao, 'Não informado') as tipo,
              count(*) as qtd
            from ordem_servico o
            left join tipo_ordem_servico tos on tos.id_tipo_ordem_servico = o.{OS_TIPO}
            {join_os}
            {where_os}
            group by 1
            order by qtd desc
            limit 15
            """
        else:
            q_os_tipo = f"""
            select
              o.{OS_TIPO}::text as tipo,
              count(*) as qtd
            from ordem_servico o
            {join_os}
            {where_os}
            group by 1
            order by qtd desc
            limit 15
            """
        df_os_tipo = read_df(q_os_tipo, params).fillna("Não informado")
        if not df_os_tipo.empty:
            fig = px.bar(df_os_tipo, y="tipo", x="qtd", orientation="h")
            fig.update_layout(yaxis=dict(autorange="reversed"))
            apply_fig_style(fig)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Sem dados para o filtro atual.")
    else:
        st.info("Não encontrei coluna de tipo em OS (ex.: id_tipo_ordem_servico).")

st.divider()

# 2b) Motivo de Fechamento (Atendimento e OS)
m1, m2 = st.columns([1, 1])

with m1:
    st.subheader("Atendimentos Encerrados por Motivo de Fechamento")
    if AT_MOTIVO_F and AT_DT_FIM and HAS_MFA:
        join_at = build_city_join("a", AT_ID_CLIENTE, AT_ID_CLIENTE_SERVICO)
        where_at = f"""
        where 1=1
          and a.{AT_DT_FIM} is not null
          and extract(year from a.{AT_DT_FIM}) = :ano
          {where_tp}
          {where_city}
        """
        q_mot = f"""
        select
          coalesce(mfa.descricao, 'Não informado') as motivo,
          count(*) as qtd
        from atendimento a
        left join motivo_fechamento_atendimento mfa
          on mfa.id_motivo_fechamento_atendimento = a.{AT_MOTIVO_F}
        {join_at}
        {where_at}
        group by 1
        order by qtd desc
        limit 15
        """
        df_mot = read_df(q_mot, params)
        if not df_mot.empty:
            fig = px.bar(df_mot, y="motivo", x="qtd", orientation="h")
            fig.update_layout(yaxis=dict(autorange="reversed"))
            apply_fig_style(fig)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Sem dados para o filtro atual.")
    else:
        st.info("Não encontrei coluna de motivo de fechamento em atendimento.")

with m2:
    st.subheader("O.S. Encerradas por Motivo de Fechamento")
    if OS_ID and OS_DT_FIM and HAS_OSMF and HAS_MF:
        join_os = build_city_join("o", OS_ID_CLIENTE, OS_ID_CLIENTE_SERVICO)
        where_os = f"""
        where 1=1
          and o.{OS_DT_FIM} is not null
          and extract(year from o.{OS_DT_FIM}) = :ano
          {where_tp}
          {where_city}
        """
        q_os_mot = f"""
        select
          coalesce(mf.descricao, 'Não informado') as motivo,
          count(distinct o.{OS_ID}) as qtd
        from ordem_servico o
        left join ordem_servico_motivo_fechamento osmf on osmf.id_ordem_servico = o.{OS_ID}
        left join motivo_fechamento mf on mf.id_motivo_fechamento = osmf.id_motivo_fechamento
        {join_os}
        {where_os}
        group by 1
        order by qtd desc
        limit 15
        """
        df_os_mot = read_df(q_os_mot, params)
        if not df_os_mot.empty:
            fig = px.bar(df_os_mot, y="motivo", x="qtd", orientation="h")
            fig.update_layout(yaxis=dict(autorange="reversed"))
            apply_fig_style(fig)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Sem dados para o filtro atual.")
    else:
        st.info("Não encontrei motivo de fechamento em O.S.")

st.divider()

# 3) Atendimentos encerrados por cidade
c1, c2, c3 = st.columns([1, 1, 1])

with c1:
    st.subheader("Atendimentos Encerrados por Cidade")

    if AT_DT_FIM and HAS_CI:
        join_at = build_city_join("a", AT_ID_CLIENTE, AT_ID_CLIENTE_SERVICO)
        where_at = f"""
        where 1=1
          and a.{AT_DT_FIM} is not null
          and extract(year from a.{AT_DT_FIM}) = :ano
          {where_tp}
          {where_city}
        """
        q_city_at = f"""
        select
          coalesce(ci.nome, 'Não informado') as cidade,
          count(*) as qtd
        from atendimento a
        {join_at}
        {where_at}
        group by 1
        order by qtd desc
        limit 15
        """
        df = read_df(q_city_at, params)
        if not df.empty:
            fig = px.bar(df, y="cidade", x="qtd", orientation="h")
            fig.update_layout(yaxis=dict(autorange="reversed"))
            apply_fig_style(fig)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Sem dados.")
    else:
        st.info("Sem colunas suficientes para cidade em atendimento.")

with c2:
    st.subheader("Atendimentos Encerrados que Geraram O.S")

    if AT_ID and OS_ID_ATENDIMENTO and AT_DT_FIM:
        join_at = build_city_join("a", AT_ID_CLIENTE, AT_ID_CLIENTE_SERVICO)
        where_at = f"""
        where 1=1
          and a.{AT_DT_FIM} is not null
          and extract(year from a.{AT_DT_FIM}) = :ano
          {where_tp}
          {where_city}
        """
        q_pie = f"""
        select
          case when o.{OS_ID} is not null then 'Gerou O.S' else 'Sem O.S' end as tipo,
          count(distinct a.{AT_ID}) as qtd
        from atendimento a
        left join ordem_servico o on o.{OS_ID_ATENDIMENTO} = a.{AT_ID}
        {join_at}
        {where_at}
        group by 1
        """
        df = read_df(q_pie, params)
        if not df.empty:
            fig = px.pie(df, names="tipo", values="qtd", hole=0.5)
            fig.update_traces(textinfo="percent+label")
            apply_fig_style(fig, height=300)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Sem dados.")
    elif AT_ID_OS and AT_DT_FIM:
        join_at = build_city_join("a", AT_ID_CLIENTE, AT_ID_CLIENTE_SERVICO)
        where_at = f"""
        where 1=1
          and a.{AT_DT_FIM} is not null
          and extract(year from a.{AT_DT_FIM}) = :ano
          {where_tp}
          {where_city}
        """
        q_pie = f"""
        select
          case when a.{AT_ID_OS} is not null then 'Gerou O.S' else 'Sem O.S' end as tipo,
          count(*) as qtd
        from atendimento a
        {join_at}
        {where_at}
        group by 1
        """
        df = read_df(q_pie, params)
        if not df.empty:
            fig = px.pie(df, names="tipo", values="qtd", hole=0.5)
            fig.update_traces(textinfo="percent+label")
            apply_fig_style(fig, height=300)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Sem dados.")
    else:
        st.info("Não encontrei coluna id_atendimento na O.S ou id_ordem_servico em atendimento.")

with c3:
    st.subheader("O.S. Encerradas por Cidade")

    if OS_DT_FIM and HAS_CI:
        join_os = build_city_join("o", OS_ID_CLIENTE, OS_ID_CLIENTE_SERVICO)
        where_os = f"""
        where 1=1
          and o.{OS_DT_FIM} is not null
          and extract(year from o.{OS_DT_FIM}) = :ano
          {where_tp}
          {where_city}
        """
        q_city_os = f"""
        select
          coalesce(ci.nome, 'Não informado') as cidade,
          count(*) as qtd
        from ordem_servico o
        {join_os}
        {where_os}
        group by 1
        order by qtd desc
        limit 15
        """
        df = read_df(q_city_os, params)
        if not df.empty:
            fig = px.bar(df, y="cidade", x="qtd", orientation="h")
            fig.update_layout(yaxis=dict(autorange="reversed"))
            apply_fig_style(fig)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Sem dados.")
    else:
        st.info("Sem colunas suficientes para cidade em OS.")

st.divider()

# =========================
# Série mensal
# =========================
st.subheader("Atendimentos Encerrados x O.S Encerradas (mensal)")

mes_map = {
    1: "jan", 2: "fev", 3: "mar", 4: "abr", 5: "mai", 6: "jun",
    7: "jul", 8: "ago", 9: "set", 10: "out", 11: "nov", 12: "dez",
}

if AT_DT_FIM and OS_DT_FIM:
    join_at = build_city_join("a", AT_ID_CLIENTE, AT_ID_CLIENTE_SERVICO)
    join_os = build_city_join("o", OS_ID_CLIENTE, OS_ID_CLIENTE_SERVICO)

    where_at = f"""
    where 1=1
      and a.{AT_DT_FIM} is not null
      and extract(year from a.{AT_DT_FIM}) = :ano
      {where_tp}
      {where_city}
    """

    where_os = f"""
    where 1=1
      and o.{OS_DT_FIM} is not null
      and extract(year from o.{OS_DT_FIM}) = :ano
      {where_tp}
      {where_city}
    """

    q_mensal = f"""
    select
      m.mes,
      coalesce(a.qtd, 0) as atendimentos,
      coalesce(o.qtd, 0) as os
    from (select generate_series(1,12) as mes) m
    left join (
      select extract(month from a.{AT_DT_FIM})::int as mes, count(*) as qtd
      from atendimento a
      {join_at}
      {where_at}
      group by 1
    ) a on a.mes = m.mes
    left join (
      select extract(month from o.{OS_DT_FIM})::int as mes, count(*) as qtd
      from ordem_servico o
      {join_os}
      {where_os}
      group by 1
    ) o on o.mes = m.mes
    order by m.mes
    """

    df_m = read_df(q_mensal, params)
    df_m["mes_nome"] = df_m["mes"].map(mes_map)
    fig = px.line(df_m, x="mes_nome", y=["atendimentos", "os"], markers=True)
    apply_fig_style(fig, height=360)
    st.plotly_chart(fig, use_container_width=True)
else:
    st.info("Não encontrei colunas suficientes para série mensal (data de encerramento).")

st.caption("Read-only | Fontes: atendimento, ordem_servico, cliente, cliente_servico, cliente_servico_endereco/cliente_endereco_numero, endereco_numero, cidade.")
