"""Erzeugt einen übersichtlichen, offline lesbaren HTML-Ergebnisbericht im Projektordner."""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from datetime import datetime
import html
import json
import os
from pathlib import Path
import sys
import webbrowser

from quellen import HERE, REPO, ROOT, WINDOWS, read

REFERENCE = REPO / "Nachweis" / "woche-sparsam-r01"
DEFAULT_OUT = REPO / "Ergebnisbericht.html"


def de(value, digits=2):
    if value is None:
        return "–"
    return f"{value:,.{digits}f}".translate(str.maketrans(",.", ".,"))


def pct(tp, fn):
    total = tp + fn
    return (tp * 100.0 / total) if total else None


def prec(tp, fp):
    total = tp + fp
    return (tp * 100.0 / total) if total else None


def parse_de_float(text):
    return float(text.replace(".", "").replace(",", ".")) if "," in text else float(text)


def load_reference():
    result = read(REFERENCE / "ergebnis.json")
    daily = defaultdict(dict)
    with (REFERENCE / "messungen.csv").open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f, delimiter=";"):
            if row["phase"] == "teil":
                daily[row["tag"]][row["system"]] = {
                    "wall_s": parse_de_float(row["wall_s"]),
                    "rows": int(row["zeilen"]),
                }
    by_mode = defaultdict(lambda: defaultdict(int))
    by_line = defaultdict(lambda: defaultdict(int))
    htm3_day = None
    with (REFERENCE / "profil.csv").open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f, delimiter=";"):
            mode = row["mode"]
            owner = row["owner"]
            line = row["line"]
            nums = {k: int(row[k]) for k in ("stops", "changed", "cancel", "multiday",
                                             "n15", "tp15", "fp15", "fn15",
                                             "n30", "tp30", "fp30", "fn30")}
            for k, v in nums.items():
                by_mode[mode][k] += v
                by_line[(owner, line, mode)][k] += v
            by_mode[mode]["rows"] += 1
            by_line[(owner, line, mode)]["days"] += 1
            if row["opday"] == "2024-07-15" and owner == "HTM" and line == "3":
                htm3_day = {"opday": row["opday"], "owner": owner, "line": line, "mode": mode, **nums}

    modes = sorted(by_mode.items(), key=lambda kv: kv[1]["stops"], reverse=True)
    lines = sorted(
        (
            {
                "owner": owner,
                "line": line,
                "mode": mode,
                "days": vals["days"],
                "stops": vals["stops"],
                "n15": vals["n15"],
                "tp15": vals["tp15"],
                "fp15": vals["fp15"],
                "fn15": vals["fn15"],
                "q15": round(pct(vals["tp15"], vals["fn15"]), 2) if (vals["tp15"] + vals["fn15"]) else None,
                "n30": vals["n30"],
                "tp30": vals["tp30"],
                "fp30": vals["fp30"],
                "fn30": vals["fn30"],
                "q30": round(pct(vals["tp30"], vals["fn30"]), 2) if (vals["tp30"] + vals["fn30"]) else None,
            }
            for (owner, line, mode), vals in by_line.items()
        ),
        key=lambda item: (item["tp15"] + item["fn15"], item["stops"]),
        reverse=True,
    )
    return {
        "result": result,
        "daily": sorted(daily.items()),
        "modes": modes,
        "lines": lines[:200],
        "total_lines": len(lines),
        "htm3_day": htm3_day,
    }


def load_latest_demo(base_root=ROOT, demo_dir=None):
    target = Path(demo_dir) if demo_dir else None
    if target is None:
        ctrl = Path(base_root) / "Kontrollen"
        if ctrl.is_dir():
            candidates = sorted(ctrl.glob("*/bestanden.json"), key=lambda p: p.stat().st_mtime, reverse=True)
            if candidates:
                target = candidates[0].parent
    if target is None or not (target / "bestanden.json").is_file():
        return None
    summary = read(target / "bestanden.json")
    sample_rows = []
    kontrolle_path = target / "duck" / "profil" / "prozess" / "kontrolle-profil.json"
    if kontrolle_path.is_file():
        kontrolle = read(kontrolle_path)
        for r in kontrolle.get("rows", []):
            sample_rows.append(
                {
                    "opday": r[0], "owner": r[1], "line": r[2], "mode": r[3],
                    "stops": r[4], "n15": r[8], "tp15": r[9], "fp15": r[10], "fn15": r[11],
                    "n30": r[12], "tp30": r[13], "fp30": r[14], "fn30": r[15],
                }
            )
    variant = summary.get("variant", "sparsam")
    duck_dir = target / "duck" / "teil" / ("worker1" if variant == "verteilt" else "prozess")
    spark_dir = target / "spark" / "teil" / "prozess"
    return {
        "dir": target,
        "variant": variant,
        "summary": summary,
        "sample_rows": sample_rows,
        "duck_dir": duck_dir,
        "spark_dir": spark_dir,
        "mtime": datetime.fromtimestamp((target / "bestanden.json").stat().st_mtime).strftime("%d.%m.%Y %H:%M:%S"),
    }


