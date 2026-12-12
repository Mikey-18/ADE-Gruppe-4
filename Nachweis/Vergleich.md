# KV8 · vollständig geprüfte Messungen

Pro Zeile stehen die SQL-Zeiten eines Vergleichs. Der Download und die gemeinsame Aufbereitung sind separat erfasst. Der Faktor ist Spark-Zeit geteilt durch DuckDB-Zeit.

| Fenster | Modus | Runde | Meldungen | DuckDB (s) | Spark SQL (s) | Faktor | Profilzeilen |
|---|---|---:|---:|---:|---:|---:|---:|
| woche | sparsam | 1 | 350.946.303 | 101,01 | 850,63 | 8,42 | 9.395 |

## Vergleich über Varianten und Wiederholungen

- **woche** · Nur eine Runde vorhanden.

RAM-Werte bezeichnen den höchsten beobachteten anonymen Speicher pro Prozesscontainer. Die Messung beim verteilten Spark erfasst hier nur den Treiber. Auslagerungszähler stammen aus den jeweiligen Systemen. Ein einzelner Durchlauf ist kein Median.
