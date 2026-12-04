"""Quarterly Report Explainer: Streamlit front end.

Run: uv run streamlit run wcr/gui/streamlit_app.py --server.port 8501
"""
from __future__ import annotations

import html
import logging

import streamlit as st

from wcr.gui import theme
from wcr.gui.compose import index_status
from wcr.gui.core import Core, make_core
from wcr.gui.ollama import ServiceUnavailable
from wcr.gui.pdf import render_pdf
from wcr.gui.runs import RunSnapshot
from wcr.gui.session import InvalidRequest, RunBusy, RunRequest, RunView

log = logging.getLogger("wcr.gui.streamlit")

st.set_page_config(page_title=theme.TITLE, page_icon="📊", layout="wide", initial_sidebar_state="expanded")


@st.cache_resource(show_spinner=False)
def core() -> Core:
    return make_core("streamlit")


C = core()
S = C.settings


# ---------- cached reads ----------

@st.cache_data(ttl=15, show_spinner=False)
def llm_models() -> list[str] | None:
    try:
        return C.ollama.list_models()
    except ServiceUnavailable:
        return None


@st.cache_data(ttl=30, show_spinner=False)
def new_index_needed(embed_model: str) -> bool | None:
    return index_status(S, embed_model)


@st.cache_data(show_spinner=False, max_entries=32)
def pdf_bytes(run_id: str) -> bytes | None:
    snap = C.store.get(run_id)     # snapshots never change, so caching by id is safe
    return render_pdf(snap) if snap else None


# ---------- small render helpers ----------

def flash(kind: str, text: str) -> None:
    st.session_state["flash"] = (kind, text)


def show_flash() -> None:
    item = st.session_state.pop("flash", None)
    if item:
        kind, text = item
        st.toast(text, icon={"ok": "✅", "warn": "⚠️", "err": "❌"}.get(kind, "ℹ️"))


def chip(text: str, color: str) -> str:
    return f'<span class="qre-chip" style="background:{color}">{html.escape(text)}</span>'


def metric(label: str, value: str) -> str:
    return f'<div class="qre-metric"><b>{html.escape(value)}</b><span>{html.escape(label)}</span></div>'


def render_findings(results, key: str) -> None:
    if not results:
        st.markdown('<div class="qre-card qre-muted">No changes were found between the two filings.</div>',
                    unsafe_allow_html=True)
        return
    choice = st.segmented_control("Show", ["All", "Explained", "Abstained"], default="All", key=f"filter-{key}")
    for i, (c, a) in enumerate(results, 1):
        if choice == "Explained" and a.abstain or choice == "Abstained" and not a.abstain:
            continue
        label, color = theme.chip_for(a)
        parts = [f'<div class="qre-card"><div class="qre-section">#{i} · {html.escape(theme.section_label(c.section))}'
                 f' · similarity {c.similarity:.2f}</div>',
                 f'<div style="margin:6px 0">{chip(label, color)}']
        if c.numbers_changed:
            parts.append(chip("Numbers changed", theme.AMBER))
        if c.signal_changed:
            parts.append(chip("Signal words changed", theme.NAVY_LIGHT))
        parts.append("</div>")
        parts.append(f'<div><b>{"Reason" if a.abstain else "Why"}:</b> {html.escape(a.rationale)}</div>')
        if a.evidence:
            ev = " · ".join(f"“{html.escape(e)}”" for e in a.evidence)
            parts.append(f'<div class="qre-evidence">Evidence: {ev}</div>')
        parts.append(f'<div class="qre-old"><b>OLD</b> {html.escape(c.old) if c.old else "<i>— new sentence</i>"}</div>')
        parts.append(f'<div class="qre-new"><b>NEW</b> {html.escape(c.new) if c.new else "<i>— removed sentence</i>"}</div>')
        parts.append("</div>")
        st.markdown("".join(parts), unsafe_allow_html=True)


def summary_row(results, tokens_total: int | None, status: str) -> None:
    abstained = sum(a.abstain for _, a in results)
    negative = sum(a.direction == "more_negative" and not a.abstain for _, a in results)
    risk = sum(a.change_type == "risk_added" and not a.abstain for _, a in results)
    cols = st.columns(5)
    for col, (label, value) in zip(cols, [("Status", status.title()), ("Findings", str(len(results))),
                                          ("Risks added", str(risk)), ("More negative", str(negative)),
                                          ("Abstained", str(abstained))]):
        col.markdown(metric(label, value), unsafe_allow_html=True)


def pdf_button(run_id: str | None, ticker: str, key: str) -> None:
    data = pdf_bytes(run_id) if run_id else None
    if not data:
        return
    st.download_button("Save as PDF", data=data, file_name=f"quarterly-report-{ticker}-{run_id}.pdf",
                       mime="application/pdf", icon=":material/picture_as_pdf:", type="primary", key=key,
                       on_click=lambda: log.info("pdf saved", extra={"run_id": run_id, "frontend": "streamlit"}))


# ---------- header ----------