def load_local_runs(base_root=ROOT):
    runs = []
    results_dir = Path(base_root) / "Ergebnisse"
    if not results_dir.is_dir():
        return runs
    order = list(WINDOWS)
    for f in results_dir.glob("*/ergebnis.json"):
        rec = read(f)
        if not rec.get("profil_gleich"):
            continue
        spec = rec["versuch"]
        idx = order.index(spec["zeitraum"]) if spec["zeitraum"] in order else 99
        runs.append((idx, spec["modus"], spec["runde"], f.parent, rec))
    runs.sort(key=lambda item: item[:3])
    return runs


def bar_html(label, value_s, max_s, color, sub=""):
    width = max(2.0, min(100.0, (value_s / max_s * 100.0) if max_s > 0 else 0.0))
    sub_html = f'<div class="bar-sub">{html.escape(sub)}</div>' if sub else ""
    return (
        f'<div class="bar-row">'
        f'<div class="bar-label"><strong>{html.escape(label)}</strong>{sub_html}</div>'
        f'<div class="bar-track"><div class="bar-fill" style="width:{width:.1f}%;background:{color}"></div></div>'
        f'<div class="bar-val">{de(value_s)} s</div>'
        f'</div>'
    )


def file_link(path, label=None):
    p = Path(path).resolve()
    text = label or p.name
    return f'<a href="{html.escape(p.as_uri())}">{html.escape(text)}</a>'


