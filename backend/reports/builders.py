"""Build CSV, XLSX and PDF reports from the same computed dashboard data the screens show."""
import csv
import io
from datetime import datetime, timezone

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from analytics import engine
from analytics.insights import build_insights


REPORT_TYPES = {
    "executive": "Executive summary",
    "sales": "Sales report",
    "financial": "Financial report",
    "customer": "Customer report",
    "forecast": "Forecast report",
    "quality": "Data quality report",
}
TABLE_KEYS = {
    "executive": ("top_products", "regions", "top_customers"),
    "sales": ("top_products", "categories", "regions"),
    "financial": (),
    "customer": ("top_customers",),
    "forecast": (),
    "quality": (),
}
FINANCIAL_KPIS = ("revenue", "cost", "expense", "profit", "margin", "order", "average")


def collect(dataset, key, start=None, end=None, report_type="executive"):
    if report_type not in REPORT_TYPES:
        raise engine.AnalyticsError("Choose a valid report type.", "bad_report_type")
    data = engine.dashboard(dataset, key, start, end)
    df = engine.build_frame(dataset)
    p = engine.make_period(df, key, start, end)
    data["insights"] = build_insights(df, p)
    data["report_type"] = report_type
    data["report_title"] = REPORT_TYPES[report_type]
    data["extra_tables"] = []
    data["limitations"] = [f"Based on {len(df):,} rows; relative periods end on the latest date in the data ({engine.iso(df['date'].max())})."]
    if report_type == "financial":
        data["kpis"] = [k for k in data["kpis"] if any(w in k["label"].lower() for w in FINANCIAL_KPIS)]
        if "cost" not in df:
            data["limitations"].append("No cost column is mapped, so profit and margin are not available.")
    if report_type == "forecast":
        from analytics import forecast as fc

        try:
            f = fc.forecast(df, "revenue", 3)
            data["extra_tables"].append(("Revenue forecast", ["Period", "Forecast", "Lower", "Upper"], [[r["period"], r["value"], r["lower"], r["upper"]] for r in f["forecast"]]))
            data["extra_tables"].append(("Models compared (back-test)", ["Model", "MAE", "MAPE %"], [[m["model"], m["mae"], m["mape_pct"]] for m in f["models_compared"]]))
            data["limitations"] += f["limitations"]
        except Exception as exc:  # noqa: BLE001 - the report says why instead of failing
            data["limitations"].append(f"Forecast not produced: {exc}")
    if report_type == "customer":
        from analytics import ml

        try:
            sg = ml.segments(df)
            data["extra_tables"].append(("Customer segments", ["Segment", "Customers", "Revenue share %", "Avg days since last purchase"], [[x["name"], x["customers"], x["revenue_share_pct"], x["avg_recency_days"]] for x in sg["segments"]]))
        except Exception as exc:  # noqa: BLE001
            data["limitations"].append(f"Segments not produced: {exc}")
    if report_type == "quality":
        q = dataset.quality_reports.first()
        if q is not None:
            data["extra_tables"].append(("Data quality", ["Check", "Result"], [["Quality score", round(q.score, 1)], ["Rows", q.total_rows], ["Columns", q.total_cols], ["Duplicate rows", q.duplicate_rows], ["Missing values", q.missing_values], ["Invalid records", q.invalid_records]]))
    data["recommendations"] = list(dict.fromkeys(i["suggested_action"] for i in data["insights"] if i["severity"] != "positive"))[:5]
    return data


def _kpi_rows(data):
    rows = []
    for k in data["kpis"]:
        if k["available"]:
            rows.append([k["label"], round(k["value"], 2) if isinstance(k["value"], float) else k["value"], None if k["previous"] is None else round(k["previous"], 2), k["change_pct"]])
        else:
            rows.append([k["label"], "Not available", None, k["reason"]])
    return rows


def _tables(data):
    out = []
    allowed = TABLE_KEYS.get(data.get("report_type", "executive"), ())
    for title, key in (("Top products", "top_products"), ("Categories", "categories"), ("Regions", "regions"), ("Top customers", "top_customers")):
        rows = data.get(key) if key in allowed else None
        if rows:
            out.append((title, ["Name", "Revenue", "Share %", "Orders", "Profit", "Previous revenue", "Change %"], [[r["name"], r["revenue"], r["share_pct"], r["orders"], r["profit"], r["previous_revenue"], r["change_pct"]] for r in rows]))
    out.extend(data.get("extra_tables", []))
    return out


