-- Pro Archivtag und Fahrthalt eine zusammenführbare Zeile.
-- Die Python-Vorlage setzt nur Zeitumrechnung und Zeitzonenregeln ein.
WITH roh AS (
    SELECT OperationDate AS opday, DataOwnerCode AS owner, LinePlanningNumber AS line,
           JourneyNumber AS journey, FortifyOrderNumber AS extra,
           UserStopOrderNumber AS pos, UserStopCode AS stopid,
           coalesce(nullif(TransportType,''),'Unknown') AS mode,
           ArchiveDay AS src, {{stamp}} AS t_us,
           {{plan}} AS plan_s,
           {{expected}} AS expected_s,
           {{recorded}} AS recorded_s,
           TripStopStatus AS status_kv8, PredictionInaccurate AS inaccurate,
           CASE WHEN CancelledJourney IN ('1','TRUE','true','J')
                  OR CancelledCall IN ('1','TRUE','true','J')
                  OR TripStopStatus IN ('CANCEL','CANCELLED')
                THEN 1 ELSE 0 END AS ausfall
    FROM kv8
    WHERE DataOwnerCode <> '' AND UserStopCode <> '' AND length(OperationDate)=10
), zeit AS (
    SELECT *, {{utcplan}} AS plan_utc,
              {{utcexp}} AS prognose_utc,
              {{utcrec}} AS ist_utc
    FROM roh
    WHERE plan_s IS NOT NULL AND t_us IS NOT NULL
), wert AS (
    SELECT *,
        CASE WHEN ausfall=1 OR prognose_utc IS NULL OR plan_utc IS NULL
                    OR inaccurate IN ('1','TRUE','true','J') THEN -1
             WHEN prognose_utc - plan_utc >= 300 THEN 1 ELSE 0 END AS warnung,
        CASE WHEN status_kv8='PASSED' AND plan_utc IS NOT NULL AND ist_utc IS NOT NULL
             THEN CASE WHEN ist_utc - plan_utc >= 300 THEN 1 ELSE 0 END END AS verspaetet
    FROM zeit
)
SELECT opday, owner, line, journey, extra, pos, stopid,
       min(mode) AS mode, min(src) AS tag_min, max(src) AS tag_max,
       min(plan_s) AS plan_min, max(plan_s) AS plan_max,
       count(*) AS meldungen,
       -- Zeitstempel in Mikrosekunden und je zwei Bits für die Werte -1, 0, 1.
       -- Gegenläufige Sortierung macht Konflikte am letzten Zeitpunkt erkennbar.
       max(CASE WHEN t_us <= (plan_utc-900)*1000000
                THEN 4*t_us + 1 + warnung END) AS hi15,
       max(CASE WHEN t_us <= (plan_utc-900)*1000000
                THEN 4*t_us + 1 - warnung END) AS lo15,
       max(CASE WHEN t_us <= (plan_utc-1800)*1000000
                THEN 4*t_us + 1 + warnung END) AS hi30,
       max(CASE WHEN t_us <= (plan_utc-1800)*1000000
                THEN 4*t_us + 1 - warnung END) AS lo30,
       max(4*t_us + 1 + verspaetet) AS hi_ist,
       max(4*t_us + 1 - verspaetet) AS lo_ist,
       max(4*t_us + 1 + ausfall) AS hi_cancel,
       max(4*t_us + 1 - ausfall) AS lo_cancel,
       opday AS partday
FROM wert
GROUP BY opday, owner, line, journey, extra, pos, stopid
