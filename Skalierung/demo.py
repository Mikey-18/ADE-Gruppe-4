"""Ein-Befehl-Demo für die Vorabgabe: Offline-Prüfung, automatisches Setup und Live-Vergleich."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from basis import TAG, find_docker, require_budget, resolve_image, server
from bericht import generate as generate_report, open_report
from dockerjobs import BUDGETS
from nachpruefen import inspect
from quellen import HERE, REPO, ROOT, SETTINGS, read

REFERENCE = REPO / "Nachweis" / "woche-sparsam-r01"


def heading(step, title):
    print(f"\n{'=' * 72}", flush=True)
    print(f"[{step}] {title}", flush=True)
    print("=" * 72, flush=True)


def run_child(script, *args, extra_env=None):
    cmd = [sys.executable, "-B", "-X", "utf8", "-u", str(HERE / script), *map(str, args)]
    return subprocess.call(cmd, env={**os.environ, **(extra_env or {})})


def de(value, digits=2):
    return f"{value:,.{digits}f}".translate(str.maketrans(",.", ".,"))


def print_reference_summary():
    ref = read(REFERENCE / "ergebnis.json")
    duck = ref["messung"]["duck"]
    spark = ref["messung"]["spark"]
    cnt = ref["zaehler"]
    q30 = cnt["tp30"] * 100 / (cnt["tp30"] + cnt["fn30"])
    q15 = cnt["tp15"] * 100 / (cnt["tp15"] + cnt["fn15"])
    print("\nVerifizierte 1-Wochen-Referenzmessung (14.–20.07.2024, Modus 'sparsam', 1x 2 vCPU / 3 GiB):")
    print(f"  Eingabe:        {de(ref['daten']['updates'], 0)} KV8-Meldungen -> {de(ref['daten']['parquet_B']/1e9, 2)} GB Parquet (17 Spalten)")
    print(f"  Ergebnis:       {de(ref['profile_rows'], 0)} zeilenweise identische Profilzeilen (DuckDB == Spark SQL)")
    print(f"  DuckDB 2.0.1:   {de(duck['sql_s'])} s SQL-Zeit ({de(duck['mit_start_s'])} s inkl. Containerstart)")
    print(f"  Spark SQL 4.0:  {de(spark['sql_s'])} s SQL-Zeit ({de(spark['mit_start_s'])} s inkl. Containerstart) -> Faktor {de(spark['sql_s']/duck['sql_s'])}")
    print(f"  Erkennungsquote: {de(q30)} % bei 30 Min. Vorlauf | {de(q15)} % bei 15 Min. Vorlauf")
    print(f"  Nachweis-Ordner: {REFERENCE}")


def ensure_docker_ready(extra_env, variant="sparsam"):
    if not find_docker():
        raise RuntimeError(
            "Docker wurde nicht gefunden. Bitte Docker Desktop (Windows/macOS) oder Docker Engine (Linux) installieren.\n"
            "Hinweis bei Erstinstallation: Falls Docker Desktop gerade erst installiert wurde, Docker Desktop einmal öffnen (bzw. Windows neu anmelden).\n"
            "Tipp: Für die reine Offline-Prüfung ohne Docker genügt: python ade.py demo --ohne-docker"
        )
    machine = server(start=True)
    require_budget(machine, variant, mini=True)
    print(
        f"Docker bereit: {machine['docker']} | {machine['vcpus']} vCPU | "
        f"{machine['ram_B'] / (1 << 30):.1f} GiB RAM | Architektur {machine['arch']}",
        flush=True,
    )
    saved = read(SETTINGS) if SETTINGS.is_file() else {}
    target_img = os.environ.get("ADE_IMAGE") or saved.get("image")
    if target_img:
        try:
            img_id = resolve_image(target_img)
            print("Vorhandenes Laufzeit-Image gefunden:", img_id[:19], flush=True)
            return 0
        except RuntimeError:
            print("Gespeichertes Image fehlt lokal – richte Laufzeitumgebung neu ein ...", flush=True)
    # Falls das Image mit Standard-Tag bereits existiert, schnell prüfen statt neu bauen.
    try:
        existing = resolve_image(TAG)
        print("Vorhandenes Image", TAG, "gefunden – prüfe und speichere Konfiguration ...", flush=True)
        return run_child("einrichtung.py", "--image", existing, extra_env=extra_env)
    except RuntimeError:
        pass
    print("Erster Start: Baue das Docker-Laufzeit-Image einmalig (ca. 2–5 Minuten) ...", flush=True)
    return run_child("einrichtung.py", extra_env=extra_env)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--modus", choices=BUDGETS, default="sparsam")
    parser.add_argument("--ohne-docker", action="store_true")
    parser.add_argument("--basis", type=Path)
    parser.add_argument("--kein-browser", action="store_true")
    args = parser.parse_args(argv)

    extra_env = {"ADE_BASIS": str(args.basis.expanduser().resolve())} if args.basis else {}
    base_root = Path(extra_env["ADE_BASIS"]) / "Skalierung" if extra_env else ROOT

    print("HKA · Advanced Data Engineering · Gruppe 4 · KV8 Vorabgabe-Demo", flush=True)
    print("Vergleich: DuckDB 2.0.1 vs. Apache Spark SQL 4.0.1 auf niederländischen KV8-Verkehrsmeldungen", flush=True)

    total_steps = 2 if args.ohne_docker else 4
    # Schritt 1: Offline-Prüfung & Unit-Tests
    heading(f"1/{total_steps}", "Offline-Prüfung der Wochenreferenz (9.395 Profilzeilen) & Unit-Tests")
    inspect(REFERENCE)
    print("\nStarte automatisierte Offline-Tests (inkl. Wiederanlauf- & Integritätstests) ...", flush=True)
    rc = subprocess.call(
        [sys.executable, "-X", "utf8", "-B", "-m", "unittest", "discover", "-s", "tests"],
        cwd=REPO,
        env={**os.environ, **extra_env},
    )
    if rc != 0:
        return rc

    if args.ohne_docker:
        heading("2/2", "Zusammenfassung (Offline-Modus ohne Docker)")
        print_reference_summary()
        report_file = generate_report(base_root=base_root, mode_label="Offline-Prüfung ohne Docker")
        print(f"\nÜbersichtlicher Ergebnisbericht: {report_file}", flush=True)
        if not args.kein_browser:
            open_report(report_file)
        print("\nAlle Offline-Prüfungen erfolgreich bestanden.")
        return 0

    # Schritt 2: Docker prüfen und bei Bedarf einmalig einrichten
    heading("2/4", "Docker-Umgebung prüfen (und bei Bedarf einmalig automatisch einrichten)")
    rc = ensure_docker_ready(extra_env, variant=args.modus)
    if rc != 0:
        return rc

    # Schritt 3: Live-Durchlauf auf den mitgelieferten echten KV8-Proben
    mode_info = {
        "sparsam": "1 Container je System (lokal)",
        "gross": "1 großer Container je System (lokal)",
        "verteilt": "3 parallele DuckDB-Prozesse vs. echter 3-Worker Spark-Standalone-Cluster",
    }[args.modus]
    heading("3/4", f"Live-Vergleich im Container ({args.modus}: {mode_info})")
    print("Ablauf: (a) XZ -> 17-Spalten-Parquet (Format 2020 & 2024), (b) SQL Teilstände, (c) SQL Profil & Zeilenabgleich", flush=True)
    dest = base_root / "Kontrollen" / f"demo-{args.modus}-{time.time_ns()}"
    rc = run_child("kontrolle.py", args.modus, "--dest", dest, extra_env=extra_env)
    if rc != 0:
        return rc

    # Schritt 4: Übersichtliche Zusammenfassung für Vorführung & Gespräch
    heading("4/4", "Ergebnis-Übersicht (Live-Durchlauf + 1-Wochen-Referenz)")
    summary = read(dest / "bestanden.json")
    zeiten = summary.get("zeiten", {})
    print("Live-Ergebnis auf den mitgelieferten KV8-Prüfdaten (alle 4 Datensätze 100 % identisch):")
    print("  - Parser-Prüfung:    2020 (65 Felder) & 2024 (76 Felder) -> 17-Spalten-Parquet OK")
    print("  - klein (real):      70.422 Meldungen -> 802 identische Profilzeilen (DuckDB == Spark SQL == Referenz)")
    print("  - kontrolle (real):  8 echte Halte (inkl. HTM Tram 3 am 15.07.2024) -> 7 Profilzeilen OK")
    print("  - grenzen & zeit:    10 synthetische Grenzfälle + 7 Zeitumstellungs-/Nachtfälle OK")
    if "duck" in zeiten and "spark" in zeiten:
        print(f"  - Live-Laufzeit (Ausschnitt): DuckDB {de(zeiten['duck']['sql_s'])} s SQL | Spark SQL {de(zeiten['spark']['sql_s'])} s SQL")
        print("    (Hinweis: Funktionstest mit gedrosselter CPU auf kleinem Ausschnitt – keine Vollmessung.)")

    duck_dir = dest / "duck" / "teil" / ("worker1" if args.modus == "verteilt" else "prozess")
    spark_dir = dest / "spark" / "teil" / "prozess"
    print("\nFrisch erzeugte SQL-Abfragen & Ausführungspläne zum Vorzeigen:")
    print(f"  - Ergebnisordner gesamt:   {dest}")
    print(f"  - DuckDB-SQL & JSON-Plan:  {duck_dir}")
    print(f"  - Spark-SQL & Plan-Text:   {spark_dir}")

    print_reference_summary()

    report_file = generate_report(
        base_root=base_root,
        demo_dir=dest,
        mode_label=f"Live-Demo ({args.modus})",
    )
    print(f"\nÜbersichtlicher Ergebnisbericht: {report_file}", flush=True)
    if not args.kein_browser:
        open_report(report_file)

    print("\nOptionale nächste Schritte:")
    if args.modus != "verteilt":
        print("  - Echten 3-Worker-Spark-Cluster live testen:  python ade.py demo --modus verteilt")
    print("  - Vollständige Wochenmessung planen:          python ade.py lauf woche gross --stunden 8 --plan")
    print("  - Architektur & Erklärungen nachlesen:        docs/Architektur_und_Ablauf.md")
    print("\nDemo vollständig und fehlerfrei abgeschlossen.", flush=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.exit(f"Demo abgebrochen: {exc}")
