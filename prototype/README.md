# LifemaXXing Score-Prototyp

Der „Wochenend-Prototyp" aus dem Plan: deine echten Apple-Health-Daten rein,
Schlaf / Recovery / Strain raus, plus **ein** nächster Schritt für heute.
Nur Python-Standardbibliothek, nichts zu installieren.

## Benutzen

1. iPhone → Health-App → Profilbild → „Alle Gesundheitsdaten exportieren".
   Die `export.zip` auf den Mac holen (AirDrop).
2. Ausführen:

```bash
cd prototype
python3 -m lifemaxxing_score ~/Downloads/export.zip --age 30
python3 -m lifemaxxing_score ~/Downloads/export.zip --days 14 --json   # für die KI-Guidance später
```

Ausgabe (Beispiel mit künstlichen Daten):

```
Tag         Schlaf h Schlaf    HRV   RHR  Recov Strain
2026-12-03       7.5     94     63    55     78    9.6
2026-12-04       7.8     97     59    54     72    0.0
2026-12-05       5.8     72     44    60      1    0.0

Nächster Schritt (rot): Erholungstag: lockerer Spaziergang statt Training, und heute 30 Minuten früher ins Bett.
```

Watch, Oura, Whoop, Garmin und Strava landen über ihre Apps alle in Apple Health,
deshalb reicht für den Prototyp dieser eine Export.

## Die Formeln

| Score | Rechnung |
|---|---|
| Schlaf 0–100 | geschlafene Stunden / Schlafbedarf (Default 8 h). Nur „Asleep"-Phasen, überlappende Quellen (Watch + Ring) werden zusammengeführt. |
| Recovery 1–99 | z-Werte gegen deine eigene 30-Tage-Baseline: 50 % ln(HRV), 25 % Ruhepuls (niedriger = besser), 25 % Schlaf. Ein normaler Tag landet bei ~60. Braucht mind. 4 Tage Baseline. |
| Strain 0–21 | Banister-TRIMP aus allen Herzfrequenz-Samples ab 30 % Herzfrequenzreserve, gestaucht mit `21·(1−e^(−TRIMP/150))`. Maximalpuls: `208 − 0,7·Alter` mit `--age`, sonst höchster gemessener Wert. |

Zonen: grün ≥ 67, gelb 34–66, rot < 34 — die Guidance in `guidance.py` ist
regelbasiert und dient als Vergleich für den späteren KI-Coach.

## Tests

```bash
cd prototype && python3 -m unittest discover -s tests -t .
```

Die Tests laufen gegen einen künstlichen Export (`tests/synthetic.py`), es werden
keine echten Gesundheitsdaten im Repo gebraucht. **Lege deinen Export nicht ins Repo**
— das Repo ist öffentlich.
