import csv
import io

from flask import g, request, send_file
from reportlab.pdfgen.canvas import Canvas

from portfolio import summary

from .api import api, dates, history, meta
from .http import endpoint, require, response
from .legacy import bp
from .services.analytics import analyze


def analysis():
    return analyze(
        g.db, g.uid, request.args.get("benchmark", g.user["benchmark"]), *dates()
    )


@api.get("/portfolio/history")
@api.get("/portfolio/analytics")
@endpoint()
def performance():
    return response(analysis(), **meta())


@bp.get("/portfolio/history")
@endpoint()
def legacy_history():
    points = analysis()["points"]
    return dict(
        dates=[p["day"].isoformat() for p in points],
        values=[p["equity"] for p in points],
    )


def safe(value):
    return (
        "'" + value
        if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@"))
        else value
    )


@api.get("/reports/transactions.csv")
@endpoint()
def report_csv():
    out = io.StringIO()
    writer = csv.writer(out)
    cols = [
        "id",
        "orderId",
        "symbol",
        "side",
        "quantity",
        "price",
        "fees",
        "net",
        "realised",
        "timestamp",
        "legacyTime",
    ]
    writer.writerow(cols + ["currency", "source", "from", "to"])
    data = history()
    require(len(data) <= 100000, "Narrow the report period to at most 100,000 rows")
    for r in data:
        writer.writerow(
            [safe(r[k]) for k in cols]
            + ["INR", "synthetic" if r["orderId"] else "legacy", *dates()]
        )
    return send_file(
        io.BytesIO(out.getvalue().encode("utf-8-sig")),
        download_name="transactions.csv",
        as_attachment=True,
        mimetype="text/csv",
    )


@api.get("/reports/portfolio.pdf")
@endpoint()
def report_pdf():
    data = analysis()
    p = summary(g.db, g.uid)
    out = io.BytesIO()
    pdf = Canvas(out)
    pdf.setTitle("StockTracker paper portfolio")
    pdf.setFont("Helvetica-Bold", 20)
    pdf.drawString(42, 782, "StockTracker   /   Portfolio report")
    lines = [
        "Synthetic paper trading    |    INR    |    " + meta()["asOf"].isoformat(),
        "Closing sessions     "
        + " to ".join(
            [str(x["day"]) for x in data["points"][:: max(1, len(data["points"]) - 1)]]
        )
        if data["points"]
        else "No completed sessions",
        "Cash "
        + str(p["cash"])
        + "    Equity "
        + str(p["equity"])
        + "    Realised P&L "
        + str(p["realised"]),
        "Benchmark   "
        + data["benchmark"]
        + " synthetic price index. Flow-adjusted daily returns.",
        "252 sessions/year. Zero risk-free rate. Missing values are unavailable.",
        "Returns, drawdown and volatility are fractions. Current holdings follow.",
        "",
    ]
    lines.extend(k + "   " + str(v) for k, v in data["stats"].items() if k != "reasons")
    lines += [
        "",
        "Listing   /   shares   /   average cost   /   value   /   unrealised P&L",
    ]
    lines += [
        "    ".join(
            str(h[k]) for k in ("symbol", "quantity", "average", "value", "unrealised")
        )
        for h in p["holdings"]
    ]
    for i, line in enumerate(lines):
        if i and i % 30 == 0:
            pdf.showPage()
        pdf.setFont("Helvetica", 11)
        pdf.drawString(42, 740 - i % 30 * 22, line)
    pdf.save()
    out.seek(0)
    return send_file(
        out,
        download_name="portfolio.pdf",
        as_attachment=True,
        mimetype="application/pdf",
    )