st.markdown(theme.STREAMLIT_CSS, unsafe_allow_html=True)
st.markdown(f'<div class="qre-header"><div class="qre-logo">📊</div><div><h1>{html.escape(S.title)}</h1>'
            f'<p>{html.escape(S.subtitle)}</p></div></div>', unsafe_allow_html=True)
show_flash()

view: RunView = C.session.view()


# ---------- sidebar: inputs ----------

with st.sidebar:
    st.markdown("### Analysis")
    ticker = st.text_input("Equity ticker", placeholder="e.g. AAPL", key="ticker", max_chars=12,
                           help="Letters, digits, '.' or '-', for example AAPL or BRK.B")
    mode = st.selectbox("Comparison mode", list(theme.MODES), format_func=theme.MODES.get,
                        index=list(theme.MODES).index(S.default_mode), key="mode")

    installed = llm_models()
    if installed is None:
        st.error("Model service unavailable. Start Ollama and retry.")
        if st.button("Retry", icon=":material/refresh:"):
            llm_models.clear()
            log.info("ollama retry", extra={"frontend": "streamlit"})
            st.rerun()
        llm = None
    elif not installed:
        st.warning("No reasoning model installed. Run `ollama pull qwen2.5:3b`.")
        llm = None
    else:
        default = C.pick_llm(installed)
        llm = st.selectbox("Reasoning model", installed, index=installed.index(default), key="llm")

    embed = st.selectbox("Embedding model", list(S.embed_options), index=list(S.embed_options).index(S.default_embed),
                         key="embed")
    if new_index_needed(embed):
        st.info("First run with this model will be slower: it builds a new index.", icon=":material/schedule:")

    run_clicked = st.button("Run analysis", type="primary", icon=":material/play_arrow:", width="stretch",
                            disabled=view.active or not llm)
    if run_clicked:
        try:
            C.session.start(RunRequest(ticker, mode, llm, embed))
            log.info("run clicked", extra={"frontend": "streamlit", "ticker": ticker.strip().upper(), "mode": mode})
            st.session_state["shown_run"] = None
            st.rerun()
        except InvalidRequest as e:
            st.error(str(e))
        except RunBusy as e:
            st.warning(str(e))


# ---------- sidebar: live panels ----------

@st.fragment(run_every=2)
def token_and_model_panel() -> None:
    v = C.session.view()
    st.markdown("### Token use (this run)")
    cols = st.columns(3)
    for col, (label, value) in zip(cols, [("Input", v.tokens.input_tokens), ("Output", v.tokens.output_tokens),
                                          ("Total", v.tokens.total)]):
        col.markdown(metric(label, f"{value:,}"), unsafe_allow_html=True)

    st.markdown("### Model")
    try:
        loaded = C.ollama.loaded()
        if loaded:
            for m in loaded:
                where = f"{theme.fmt_mib(m.size_vram // 2**20)} on GPU" if m.on_gpu else "CPU only"
                st.markdown(f'{chip("Loaded", theme.GREEN)} <b>{html.escape(m.name)}</b> '
                            f'<span class="qre-muted">· {where}</span>', unsafe_allow_html=True)
        else:
            st.markdown(f'{chip("Stopped", theme.GREY)} <span class="qre-muted">no model in memory</span>',
                        unsafe_allow_html=True)
    except ServiceUnavailable:
        st.markdown(f'{chip("Unavailable", theme.RED)} <span class="qre-muted">Ollama not reachable</span>',
                    unsafe_allow_html=True)



@st.dialog("Stop model")
def stop_dialog(model: str) -> None:
    active = C.session.view().active
    if active:
        st.write("Cancel the running analysis and stop the model?")
        st.caption("The changes explained so far are saved as a cancelled run.")
    else:
        st.write(f"Stop **{model}** and free its memory?")
    c1, c2 = st.columns(2)
    if c1.button("Confirm", type="primary", width="stretch"):
        try:
            flash("ok", C.session.stop_model(model))
        except ServiceUnavailable as e:
            flash("err", str(e))
        log.info("stop confirmed", extra={"frontend": "streamlit", "model": model})
        st.rerun()
    if c2.button("Keep running" if active else "Cancel", width="stretch"):
        log.info("stop dismissed", extra={"frontend": "streamlit"})
        st.rerun()


@st.fragment(run_every=5)
def hardware_panel() -> None:
    st.markdown("### Hardware")
    info = C.gpu.read()
    if not info.available:
        st.markdown('<span class="qre-muted">No NVIDIA GPU detected</span>', unsafe_allow_html=True)
        return
    for g in info.gpus:
        st.markdown(f"**{html.escape(g.name)}**")
        st.progress(g.used_fraction, text=f"{theme.fmt_mib(g.memory_used_mib)} / {theme.fmt_mib(g.memory_total_mib)} used")


