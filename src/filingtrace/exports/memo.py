"""One-page analyst memo (PDF). Every number comes from the review dict."""

from __future__ import annotations

import io

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import KeepInFrame, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..engine import fmt, fmt_signed

INK = colors.HexColor("#1F1D1A")
MUTED = colors.HexColor("#5E574D")
ACCENT = colors.HexColor("#3D6660")
RULE = colors.HexColor("#B9AF9F")
FAIL = colors.HexColor("#9C3B2B")

# Standard PDF fonts use WinAnsi; map the few characters outside it.
_TRANS = str.maketrans({"−": "–", "→": "->", "≥": ">=", "Σ": "sum ", "·": "·", "’": "'", "‘": "'"})


def _t(s: str) -> str:
    return (s or "").translate(_TRANS).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _styles():
    base = dict(fontName="Times-Roman", fontSize=9.7, leading=12.3, textColor=INK, alignment=TA_LEFT)
    return {
        "title": ParagraphStyle("title", fontName="Times-Bold", fontSize=16.5, leading=19.5, textColor=INK),
        "byline": ParagraphStyle("byline", fontName="Helvetica", fontSize=7.6, leading=9.6, textColor=MUTED),
        "h": ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=7.8, leading=9.6, textColor=ACCENT, spaceBefore=8, spaceAfter=2.5),
        "body": ParagraphStyle("body", **base),
        "bullet": ParagraphStyle("bullet", leftIndent=8, bulletIndent=0, **base),
        "small": ParagraphStyle("small", fontName="Helvetica", fontSize=7, leading=8.8, textColor=MUTED),
        "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=7.2, leading=8.6, textColor=INK),
    }


