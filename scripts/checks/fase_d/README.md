# Fase D: validatie van de herberekening 2013-2018

Analysescripts van fase D (2026-11-13): validatie van de herberekende rasters en afleiding van de begrenzing van de
spaakfactoren.

De scripts zijn kopieën uit `output/work/validatie/D/`, dat niet in git zit. Data en uitvoer blijven daar: de
padregel bovenaan elk script wijst naar die map (gemarkeerd met een gedateerd commentaar). Alle scripts lezen alleen.

Draaien met de Python-omgeving `stable`, vanuit elke map:

```bash
python scripts/checks/fase_d/d_spaak_toets.py
```

## Volgorde en afhankelijkheden

1. `d_lees.py <bron> <jaar>...` maakt eerst de maandsommen per cel (`maandsom_<bron>_<jaar>.npy`) en de uurreeksen op
   de toetspunten. Bronnen: `nieuw` (NetCDF op Y:), `ndb2` (productie-zips), `basis` (`output/work/kriging/2014`).
   Duurt per jaar enkele minuten; de andere scripts gebruiken de uitvoer.
2. De overige scripts staan los van elkaar. `d1_radareffect.py` levert functies (`radar_grid`, `rd`) aan enkele
   andere scripts; bij die import draait het zelf ook (figuur en csv worden opnieuw geschreven).

Andere invoer: `per_cel.csv` van `controle_gabella.R` (`output/work/radar_gabella/<jaar>/controle_gabella/`), de
uitvoer van `vergelijk_ndb2_jaar.R` (`output/work/validatie/H1_<jaar>_gabella/`), de uur- en dag-db's, de
spaakfactoren in de werkmappen `output/work/kriging_gabella/<jaar>/`, de 7z-archieven met NetCDF en, voor
`d_plek_20180911.py`, de Gabella-maandbestanden in `output/work/radar_gabella/2018/`.

## Scripts

| Script | Onderwerp | Deel in `16_` |
|---|---|---|
| `d_lees.py` | maandsommen per cel en uurreeksen op toetspunten | 1 |
| `d_analyse.py` | toetspunten (D3), resterende clutter, productie-artefacten | 1 |
| `d_factor15.py` | clutterkandidaten bij 1,5× de omgeving | 1 |
| `d_2016_novdec.py`, `d_2016_rijen.py`, `d_2016_dagen.py`, `d_2016_dagen2.py` | november-december 2016 | 1 |
| `d1_radareffect.py` | radareffect Gabella per jaar; kaartverschil 2014 gesplitst | 2 |
| `d1_nl_per_jaar.py` | radareffect binnen en buiten het NL-masker | 2 |
| `d1_ijsselstein.py` | venster rond IJsselstein in kaart en radar | 2 |
| `d1_spaak_ijsselstein_petten.py` | spaakfactor tegen de pieken bij IJsselstein en Petten | 2 |
| `d1_spaakpieken.py`, `d1_spaak_radar.py` | andere spaakpieken (Lopik/Cabauw, Eems) | 2 |
| `d_spaak_toets.py` | toets van alle spaakfactoren aan de Gabella-radar | 3 |
| `d4_code192.py` | neerslag in uren met statuscode 192 (vraag 11) | 3 |
| `d_aws2017.py`, `d_aws2017_radar.py`, `d_aws_ontbrekend.py` | aansluiting op de AWS, 2017 | 3 |
| `d_plek_20180911.py` | rest-plek 2018-09-11 (KED-helling) | 4 |
| `d_bult_zaandijk_reuver.py` | bult bij Zaandijk en Reuver (2014) | 4 |