with st.sidebar:
    st.divider()
    token_and_model_panel()
    try:
        has_loaded = bool(C.ollama.loaded())
    except ServiceUnavailable:
        has_loaded = False
    c1, c2 = st.columns(2)
    if c1.button("Stop model", icon=":material/stop_circle:", width="stretch", key="stop",
                 help="Cancel any running analysis, then remove the reasoning model from memory"):
        stop_dialog(st.session_state.get("llm") or S.default_llm)
    if c2.button("Unload from GPU", icon=":material/memory:", width="stretch", key="unload",
                 disabled=view.active or not has_loaded, help="Free GPU memory now"):
        try:
            flash("ok", C.session.unload_gpu())
        except (RunBusy, ServiceUnavailable) as e:
            flash("err", str(e))
        st.rerun()
    st.divider()
    hardware_panel()
    st.caption(theme.DISCLAIMER)


# ---------- main: tabs ----------

tab_run, tab_history, tab_activity = st.tabs([":material/insights: Analysis", ":material/history: History",
                                              ":material/terminal: Activity log"])


@st.fragment(run_every=1)
def live_run() -> None:
    v = C.session.view()
    was_active = st.session_state.get("was_active", False)
    st.session_state["was_active"] = v.active
    if was_active and not v.active:
        st.rerun()          # refresh the whole page: buttons re-enable, History gains the run

    if v.status == "idle":
        st.markdown(
            '<div class="qre-card"><h3 style="margin-top:0">Explain what changed in a 10-Q</h3>'
            '<p class="qre-muted">Enter a ticker on the left, pick <b>Sequential</b> (vs the previous quarter) or '
            '<b>YoY</b> (vs the same quarter last year), choose the models, and press <b>Run analysis</b>.</p>'
            '<p class="qre-muted">Code finds the sentences that changed; the local reasoning model labels each one '
            'and quotes its evidence, or abstains when it cannot.</p></div>', unsafe_allow_html=True)
        return

    req = v.request
    st.markdown(f"#### {html.escape(req.ticker)} · {html.escape(theme.MODES[req.mode])}")
    st.caption(f"Reasoning model **{req.llm_model}** · embedding model **{req.embed_model}**"
               + (f" · run `{v.run_id}`" if v.run_id else ""))

    if v.active:
        st.progress(v.progress or 0.0,
                    text=f"{v.stage_text}  {v.done}/{v.total}" if v.total else v.stage_text)
        st.markdown(f'<span class="qre-muted">Tokens so far: {v.tokens.total:,}</span>', unsafe_allow_html=True)
    elif v.status == "failed":
        st.error(v.error or "The run failed.", icon=":material/error:")
    else:
        summary_row(v.results, v.tokens.total, v.status)
        if v.status == "cancelled":
            st.warning("Run cancelled. The changes explained before the stop are shown and saved.")
        pdf_button(v.run_id, req.ticker, key=f"pdf-live-{v.run_id}")

    if v.results:
        render_findings(v.results, key="live")


with tab_run:
    live_run()


with tab_history:
    items = C.store.list()
    if not items:
        st.markdown('<div class="qre-card qre-muted">No saved runs yet.</div>', unsafe_allow_html=True)
    else:
        rows = [{"Time (UTC)": i.started_at.replace("T", " ")[:19], "Ticker": i.ticker,
                 "Mode": theme.MODES.get(i.mode, "not recorded") if i.mode else "not recorded",
                 "Reasoning model": i.llm_model, "Embedding model": i.embed_model or "not recorded",
                 "Status": i.status, "Findings": i.findings_count, "Tokens": theme.fmt_tokens(i.total_tokens),
                 "Run": i.run_id} for i in items]
        st.caption("Select a row to open the run.")
        picked = st.dataframe(rows, hide_index=True, on_select="rerun", selection_mode="single-row",
                              key="history", width="stretch")
        selected = picked.selection.rows if picked else []
        if selected:
            run_id = items[selected[0]].run_id
            snap: RunSnapshot | None = C.store.get(run_id)
            if snap:
                if st.session_state.get("opened") != run_id:
                    st.session_state["opened"] = run_id
                    log.info("history opened", extra={"run_id": run_id, "frontend": "streamlit"})
                st.divider()
                st.markdown(f"#### {html.escape(snap.ticker)} · "
                            f"{html.escape(theme.MODES.get(snap.mode, 'mode not recorded') if snap.mode else 'mode not recorded')}")
                st.caption(f"Run `{snap.run_id}` · {snap.started_at} · reasoning **{snap.llm_model}** · "
                           f"embedding **{snap.embed_model or 'not recorded'}** · tokens "
                           f"{theme.fmt_tokens(snap.input_tokens)} in / {theme.fmt_tokens(snap.output_tokens)} out")
                summary_row(snap.findings, snap.total_tokens, snap.status)
                pdf_button(snap.run_id, snap.ticker, key=f"pdf-hist-{snap.run_id}")
                render_findings(snap.findings, key=f"hist-{snap.run_id}")


@st.fragment(run_every=2)
def activity() -> None:
    st.caption(f"Newest first. Also written to `{S.log_dir}/gui-streamlit.log` (JSON lines) and stderr.")
    st.code(C.feed.text(last=S.activity_lines) or "(no activity yet)", language=None, height=520)


with tab_activity:
    activity()

st.markdown(f'<div class="qre-footer">{html.escape(theme.TITLE)} · {html.escape(theme.DISCLAIMER)}</div>',
            unsafe_allow_html=True)