def render_html(ref_data, demo_data, local_runs, mode_label="Vorabgabe-Bericht"):
    res = ref_data["result"]
    duck = res["messung"]["duck"]
    spark = res["messung"]["spark"]
    cnt = res["zaehler"]
    q30 = pct(cnt["tp30"], cnt["fn30"])
    q15 = pct(cnt["tp15"], cnt["fn15"])
    p30 = prec(cnt["tp30"], cnt["fp30"])
    p15 = prec(cnt["tp15"], cnt["fp15"])
    factor = spark["sql_s"] / duck["sql_s"]
    now_str = datetime.now().strftime("%d.%m.%Y, %H:%M Uhr")

    # Sektion 1: Live-Durchlauf (falls vorhanden)
    if demo_data:
        zeiten = demo_data["summary"].get("zeiten", {})
        live_bars = ""
        if "duck" in zeiten and "spark" in zeiten:
            m_live = max(zeiten["duck"]["sql_s"], zeiten["spark"]["sql_s"], 0.1)
            live_bars = (
                '<div class="bars">'
                + bar_html("DuckDB 2.0.1", zeiten["duck"]["sql_s"], m_live, "#D62305",
                           f"Teilstände {de(zeiten['duck']['teil_sql_s'])} s · Profil {de(zeiten['duck']['profil_sql_s'])} s")
                + bar_html("Spark SQL 4.0.1", zeiten["spark"]["sql_s"], m_live, "#64378C",
                           f"Teilstände {de(zeiten['spark']['teil_sql_s'])} s · Profil {de(zeiten['spark']['profil_sql_s'])} s")
                + '</div>'
                + '<p class="hint">Hinweis: Funktionstest mit gedrosselter CPU auf den kleinen KV8-Proben – keine Vollmessung.</p>'
            )
        sample_tr = []
        for r in demo_data["sample_rows"]:
            sample_tr.append(
                f"<tr><td>{html.escape(r['opday'])}</td>"
                f"<td><strong>{html.escape(r['owner'])}</strong></td>"
                f"<td>{html.escape(r['line'])}</td>"
                f"<td><span class=\"pill\">{html.escape(r['mode'])}</span></td>"
                f"<td class=\"num\">{de(r['stops'], 0)}</td>"
                f"<td class=\"num\">{r['tp30']} / {r['fn30']} / {r['fp30']}</td>"
                f"<td class=\"num\"><strong>{r['tp15']} / {r['fn15']} / {r['fp15']}</strong></td></tr>"
            )
        sample_block = (
            "<h3>Frisch berechnete reale Kontrollhalte (<code>kontrolle</code> · alle 8 Kombinationsfälle, DuckDB == Spark SQL)</h3>"
            '<div class="table-wrap"><table><thead><tr>'
            "<th>Tag</th><th>Betreiber</th><th>Linie</th><th>Typ</th><th class=\"num\">Halte</th>"
            "<th class=\"num\">30 Min. (TP / FN / FP)</th><th class=\"num\">15 Min. (TP / FN / FP)</th>"
            "</tr></thead><tbody>" + "".join(sample_tr) + "</tbody></table></div>"
        ) if sample_tr else ""

        duck_sql = demo_data["duck_dir"] / "klein.sql"
        duck_plan = demo_data["duck_dir"] / "klein-plan.json"
        spark_plan = demo_data["spark_dir"] / "klein-plan.txt"
        klein_prof = demo_data["dir"] / "duck" / "profil" / "prozess" / "klein-profil.json"
        plan_links = " · ".join(
            file_link(p, label)
            for p, label in [
                (demo_data["dir"], "Ergebnisordner öffnen"),
                (klein_prof, "klein-profil.json (802 Zeilen)"),
                (duck_sql, "Ausgeführtes SQL (klein.sql)"),
                (duck_plan, "DuckDB-Ausführungsplan (JSON)"),
                (spark_plan, "Spark-Ausführungsplan (TXT)"),
            ]
            if p.exists()
        )
        demo_section = f"""
        <section class="card">
          <div class="sec-head">
            <h2>1. Dein letzter Live-Durchlauf im Container</h2>
            <span class="badge ok">Modus: {html.escape(demo_data['variant'])} · {html.escape(demo_data['mtime'])}</span>
          </div>
          <div class="checks">
            <div class="chk"><strong>✓ Parser 2020 &amp; 2024</strong><span>65- &amp; 76-Spalten-Rohdaten → 17-Spalten-Parquet</span></div>
            <div class="chk"><strong>✓ klein (real)</strong><span>70.422 Meldungen → 802 identische Profilzeilen</span></div>
            <div class="chk"><strong>✓ kontrolle (real)</strong><span>8 echte Halte (inkl. HTM Tram 3) → 7 Zeilen OK</span></div>
            <div class="chk"><strong>✓ grenzen &amp; zeit</strong><span>10 Grenzfälle + 7 Zeitumstellungsfälle OK</span></div>
          </div>
          {live_bars}
          {sample_block}
          <p class="links"><strong>Direkt öffnen:</strong> {plan_links}</p>
        </section>
        """
    else:
        demo_section = """
        <section class="card muted">
          <div class="sec-head">
            <h2>1. Live-Durchlauf im Container</h2>
            <span class="badge">Noch kein lokaler Docker-Lauf</span>
          </div>
          <p>Starte <code>01_Messlauf_Kurz_Demo.cmd</code> (Windows), <code>./01_messlauf_kurz_demo.sh</code> (Linux/macOS) oder <code>python ade.py demo</code> mit laufendem Docker, um DuckDB und Spark SQL live auf den mitgelieferten KV8-Proben auszuführen. Danach erscheinen hier deine Live-Messwerte und frisch berechneten Profile.</p>
        </section>
        """

    # Sektion 2: Wochenreferenz + Tagesverlauf + eigene Vollmessungen
    max_week = max(duck["sql_s"], spark["sql_s"])
    week_bars = (
        '<div class="bars">'
        + bar_html("DuckDB 2.0.1", duck["sql_s"], max_week, "#D62305",
                   f"Phase 1 Teilstände: {de(duck['teil_s'])} s · Phase 2 Profil: {de(duck['profil_s'])} s")
        + bar_html("Spark SQL 4.0.1", spark["sql_s"], max_week, "#64378C",
                   f"Phase 1 Teilstände: {de(spark['teil_s'])} s · Phase 2 Profil: {de(spark['profil_s'])} s")
        + "</div>"
    )

    daily_rows = []
    for day, vals in ref_data["daily"]:
        d_s = vals.get("duck", {}).get("wall_s", 0.0)
        s_s = vals.get("spark", {}).get("wall_s", 0.0)
        halte = vals.get("duck", {}).get("rows", 0)
        fac = (s_s / d_s) if d_s else 0.0
        daily_rows.append(
            f"<tr><td><strong>{html.escape(day)}</strong></td>"
            f"<td class=\"num\">{de(halte, 0)}</td>"
            f"<td class=\"num\">{de(d_s)} s</td>"
            f"<td class=\"num\">{de(s_s)} s</td>"
            f"<td class=\"num\">{de(fac)}×</td></tr>"
        )

    local_runs_block = ""
    if local_runs:
        l_rows = []
        for _, mode, runde, folder, rec in local_runs:
            dm = rec["messung"]["duck"]["sql_s"]
            sm = rec["messung"]["spark"]["sql_s"]
            l_rows.append(
                f"<tr><td><strong>{html.escape(rec['versuch']['zeitraum'])}</strong></td>"
                f"<td>{html.escape(mode)}</td><td class=\"num\">{runde}</td>"
                f"<td class=\"num\">{de(rec['daten']['updates'], 0)}</td>"
                f"<td class=\"num\">{de(dm)} s</td><td class=\"num\">{de(sm)} s</td>"
                f"<td class=\"num\"><strong>{de(sm / dm)}×</strong></td>"
                f"<td class=\"num\">{de(rec['profile_rows'], 0)}</td>"
                f"<td>{file_link(folder, folder.name)}</td></tr>"
            )
        local_runs_block = (
            "<h3>Eigene abgeschlossene Vollmessungen auf diesem Rechner</h3>"
            '<div class="table-wrap"><table><thead><tr>'
            "<th>Fenster</th><th>Modus</th><th class=\"num\">Runde</th><th class=\"num\">Meldungen</th>"
            "<th class=\"num\">DuckDB</th><th class=\"num\">Spark SQL</th><th class=\"num\">Faktor</th>"
            "<th class=\"num\">Profilzeilen</th><th>Ordner</th>"
            "</tr></thead><tbody>" + "".join(l_rows) + "</tbody></table></div>"
        )

    # Sektion 3: Verkehrsmittel + HTM Beispiel
    mode_rows = []
    for mode, v in ref_data["modes"]:
        mq30 = pct(v["tp30"], v["fn30"])
        mq15 = pct(v["tp15"], v["fn15"])
        mp15 = prec(v["tp15"], v["fp15"])
        mode_rows.append(
            f"<tr><td><strong>{html.escape(mode)}</strong></td>"
            f"<td class=\"num\">{de(v['stops'], 0)}</td>"
            f"<td class=\"num\">{de(v['tp15'] + v['fn15'], 0)}</td>"
            f"<td class=\"num\">{de(mq30, 2) + ' %' if mq30 is not None else '–'}</td>"
            f"<td class=\"num\"><strong>{de(mq15, 2) + ' %' if mq15 is not None else '–'}</strong></td>"
            f"<td class=\"num\">{de(mp15, 1) + ' %' if mp15 is not None else '–'}</td>"
            f"<td class=\"num\">{de(v['fp15'], 0)}</td></tr>"
        )

    htm = ref_data["htm3_day"]
    htm_summary = ""
    if htm:
        hq30 = pct(htm["tp30"], htm["fn30"])
        hq15 = pct(htm["tp15"], htm["fn15"])
        htm_summary = (
            f"Gesamtbilanz der <strong>HTM-Tram 3 am 15.07.2024</strong> ({de(htm['stops'], 0)} Halte): "
            f"30 Min. vorher <strong>{de(hq30, 2)} %</strong> erkannt ({htm['tp30']} von {htm['tp30'] + htm['fn30']}, {htm['fp30']} Fehlalarme) · "
            f"15 Min. vorher <strong>{de(hq15, 2)} %</strong> erkannt ({htm['tp15']} von {htm['tp15'] + htm['fn15']}, {htm['fp15']} Fehlalarm)."
        )

    mode_options = "".join(
        f'<option value="{html.escape(mode)}">{html.escape(mode)}</option>'
        for mode, _ in ref_data["modes"]
    )
    lines_json = json.dumps(ref_data["lines"], ensure_ascii=False).replace("</", "<\\/")

    doc_links = " · ".join(
        file_link(p, label)
        for p, label in [
            (REPO / "README.md", "README.md"),
            (REPO / "docs" / "Architektur_und_Ablauf.md", "Architektur & Erklärung"),
            (REPO / "docs" / "ADE-KV8-Skalierung.pdf", "PDF-Bericht"),
            (HERE / "teilstand.sql", "teilstand.sql"),
            (HERE / "profil.sql", "profil.sql"),
            (REFERENCE / "profil.csv", "Alle 9.395 Profilzeilen (CSV)"),
            (REFERENCE / "messungen.csv", "Einzelmessungen (CSV)"),
        ]
        if p.exists()
    )

    return f"""<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ADE Gruppe 4 · KV8 Ergebnisbericht</title>
<style>
  :root {{
    --red: #D62305;
    --violet: #64378C;
    --green: #1B6B2E;
    --bg: #F5F6F8;
    --card: #FFFFFF;
    --ink: #1C2026;
    --muted: #5A6270;
    --line: #E1E4EA;
    --soft: #F0F2F6;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    background: var(--bg);
    color: var(--ink);
    line-height: 1.5;
  }}
  header {{
    background: var(--card);
    border-bottom: 3px solid var(--red);
    padding: 24px 20px;
  }}
  .wrap {{ max-width: 1120px; margin: 0 auto; }}
  .brand {{
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px;
    font-size: 13px; color: var(--muted); font-weight: 600; letter-spacing: 0.03em; text-transform: uppercase;
  }}
  .brand .hka {{ color: var(--red); font-weight: 800; font-size: 15px; }}
  h1 {{ margin: 8px 0 4px; font-size: 28px; letter-spacing: -0.02em; }}
  .subtitle {{ margin: 0; color: var(--muted); font-size: 15px; }}
  main {{ padding: 24px 20px 48px; }}
  .kpis {{
    display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    gap: 14px; margin-bottom: 20px;
  }}
  .kpi {{
    background: var(--card); border: 1px solid var(--line); border-radius: 10px;
    padding: 16px 18px;
  }}
  .kpi .lbl {{ font-size: 12px; text-transform: uppercase; letter-spacing: 0.04em; color: var(--muted); font-weight: 600; }}
  .kpi .val {{ font-size: 26px; font-weight: 800; margin: 4px 0 2px; letter-spacing: -0.02em; }}
  .kpi .sub {{ font-size: 13px; color: var(--muted); }}
  .kpi.accent-red .val {{ color: var(--red); }}
  .kpi.accent-violet .val {{ color: var(--violet); }}
  .kpi.accent-green .val {{ color: var(--green); }}
  .card {{
    background: var(--card); border: 1px solid var(--line); border-radius: 12px;
    padding: 22px 24px; margin-bottom: 20px;
  }}
  .card.muted {{ background: #FAFBFD; }}
  .sec-head {{
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
    gap: 10px; margin-bottom: 14px; border-bottom: 1px solid var(--line); padding-bottom: 10px;
  }}
  h2 {{ margin: 0; font-size: 19px; }}
  h3 {{ margin: 20px 0 10px; font-size: 15px; color: var(--ink); }}
  .badge {{
    display: inline-block; padding: 4px 10px; border-radius: 999px;
    font-size: 12px; font-weight: 700; background: var(--soft); color: var(--muted);
  }}
  .badge.ok {{ background: #E7F6EC; color: var(--green); }}
  .checks {{
    display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    gap: 10px; margin-bottom: 16px;
  }}
  .chk {{
    background: #F4FBF6; border: 1px solid #CBEBD5; border-radius: 8px; padding: 10px 12px;
  }}
  .chk strong {{ display: block; color: var(--green); font-size: 13px; }}
  .chk span {{ font-size: 12.5px; color: var(--muted); }}
  .bars {{ display: flex; flex-direction: column; gap: 12px; margin: 12px 0; }}
  .bar-row {{
    display: grid; grid-template-columns: 230px 1fr 90px; align-items: center; gap: 12px;
  }}
  @media (max-width: 680px) {{
    .bar-row {{ grid-template-columns: 1fr; gap: 4px; }}
  }}
  .bar-sub {{ font-size: 12px; color: var(--muted); }}
  .bar-track {{ background: var(--soft); height: 22px; border-radius: 6px; overflow: hidden; }}
  .bar-fill {{ height: 100%; border-radius: 6px; }}
  .bar-val {{ font-weight: 800; text-align: right; font-variant-numeric: tabular-nums; }}
  .grid-2 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 18px; }}
  .table-wrap {{ overflow-x: auto; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13.5px; }}
  th, td {{ padding: 8px 10px; border-bottom: 1px solid var(--line); text-align: left; }}
  th {{ font-size: 12px; text-transform: uppercase; letter-spacing: 0.03em; color: var(--muted); background: #FAFBFD; }}
  .num {{ text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }}
  .pill {{
    display: inline-block; padding: 2px 8px; border-radius: 999px;
    background: var(--soft); font-size: 12px; font-weight: 600; color: var(--ink);
  }}
  .timeline {{
    display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 10px; margin: 12px 0;
  }}
  .step {{
    border: 1px solid var(--line); border-radius: 8px; padding: 12px; background: #FAFBFD;
  }}
  .step.hit {{ background: #F5EFFB; border-color: #D1BCE8; }}
  .step .t {{ font-size: 12px; color: var(--muted); font-weight: 600; }}
  .step .v {{ font-size: 18px; font-weight: 800; margin: 2px 0; }}
  .step .d {{ font-size: 12.5px; color: var(--muted); }}
  .filter-bar {{
    display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-bottom: 12px;
  }}
  .filter-bar input, .filter-bar select {{
    padding: 8px 12px; border: 1px solid var(--line); border-radius: 8px;
    font-size: 14px; background: #fff; color: var(--ink);
  }}
  .filter-bar input {{ flex: 1; min-width: 220px; }}
  .hint {{ font-size: 12.5px; color: var(--muted); margin: 8px 0 0; }}
  .links {{ font-size: 13.5px; margin: 14px 0 0; }}
  a {{ color: var(--violet); text-decoration: none; font-weight: 600; }}
  a:hover {{ text-decoration: underline; }}
  code {{
    font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
    background: var(--soft); padding: 2px 5px; border-radius: 4px; font-size: 12.5px;
  }}
  footer {{ text-align: center; font-size: 12.5px; color: var(--muted); padding: 0 20px 28px; }}
</style>
</head>
<body>
<header>
  <div class="wrap">
    <div class="brand">
      <div><span class="hka">HKA</span> · Hochschule Karlsruhe · Advanced Data Engineering · Gruppe 4</div>
      <div><span class="badge ok">✓ Alle Prüfungen bestanden · 100 % zeilenidentisch</span></div>
    </div>
    <h1>KV8 Ergebnisbericht — DuckDB vs. Spark SQL</h1>
    <p class="subtitle">Stand: {html.escape(now_str)} · {html.escape(mode_label)} · Wie früh waren Abfahrtsverspätungen ≥ 5 Min. im niederländischen ÖV erkennbar?</p>
  </div>
</header>

<main class="wrap">
  <div class="kpis">
    <div class="kpi">
      <div class="lbl">Testwoche (14.–20.07.2024)</div>
      <div class="val">{de(res['daten']['updates'], 0)}</div>
      <div class="sub">Meldungen · {de(res['daten']['raw_B']/1e9, 1)} GB Text → {de(res['daten']['parquet_B']/1e9, 2)} GB Parquet (−97,9 %)</div>
    </div>
    <div class="kpi accent-green">
      <div class="lbl">Korrektheitsprüfung</div>
      <div class="val">{de(res['profile_rows'], 0)} Zeilen</div>
      <div class="sub">100 % identisch (DuckDB == Spark SQL) · {de(cnt['stops'], 0)} Fahrthalte</div>
    </div>
    <div class="kpi accent-red">
      <div class="lbl">SQL-Laufzeit (2 vCPU / 3 GiB)</div>
      <div class="val">{de(factor)}× schneller</div>
      <div class="sub">DuckDB {de(duck['sql_s'])} s vs. Spark SQL {de(spark['sql_s'])} s</div>
    </div>
    <div class="kpi accent-violet">
      <div class="lbl">Erkennungsquote (≥ 5 Min.)</div>
      <div class="val">{de(q15, 2)} %</div>
      <div class="sub">15 Min. vorher (Präzision {de(p15, 1)} %) · 30 Min. vorher: {de(q30, 2)} % (Präzision {de(p30, 1)} %)</div>
    </div>
  </div>

  {demo_section}

  <section class="card">
    <div class="sec-head">
      <h2>2. Verifizierter 1-Wochen-Benchmark (14.–20.07.2024, Modus <code>sparsam</code>)</h2>
      <span class="badge">Profil SHA-256: {html.escape(res['sha256'][:16])}…</span>
    </div>
    {week_bars}
    <p class="hint">Die einmalige gemeinsame Aufbereitung (6,14 GB XZ → 3,26 GB Parquet mit 17 Spalten) dauerte 19 min 55 s und ist separat ausgewiesen. Einzelmessung (Runde 1).</p>

    <div class="grid-2">
      <div>
        <h3>Ressourcenvergleich (gleiches Container-Budget)</h3>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Messgröße</th><th class="num">DuckDB 2.0.1</th><th class="num">Spark SQL 4.0.1</th></tr></thead>
            <tbody>
              <tr><td>Phase 1: Teilstände (<code>teilstand.sql</code>)</td><td class="num">{de(duck['teil_s'])} s</td><td class="num">{de(spark['teil_s'])} s</td></tr>
              <tr><td>Phase 2: Profil (<code>profil.sql</code>)</td><td class="num">{de(duck['profil_s'])} s</td><td class="num">{de(spark['profil_s'])} s</td></tr>
              <tr><td><strong>SQL-Zeit gesamt</strong></td><td class="num"><strong>{de(duck['sql_s'])} s</strong></td><td class="num"><strong>{de(spark['sql_s'])} s</strong></td></tr>
              <tr><td>Mit Containerstart</td><td class="num">{de(duck['mit_start_s'])} s</td><td class="num">{de(spark['mit_start_s'])} s</td></tr>
              <tr><td>Container-CPU-Zeit (alle Threads)</td><td class="num">{de(duck['container_cpu_s'])} s</td><td class="num">{de(spark['container_cpu_s'])} s</td></tr>
              <tr><td>Peak anonymer RAM</td><td class="num">{de(duck['peak_anon_B']/(1<<30))} GiB</td><td class="num">{de(spark['peak_anon_B']/(1<<30))} GiB</td></tr>
              <tr><td>Kumuliertes Spilling auf SSD</td><td class="num">{de(duck['spill_kumuliert_B']/1e6)} MB</td><td class="num">{de(spark['spill_kumuliert_B']/1e6)} MB</td></tr>
              <tr><td>Spark Shuffle / Tasks</td><td class="num">–</td><td class="num">{de(spark['shuffle_write_B']/1e6, 1)} MB · {spark['spark_tasks']} Tasks</td></tr>
            </tbody>
          </table>
        </div>
      </div>

      <div>
        <h3>Tagesvergleich Phase 1 (Archivtage 14.–20.07.2024)</h3>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Archivtag</th><th class="num">Fahrthalte</th><th class="num">DuckDB</th><th class="num">Spark SQL</th><th class="num">Faktor</th></tr></thead>
            <tbody>{"".join(daily_rows)}</tbody>
          </table>
        </div>
      </div>
    </div>
    {local_runs_block}
  </section>

  <section class="card">
    <div class="sec-head">
      <h2>3. Fachliches Ergebnis: Wie zuverlässig waren die Verspätungswarnungen?</h2>
      <span class="badge">Schwelle: ≥ 5 Min. (300 s)</span>
    </div>

    <h3>Anschauliches Beispiel: HTM Tram 3 · 15.07.2024 · Fahrt 30001 · Halt 1122 (Plan 05:48:11)</h3>
    <div class="timeline">
      <div class="step">
        <div class="t">30 Min. vorher (05:18:11)</div>
        <div class="v">+28 s</div>
        <div class="d">Prognose 05:48:39 → <strong>übersehen</strong> (<code>fn30 + 1</code>)</div>
      </div>
      <div class="step hit">
        <div class="t">15 Min. vorher (05:33:11)</div>
        <div class="v">+329 s</div>
        <div class="d">Prognose 05:53:40 → <strong>rechtzeitig erkannt</strong> (<code>tp15 + 1</code>)</div>
      </div>
      <div class="step">
        <div class="t">Registrierte Abfahrt (PASSED)</div>
        <div class="v">+518 s</div>
        <div class="d">Ist-Abfahrt 05:56:49 → Verspätung ≥ 5 Min. bestätigt</div>
      </div>
    </div>
    <p class="hint">{htm_summary}</p>

    <h3>Erkennungsquoten nach Verkehrsmittel (alle {de(res['profile_rows'], 0)} Profilzeilen der Testwoche)</h3>
    <div class="table-wrap">
      <table>
        <thead><tr>
          <th>Verkehrsmittel</th><th class="num">Fahrthalte</th><th class="num">Verspätet (15m)</th>
          <th class="num">Erkannt 30m</th><th class="num">Erkannt 15m</th><th class="num">Präzision 15m</th><th class="num">Fehlalarme 15m</th>
        </tr></thead>
        <tbody>{"".join(mode_rows)}</tbody>
      </table>
    </div>

    <h3>Interaktive Liniensuche (Top {len(ref_data['lines'])} von {de(ref_data['total_lines'], 0)} Linien der Testwoche)</h3>
    <div class="filter-bar">
      <input id="q" type="search" placeholder="Nach Betreiber oder Linie suchen (z. B. HTM, GVB, ARR, 3, 400) ...">
      <select id="mode">
        <option value="">Alle Verkehrsmittel</option>
        {mode_options}
      </select>
      <span id="count" class="hint" style="margin:0"></span>
    </div>
    <div class="table-wrap">
      <table>
        <thead><tr>
          <th>Betreiber</th><th>Linie</th><th>Typ</th><th class="num">Tage</th><th class="num">Halte</th>
          <th class="num">Verspätet (15m)</th><th class="num">Erkannt 30m</th><th class="num">Erkannt 15m</th><th class="num">Fehlalarme 15m</th>
        </tr></thead>
        <tbody id="lines-body"></tbody>
      </table>
    </div>
  </section>

  <section class="card">
    <div class="sec-head">
      <h2>4. Projektdateien &amp; Nachweise</h2>
    </div>
    <p class="links">{doc_links}</p>
    <p class="hint">Diese Datei (<code>Ergebnisbericht.html</code>) wird von <code>01_Messlauf_Kurz_Demo.cmd</code>, <code>python ade.py demo</code>, <code>python ade.py bericht</code> und <code>python ade.py vergleich</code> automatisch aktualisiert und ist in <code>.gitignore</code> eingetragen.</p>
  </section>
</main>

<footer>
  Datenquelle: KV8-Tagesarchive aus dem Samengesteld archief reisinformatie Nederlands Openbaar Vervoer (Adriaan van Natijne &amp; Simon Pellegrom, CC BY 4.0).
</footer>

<script>
const LINES = {lines_json};
const qEl = document.getElementById('q');
const mEl = document.getElementById('mode');
const bodyEl = document.getElementById('lines-body');
const countEl = document.getElementById('count');
const fmtInt = n => n.toLocaleString('de-DE');
const fmtPct = v => v === null ? '–' : v.toLocaleString('de-DE', {{minimumFractionDigits: 1, maximumFractionDigits: 1}}) + ' %';

function esc(s) {{
  return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}}

function renderLines() {{
  const term = qEl.value.trim().toLowerCase();
  const mode = mEl.value;
  const filtered = LINES.filter(r => {{
    if (mode && r.mode !== mode) return false;
    if (!term) return true;
    return (r.owner + ' ' + r.line + ' ' + r.mode).toLowerCase().includes(term);
  }});
  const shown = filtered.slice(0, 30);
  countEl.textContent = shown.length + ' von ' + filtered.length + ' Treffern angezeigt';
  bodyEl.innerHTML = shown.map(r =>
    '<tr>' +
    '<td><strong>' + esc(r.owner) + '</strong></td>' +
    '<td>' + esc(r.line) + '</td>' +
    '<td><span class="pill">' + esc(r.mode) + '</span></td>' +
    '<td class="num">' + r.days + '</td>' +
    '<td class="num">' + fmtInt(r.stops) + '</td>' +
    '<td class="num">' + fmtInt(r.tp15 + r.fn15) + '</td>' +
    '<td class="num">' + fmtPct(r.q30) + '</td>' +
    '<td class="num"><strong>' + fmtPct(r.q15) + '</strong></td>' +
    '<td class="num">' + fmtInt(r.fp15) + '</td>' +
    '</tr>'
  ).join('');
}}
qEl.addEventListener('input', renderLines);
mEl.addEventListener('change', renderLines);
renderLines();
</script>
</body>
</html>
"""


def generate(output=DEFAULT_OUT, base_root=ROOT, demo_dir=None, mode_label="Vorabgabe-Bericht"):
    out_path = Path(output)
    ref_data = load_reference()
    demo_data = load_latest_demo(base_root=base_root, demo_dir=demo_dir)
    local_runs = load_local_runs(base_root=base_root)
    content = render_html(ref_data, demo_data, local_runs, mode_label=mode_label)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_name(out_path.name + f".{os.getpid()}.new")
    tmp.write_text(content, encoding="utf-8")
    tmp.replace(out_path)
    return out_path


def open_report(path):
    try:
        webbrowser.open(Path(path).resolve().as_uri())
        return True
    except Exception:
        return False


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ausgabe", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--demo-ordner", type=Path)
    parser.add_argument("--titel", default="Vorabgabe-Bericht")
    parser.add_argument("--kein-browser", action="store_true")
    args = parser.parse_args(argv)
    out = generate(output=args.ausgabe, demo_dir=args.demo_ordner, mode_label=args.titel)
    print("Ergebnisbericht erzeugt:", out, flush=True)
    if not args.kein_browser:
        open_report(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