def memo_pdf(review: dict) -> bytes:
    st = _styles()
    h = review["headline"]
    src = {s["fiscal_year"]: s for s in review["sources"]}
    page_of = {f["vintage"]: f["locator"]["printed_page"] for f in review["facts"] if f["table"] == "consumer_nonaccrual_activity"}
    cc = review["check_counts"]
    comp = review["comparative"]
    story = []
    if h and h.get("status") == "ok":
        ch = h["closing"]["change"]
        direction = "rose" if ch > 0 else ("fell" if ch < 0 else "was unchanged")
        why = "as additions outpaced reductions" if h["net_change"]["to"] > 0 else "as reductions exceeded additions"
        title = f"Consumer nonaccrual loans {direction} {abs(ch):,} in {h['to']} {why}"
    else:
        title = "Consumer nonaccrual loan activity review"
    story.append(Paragraph(_t(title), st["title"]))
    story.append(Paragraph(_t(
        f"FilingTrace review memo · JPMorgan Chase & Co. (CIK {review['sources'][0]['cik']}) · consumer, excluding credit card, nonaccrual loan activity · "
        f"FY2023–FY2025 · USD millions · digest {review['digest'][:16]} · prepared by Rahul Gunwani as independent portfolio work from public SEC filings; not affiliated with the issuer."),
        st["byline"]))
    story.append(Spacer(1, 4))

    story.append(Paragraph("SCOPE AND SOURCES", st["h"]))
    lines = []
    for fy in sorted(src, reverse=True):
        s = src[fy]
        lines.append(f"FY{fy} Form 10-K, accession {s['accession']} (filed {s['filing_date']}), MD&amp;A Consumer Credit Portfolio, "
                     f"table 'Nonaccrual loan activity', printed page {page_of.get(s['accession'])}; columns {', '.join('FY'+str(p) for p in s['periods'])}. "
                     f"Facts read from the SEC HTML primary document (SHA-256 {s['original_sha256'][:12]}…).")
    for ln in lines:
        story.append(Paragraph(ln.replace("&amp;", "&").replace("&", "&amp;"), st["bullet"], bulletText="•"))

    story.append(Paragraph("REPORTED ROLL-FORWARD (AS PUBLISHED; FY2023 AND FY2024 FROM THE FY2024 10-K, FY2025 FROM THE FY2025 10-K)", st["h"]))
    data = [["Fiscal year", "Opening", "Additions", "Reductions", "Net change", "Closing", "Source"]]
    for s in review["series"]:
        data.append([s["period"], fmt(s["opening"]), fmt(s["additions"]), fmt(s["reductions_reported"]), fmt(s["net_change_reported"]),
                     fmt(s["closing_reported"]), f"FY{next(x['fiscal_year'] for x in review['sources'] if x['accession'] == s['vintage'])} 10-K"])
    t = Table(data, colWidths=[0.9 * inch, 0.85 * inch, 0.85 * inch, 0.85 * inch, 0.85 * inch, 0.85 * inch, 1.0 * inch])
    t.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8), ("FONT", (0, 1), (-1, -1), "Helvetica", 8.4),
        ("TEXTCOLOR", (0, 0), (-1, -1), INK), ("ALIGN", (1, 0), (5, -1), "RIGHT"),
        ("LINEBELOW", (0, 0), (-1, 0), 0.6, INK), ("LINEBELOW", (0, -1), (-1, -1), 0.4, RULE),
        ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    story.append(t)

    if h and h.get("status") == "ok":
        story.append(Paragraph("ARITHMETIC DECOMPOSITION (DETERMINISTIC)", st["h"]))
        comps = "; ".join(f"{_t(c['label'])} {_t(fmt_signed(c['delta']))}" for c in h["components"])
        rat = {r["id"]: r for r in h["ratios"]}
        story.append(Paragraph(_t(
            f"Ending balance {fmt(h['closing']['from'])} to {fmt(h['closing']['to'])}, change {fmt_signed(h['closing']['change'])} "
            f"({rat['closing_growth']['percent_display']} of the FY2024 closing balance). Net flow moved from {fmt_signed(h['net_change']['from'])} to "
            f"{fmt_signed(h['net_change']['to'])}, a swing of {fmt_signed(h['net_change']['swing'])}: additions {fmt_signed(h['additions']['delta'])} "
            f"({rat['additions_growth']['percent_display']}) less higher total reductions {fmt_signed(h['reductions']['delta'])} ({rat['reductions_growth']['percent_display']}). "
            f"Identity {'holds' if h['identity']['holds'] else 'does not hold'}. Reduction line changes: ") + comps + ".", st["body"]))

    story.append(Paragraph("CHECK OUTCOMES", st["h"]))
    fails = [c for c in review["checks"] if c["status"] != "pass"]
    story.append(Paragraph(_t(
        f"{cc['pass']} of {len(review['checks'])} controls pass ({cc['fail']} fail, {cc['incomplete']} incomplete, {cc['incomparable']} incomparable). "
        "Per period and filing: detailed reductions foot to the reported total (RF-1), additions less reductions equal the reported net change (RF-2), "
        "opening plus net change equals the reported ending balance (RF-3), flows carry the published sign convention (RF-4) and every required line is present (RF-5). "
        "Opening balances equal prior ending balances within and across filings (CT-1). Endpoints tie to total nonaccrual loans in the nonperforming assets table on the same page, "
        "which itself foots by product (XT-1, XT-2). ")
        + _t(f"FY2024 across the two filings: {comp['counts']['match']} of {len(comp['rows'])} lines match, {comp['counts']['break']} break (CV-1).")
        + ("" if not fails else " <font color='#9C3B2B'>Exceptions: " + _t(", ".join(c["id"] for c in fails)) + "</font>"), st["body"]))

    story.append(Paragraph("SOURCE STATEMENT AND ANALYST INTERPRETATION", st["h"]))
    for n in review["narratives"]:
        if h and n["vintage"] == h["vintage"]:
            story.append(Paragraph(_t(f"Filing (FY{src_fy(review, n['vintage'])} 10-K, p. {n['printed_page']}, residential real estate): \"{n['statement']}\""), st["bullet"], bulletText="•"))
    if h and h.get("status") == "ok":
        led = max(h["components"], key=lambda c: c["delta"])
        cited = [n for n in review["narratives"] if n["vintage"] == h["vintage"]]
        cause = ("The filing attributes the change in retained residential real estate nonaccrual loans to the cause quoted above"
                 if cited else "The filing statement for this vintage was not found, so no cause is cited")
        story.append(Paragraph(_t(
            f"Interpretation (analyst, reviewer-editable): the {h['to']} movement is driven by inflows rather than slower resolutions: additions changed "
            f"{fmt_signed(h['additions']['delta'])} against {fmt_signed(h['reductions']['delta'])} for total reductions, the largest reduction increase being "
            f"{led['label'].lower()} ({fmt_signed(led['delta'])}). {cause}; the residential share of the year-end balance moved from "
            f"{share(review, h['vintage'], h['from'])} to {share(review, h['vintage'], h['to'])}. This table cannot apportion the additions change between that cause and others."),
            st["bullet"], bulletText="•"))

    story.append(Paragraph("REQUIRES FURTHER EVIDENCE", st["h"]))
    for q in review["interpretation"]["open_questions"]:
        story.append(Paragraph(_t(q), st["bullet"], bulletText="•"))

    story.append(Spacer(1, 8))
    story.append(Paragraph(_t(
        "Labels: 'nonaccrual balance' = loans on nonaccrual status; 'charge-offs' = the charge-off reduction line of this table; provision for credit losses is not part of this disclosure. "
        "Reductions are published as positive magnitudes and subtracted once. Every figure links to a cell locator in the manifest and the tie-out workbook."), st["small"]))

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=LETTER, leftMargin=0.62 * inch, rightMargin=0.62 * inch, topMargin=0.5 * inch, bottomMargin=0.45 * inch,
                            title="FilingTrace memo — consumer nonaccrual loan activity", author="Rahul Gunwani", subject=f"digest {review['digest']}",
                            creator="FilingTrace", invariant=1)
    frame_w = LETTER[0] - 1.24 * inch
    frame_h = LETTER[1] - 0.95 * inch
    doc.build([KeepInFrame(frame_w, frame_h, story, mode="shrink")])
    return buf.getvalue()


def src_fy(review: dict, accession: str) -> int:
    return next(s["fiscal_year"] for s in review["sources"] if s["accession"] == accession)


def share(review: dict, vintage: str, period: str) -> str:
    date = f"{period[2:]}-12-31"
    c = next((c for c in review["composition"] if c["vintage"] == vintage and c["date"] == date), None)
    if not c or not c["residential_share"]:
        return "n/a"
    return f"{c['residential_share']['percent_display']} ({fmt(c['residential_real_estate']['value'])} of {fmt(c['total']['value'])})"