def _header_lines(org_name, dataset, data):
    p = data["period"]
    return [
        ("Report", data.get("report_title", "Executive summary")),
        ("Organization", org_name),
        ("Dataset", dataset.name + (" (sample data)" if dataset.is_demo else "")),
        ("Reporting period", f"{p['label']}: {p['start']} to {p['end']}"),
        ("Compared with", f"{p['previous_start']} to {p['previous_end']}" if p["previous_start"] else "No previous period"),
        ("Generated", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")),
    ]


def build_csv(org_name, dataset, data):
    buf = io.StringIO()
    w = csv.writer(buf)
    for k, v in _header_lines(org_name, dataset, data):
        w.writerow([k, v])
    w.writerow([])
    w.writerow(["KPI", "Value", "Previous period", "Change % / note"])
    w.writerows(_kpi_rows(data))
    for title, head, rows in _tables(data):
        w.writerow([])
        w.writerow([title])
        w.writerow(head)
        w.writerows(rows)
    for title, items in (("Findings", [f"[{i['severity']}] {i['title']}: {i['description']}" for i in data["insights"]]), ("Recommendations", data["recommendations"]), ("Limitations", data["limitations"])):
        w.writerow([])
        w.writerow([title])
        for it in items:
            w.writerow([it])
    w.writerow([])
    w.writerow(["Trend", "Revenue", "Previous period"])
    s = data["series"]
    for i, label in enumerate(s["labels"]):
        w.writerow([label, s["revenue"][i], s["previous_revenue"][i]])
    return buf.getvalue().encode("utf-8-sig")


def build_xlsx(org_name, dataset, data):
    wb = Workbook()
    head_font, head_fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="0B1F3A")

    def sheet(title, header, rows, first=False):
        ws = wb.active if first else wb.create_sheet()
        ws.title = title[:31]
        ws.append(header)
        for c in ws[1]:
            c.font, c.fill = head_font, head_fill
        for r in rows:
            ws.append(r)
        for i, col in enumerate(ws.columns, 1):
            ws.column_dimensions[ws.cell(1, i).column_letter].width = min(max(len(str(c.value or "")) for c in col) + 3, 60)
        return ws

    summary = sheet("Summary", ["Item", "Value", "Previous period", "Change % / note"], [[k, v, None, None] for k, v in _header_lines(org_name, dataset, data)] + [[None] * 4] + _kpi_rows(data), first=True)
    summary.column_dimensions["A"].width = 26
    for title, head, rows in _tables(data):
        sheet(title, head, rows)
    s = data["series"]
    cols = ["Period", "Revenue", "Previous period"] + (["Expenses", "Profit"] if "expenses" in s else [])
    sheet("Trend", cols, [[l, s["revenue"][i], s["previous_revenue"][i]] + ([s["expenses"][i], s["profit"][i]] if "expenses" in s else []) for i, l in enumerate(s["labels"])])
    sheet("Insights", ["Severity", "Insight", "Detail", "Suggested action", "Detected on"], [[i["severity"], i["title"], i["description"], i["suggested_action"], i["detected_on"]] for i in data["insights"]])
    for ws in wb.worksheets:
        for row in ws.iter_rows(min_row=2):
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical="top")
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_pdf(org_name, dataset, data):
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=16 * mm, bottomMargin=16 * mm, title=f"{dataset.name} report")
    styles = getSampleStyleSheet()
    navy = colors.HexColor("#0B1F3A")
    h1, h2, body = styles["Title"], styles["Heading2"], styles["BodyText"]
    h1.textColor = h2.textColor = navy

    def table(head, rows, widths=None):
        t = Table([head] + [["-" if v is None else (f"{v:,.2f}" if isinstance(v, float) else str(v)) for v in r] for r in rows], colWidths=widths, repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), navy), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("FONTSIZE", (0, 0), (-1, -1), 8), ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#C9D3E0")), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F5FA")]), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        return t

    story = [Paragraph(f"{org_name}: business report", h1)]
    for k, v in _header_lines(org_name, dataset, data):
        story.append(Paragraph(f"<b>{k}:</b> {v}", body))
    story += [Spacer(1, 8), Paragraph("Key metrics", h2), table(["KPI", "Value", "Previous", "Change % / note"], [[r[0], r[1], r[2], r[3]] for r in _kpi_rows(data)], [55 * mm, 35 * mm, 35 * mm, 50 * mm])]
    ser = data["series"]
    if len(ser["labels"]) > 1:
        from reportlab.graphics.charts.lineplots import LinePlot
        from reportlab.graphics.shapes import Drawing

        dr = Drawing(170 * mm, 55 * mm)
        lp = LinePlot()
        lp.x, lp.y, lp.width, lp.height = 12 * mm, 8 * mm, 150 * mm, 42 * mm
        lp.data = [[(i, v or 0) for i, v in enumerate(ser["revenue"])]]
        lp.lines[0].strokeColor = colors.HexColor("#2563EB")
        lp.lines[0].strokeWidth = 1.5
        dr.add(lp)
        story += [Spacer(1, 8), Paragraph("Revenue trend", h2), dr]
    for title, head, rows in _tables(data):
        story += [Spacer(1, 8), Paragraph(title, h2), table(head, rows[:10])]
    if data["insights"]:
        story += [Spacer(1, 8), Paragraph("Insights", h2)]
        for i in data["insights"][:8]:
            story.append(Paragraph(f"<b>[{i['severity']}] {i['title']}</b><br/>{i['description']}<br/><i>Suggested action: {i['suggested_action']}</i>", body))
            story.append(Spacer(1, 4))
    for title, items in (("Recommendations", data["recommendations"]), ("Limitations", data["limitations"])):
        if items:
            story += [Spacer(1, 8), Paragraph(title, h2)] + [Paragraph("&bull; " + x, body) for x in items]
    story.append(Spacer(1, 8))
    story.append(Paragraph("All figures are calculated from the dataset named above. Relative periods end on the latest date in the data.", styles["Italic"]))
    doc.build(story)
    return buf.getvalue()


BUILDERS = {
    "csv": (build_csv, "text/csv; charset=utf-8", "csv"),
    "xlsx": (build_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"),
    "pdf": (build_pdf, "application/pdf", "pdf"),
}
