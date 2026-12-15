# KV8 · vollständig geprüfte Messungen

Pro Zeile stehen die SQL-Zeiten eines Vergleichs. Der Download und die gemeinsame Aufbereitung sind separat erfasst. Der Faktor ist Spark-Zeit geteilt durch DuckDB-Zeit.

| Fenster | Modus | Runde | Meldungen | DuckDB (s) | Spark SQL (s) | Faktor | Profilzeilen |
|---|---|---:|---:|---:|---:|---:|---:|
| woche | gross | 1 | 350.946.303 | 77,78 | 506,32 | 6,51 | 9.395 |
| woche | sparsam | 1 | 350.946.303 | 154,19 | 1.100,66 | 7,14 | 9.395 |
| woche | verteilt | 1 | 350.946.303 | 78,05 | 531,61 | 6,81 | 9.395 |

## Vergleich über Varianten und Wiederholungen

- **woche** · Alle Profil-Prüfsummen stimmen überein.

RAM-Werte bezeichnen den höchsten beobachteten anonymen Speicher pro Prozesscontainer. Die Messung beim verteilten Spark erfasst hier nur den Treiber. Auslagerungszähler stammen aus den jeweiligen Systemen. Ein einzelner Durchlauf ist kein Median.
