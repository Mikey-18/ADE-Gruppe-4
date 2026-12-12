-- Pro Archivtag und Fahrthalt eine zusammenführbare Zeile.
-- Die Python-Vorlage setzt nur Zeitumrechnung und Zeitzonenregeln ein.
WITH roh AS (
    SELECT OperationDate AS opday, DataOwnerCode AS owner, LinePlanningNumber AS line,
           JourneyNumber AS journey, FortifyOrderNumber AS extra,
           UserStopOrderNumber AS pos, UserStopCode AS stopid,
           coalesce(nullif(TransportType,''),'Unknown') AS mode,
           ArchiveDay AS src, unix_micros(CAST(ArchiveReceipt AS TIMESTAMP_LTZ)) AS t_us,
           CASE WHEN regexp_extract(TargetDepartureTime,'^[0-9]{2}:[0-5][0-9]:[0-5][0-9]',0) <> '' THEN CAST(substr(TargetDepartureTime,1,2) AS INT)*3600 + CAST(substr(TargetDepartureTime,4,2) AS INT)*60 + CAST(substr(TargetDepartureTime,7,2) AS INT) END AS plan_s,
           CASE WHEN regexp_extract(ExpectedDepartureTime,'^[0-9]{2}:[0-5][0-9]:[0-5][0-9]',0) <> '' THEN CAST(substr(ExpectedDepartureTime,1,2) AS INT)*3600 + CAST(substr(ExpectedDepartureTime,4,2) AS INT)*60 + CAST(substr(ExpectedDepartureTime,7,2) AS INT) END AS expected_s,
           CASE WHEN regexp_extract(RecordedDepartureTime,'^[0-9]{2}:[0-5][0-9]:[0-5][0-9]',0) <> '' THEN CAST(substr(RecordedDepartureTime,1,2) AS INT)*3600 + CAST(substr(RecordedDepartureTime,4,2) AS INT)*60 + CAST(substr(RecordedDepartureTime,7,2) AS INT) END AS recorded_s,
           TripStopStatus AS status_kv8, PredictionInaccurate AS inaccurate,
           CASE WHEN CancelledJourney IN ('1','TRUE','true','J')
                  OR CancelledCall IN ('1','TRUE','true','J')
                  OR TripStopStatus IN ('CANCEL','CANCELLED')
                THEN 1 ELSE 0 END AS ausfall
    FROM kv8
    WHERE DataOwnerCode <> '' AND UserStopCode <> '' AND length(OperationDate)=10
), zeit AS (
    SELECT *, CASE opday WHEN '2024-07-13' THEN CAST(1720821600 AS BIGINT) + plan_s WHEN '2024-07-14' THEN CAST(1720908000 AS BIGINT) + plan_s WHEN '2024-07-15' THEN CAST(1720994400 AS BIGINT) + plan_s END AS plan_utc,
              CASE opday WHEN '2024-07-13' THEN CAST(1720821600 AS BIGINT) + expected_s WHEN '2024-07-14' THEN CAST(1720908000 AS BIGINT) + expected_s WHEN '2024-07-15' THEN CAST(1720994400 AS BIGINT) + expected_s END AS prognose_utc,
              CASE opday WHEN '2024-07-13' THEN CAST(1720821600 AS BIGINT) + recorded_s WHEN '2024-07-14' THEN CAST(1720908000 AS BIGINT) + recorded_s WHEN '2024-07-15' THEN CAST(1720994400 AS BIGINT) + recorded_s END AS ist_utc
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
GROUP BY opday, owner, line, journey, extra, pos, stopid;
