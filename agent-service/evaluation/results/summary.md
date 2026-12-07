# Rezultati evaluacije

## E0 — deterministički sloj (oznake metrika naspram ground truth-a)

| Obrazac | Tačno | Lažno pozitivno | Propušteno |
|---|---|---|---|
| RISING | 3 | 2 | 5 |
| FORM_DROP | 2 | 0 | 1 |
| SURPRISE_POS | 1 | 0 | 0 |
| SURPRISE_NEG | 0 | 1 | 0 |
| SPECIALIST | 11 | 0 | 1 |
| WEAK_CATEGORY | 10 | 0 | 2 |
| NEWCOMER | 1 | 0 | 0 |

Preciznost 0.90, odziv 0.76.

## E1 — tačnost brojeva u izveštajima

| Varijanta | Pokretanja | Brojeva | Nepotkrepljenih | Tačnost | Pokretanja sa prepravkom | Prosečno s | Poziva modela | Ulaznih tokena | Izlaznih tokena |
|---|---|---|---|---|---|---|---|---|---|
| sa_proverom | 10 | 679 | 0 | 100.0% | 0 | 28.6 | 9.7 | 6193 | 1915 |
| bez_provere | 10 | 649 | 0 | 100.0% | 0 | 25.1 | 9.5 | 6040 | 1974 |

## E2 — uvidi modela naspram ground truth-a (iz pokretanja E1)

- preciznost uvida: 36/79 = 0.46
- odziv (pronađeni ugrađeni obrasci): 36/58 = 0.62
- izvor uvida: model 20, rezervni put 0
- pozivi alata analitičara: 38 u 20 pokretanja

## E3 — konzistentnost (isto kolo više puta)

- pokretanja: 5 (kolo S2K6)
- prosečno poklapanje uvida (Žakarov indeks): 0.553
- uvidi prisutni u SVIM ponavljanjima: [('Maxbet premium partner evrolige', 'SURPRISE_NEG'), ('Team Priboj', 'SPECIALIST'), ('Zoki i ekipa', 'RISING')]

## E4 — paralelno naspram sekvencijalnog pisanja

| Kolo | Paralelno s | Sekvencijalno s |
|---|---|---|
| S2K4 | 28.64 | 28.86 |
| S2K5 | 26.93 | 29.35 |
| S2K6 | 27.95 | 29.24 |
| S2K7 | 26.62 | 27.08 |
| S2K8 | 28.26 | 28.3 |

Medijana: paralelno 27.9 s, sekvencijalno 28.9 s.
