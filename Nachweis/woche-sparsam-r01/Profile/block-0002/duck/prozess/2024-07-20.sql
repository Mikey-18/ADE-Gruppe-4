-- Teilstände aus allen relevanten Archivtagen und ggf. mehreren Workern.
WITH kombiniert AS (
    SELECT opday, owner, line, journey, extra, pos, stopid,
           min(mode) AS mode, min(tag_min) AS dmin, max(tag_max) AS dmax,
           min(plan_min) AS pmin, max(plan_max) AS pmax,
           max(hi15) AS h15, max(lo15) AS l15,
           max(hi30) AS h30, max(lo30) AS l30,
           max(hi_ist) AS hi, max(lo_ist) AS li,
           max(hi_cancel) AS hc, max(lo_cancel) AS lc
    FROM staende
    GROUP BY opday, owner, line, journey, extra, pos, stopid
), bewertet AS (
    SELECT opday, owner, line, mode, dmin, dmax, pmin, pmax,
           CASE WHEN hc%4 = 2 AND lc%4 = 0 THEN 1 ELSE 0 END AS storno,
           CASE WHEN pmin=pmax AND hc%4=1 AND lc%4=1 AND hi%4+li%4=2
                THEN hi%4-1 END AS ist,
           CASE WHEN h15%4 + l15%4=2 AND h15%4>0 THEN h15%4-1 END AS w15,
           CASE WHEN h30%4 + l30%4=2 AND h30%4>0 THEN h30%4-1 END AS w30
    FROM kombiniert
)
SELECT opday, owner, line, mode,
       count(*) AS stops,
       count(*) FILTER (WHERE pmin<>pmax) AS changed,
       count(*) FILTER (WHERE storno=1) AS cancel,
       count(*) FILTER (WHERE dmin<>dmax) AS multiday,
       count(*) FILTER (WHERE ist IS NOT NULL AND w15 IS NOT NULL) AS n15,
       count(*) FILTER (WHERE ist=1 AND w15=1) AS tp15,
       count(*) FILTER (WHERE ist=0 AND w15=1) AS fp15,
       count(*) FILTER (WHERE ist=1 AND w15=0) AS fn15,
       count(*) FILTER (WHERE ist IS NOT NULL AND w30 IS NOT NULL) AS n30,
       count(*) FILTER (WHERE ist=1 AND w30=1) AS tp30,
       count(*) FILTER (WHERE ist=0 AND w30=1) AS fp30,
       count(*) FILTER (WHERE ist=1 AND w30=0) AS fn30
FROM bewertet
GROUP BY opday, owner, line, mode
ORDER BY opday, owner, line, mode;
