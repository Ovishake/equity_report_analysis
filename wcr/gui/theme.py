"""One look for both front ends: palette, copy, and labels. No UI framework imports here."""
from __future__ import annotations

from wcr.models import Assessment

TITLE = "Quarterly Report Explainer"
SUBTITLE = "What changed between two 10-Q filings"
DISCLAIMER = "Analysis of public SEC filings. Not investment advice."

NAVY = "#0F2A4A"
NAVY_LIGHT = "#1E3A5F"
TEAL = "#0D9488"
TEAL_LIGHT = "#CCFBF1"
SURFACE = "#F4F6F8"
BORDER = "#E2E8F0"
TEXT_MUTED = "#64748B"

GREEN = "#16A34A"
AMBER = "#D97706"
RED = "#DC2626"
GREY = "#94A3B8"
BLUE = "#2563EB"

FONT = "Inter, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"
RADIUS = "12px"

MODES = {
    "sequential": "Sequential (vs previous quarter)",
    "yoy": "YoY (vs same quarter last year)",
}

CHANGE_LABELS = {
    "risk_added": "Risk added",
    "risk_removed": "Risk removed",
    "guidance": "Guidance",
    "legal": "Legal",
    "wording_only": "Wording only",
    "other": "Other",
}

DIRECTION_LABELS = {
    "more_negative": "More negative",
    "more_positive": "More positive",
    "neutral": "Neutral",
}

DIRECTION_COLORS = {"more_negative": RED, "more_positive": GREEN, "neutral": BLUE}

STATUS_COLORS = {
    "completed": GREEN,
    "cancelled": AMBER,
    "failed": RED,
    "stopping": AMBER,
    "idle": GREY,
}

SECTION_LABELS = {
    "mdna": "MD&A",
    "market_risk": "Market risk",
    "legal": "Legal proceedings",
    "risk_factors": "Risk factors",
}


def chip_for(a: Assessment) -> tuple[str, str]:
    """(label text, color) for one finding. Abstained findings are grey, never hidden."""
    if a.abstain:
        return "Abstained", GREY
    return (f"{CHANGE_LABELS.get(a.change_type, a.change_type)} · "
            f"{DIRECTION_LABELS.get(a.direction, a.direction)}",
            DIRECTION_COLORS.get(a.direction, BLUE))


def status_color(status: str) -> str:
    return STATUS_COLORS.get(status, TEAL)


def section_label(section: str) -> str:
    return SECTION_LABELS.get(section, section)


def fmt_tokens(value: int | None) -> str:
    return "not recorded" if value is None else f"{value:,}"


def fmt_mib(mib: int) -> str:
    return f"{mib / 1024:.1f} GB" if mib >= 1024 else f"{mib} MB"


# Streamlit gets this CSS once per page; NiceGUI uses the same colors through Quasar and Tailwind.
STREAMLIT_CSS = f"""
<style>
  html, body, [class*="css"] {{ font-family: {FONT}; }}
  .block-container {{ padding-top: 1.2rem; max-width: 1400px; }}
  .qre-header {{ background: linear-gradient(90deg, {NAVY} 0%, {NAVY_LIGHT} 100%); color: white;
      padding: 18px 24px; border-radius: {RADIUS}; margin-bottom: 18px;
      display: flex; align-items: center; gap: 16px; }}
  .qre-header h1 {{ font-size: 1.6rem; margin: 0; color: white; font-weight: 700; }}
  .qre-header p {{ margin: 2px 0 0; color: #CBD5E1; font-size: .95rem; }}
  .qre-logo {{ background: {TEAL}; width: 44px; height: 44px; border-radius: 10px;
      display: flex; align-items: center; justify-content: center; font-size: 22px; }}
  .qre-card {{ background: white; border: 1px solid {BORDER}; border-radius: {RADIUS};
      padding: 14px 18px; margin-bottom: 12px; box-shadow: 0 1px 2px rgba(15,42,74,.06); }}
  .qre-chip {{ display: inline-block; padding: 2px 10px; border-radius: 999px; color: white;
      font-size: .78rem; font-weight: 600; margin-right: 6px; }}
  .qre-section {{ color: {TEXT_MUTED}; font-size: .8rem; text-transform: uppercase; letter-spacing: .04em; }}
  .qre-old {{ background: #FEF2F2; border-left: 3px solid {RED}; padding: 6px 10px; border-radius: 6px;
      font-size: .9rem; margin: 6px 0; }}
  .qre-new {{ background: #F0FDF4; border-left: 3px solid {GREEN}; padding: 6px 10px; border-radius: 6px;
      font-size: .9rem; margin: 6px 0; }}
  .qre-evidence {{ color: {NAVY}; font-style: italic; font-size: .88rem; }}
  .qre-metric {{ background: {SURFACE}; border-radius: 10px; padding: 8px 10px; text-align: center; }}
  .qre-metric b {{ display: block; font-size: 1.1rem; color: {NAVY}; }}
  .qre-metric span {{ font-size: .72rem; color: {TEXT_MUTED}; text-transform: uppercase; }}
  .qre-muted {{ color: {TEXT_MUTED}; font-size: .85rem; }}
  .qre-footer {{ color: {TEXT_MUTED}; font-size: .75rem; text-align: center; margin-top: 24px; }}
  section[data-testid="stSidebar"] {{ background: {SURFACE}; }}
</style>
"""
