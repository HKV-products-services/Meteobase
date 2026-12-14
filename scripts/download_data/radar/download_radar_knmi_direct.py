"""
Download KNMI 3-uurs radarcomposieten ZONDER de bestandslijst op te vragen.

Kopie van download_radar_knmi.py, met één wezenlijk verschil: dit script leidt
de tarnamen zelf af uit de datum en slaat de paginerende lijststap over.

WAAROM
------
De lijststap vraagt pagina's van 500 records op. De rate limiter van het KNMI
Data Platform weegt de OMVANG van het antwoord mee, niet alleen het aantal
verzoeken: maxKeys=1 komt er doorgaans door terwijl maxKeys>=100 in hetzelfde
venster 429 geeft. Daardoor is de lijst het kwetsbaarste verzoek van de hele
keten, en ligt de volledige run stil zodra hij niet slaagt.

De tarnamen van radar_tar_corr_accum_03h zijn volledig voorspelbaar:

    RAD25_OPER_R___TAR03H__L2__20130102T000000_20130103T000000_0001.tar
                               ^ begin periode  ^ einde periode

Eén tar per dag. Het script kan dus rechtstreeks naar het url-endpoint van een
bestand. Dat zijn kleine verzoeken, precies het soort dat de limiet wel
doorlaat, en een 429 kost hooguit één dag in plaats van de hele run.

AANNAME EN TERUGVAL
-------------------
Dat elke tar op `_0001` eindigt is waargenomen, niet bewezen voor alle dagen.
Krijgt het url-endpoint een 404, dan doet het script één KLEIN lijstverzoek
(maxKeys=4, begin op de vorige dag) om te bepalen of de dag echt ontbreekt of
alleen anders heet. Naar verwachting gebeurt dat alleen op de twaalf bekende
archiefgaten in 2013-2018.

Een dag die blijft falen wordt genoteerd en overgeslagen; de run gaat door.
Falen er STOP_NA_OP_RIJ dagen achter elkaar, dan is er iets structureels mis en
stopt het script alsnog.

Alleen zinvol voor --set 3uur. De uurproducten hebben 24 bestanden per dag met
een andere naamopbouw; gebruik daarvoor het oorspronkelijke script.

Voorbeeld - tonen welke namen het zou ophalen (kost GEEN API-verzoeken):
    python download_radar_knmi_direct.py --start 20130101 --end 20131231 --list-only

Voorbeeld - echt downloaden:
    python download_radar_knmi_direct.py --start 20130101 --end 20181231 \
        --out-root D:\\KNMI --pauze 8
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tarfile
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, TextIO
from urllib.parse import quote

try:
    import requests
except ImportError:
    sys.exit("Vereist: pip install requests  (of: mamba install requests)")

API_BASE = "https://api.dataplatform.knmi.nl/open-data/v1"

DATASET = "radar_tar_corr_accum_03h"
VERSIE = "2.0"

# Vaste naamopbouw van de dagtars. De teller achteraan is in alle waargenomen
# gevallen 0001; wijkt een dag af, dan vangt de terugval in zoek_naam() dat op.
TARNAAM = ("RAD25_OPER_R___TAR03H__L2__{begin:%Y%m%d}T000000_"
           "{eind:%Y%m%d}T000000_0001.tar")

# Aantal .h5 per dagtar (3-uurssom met tijdstap 1 uur).
PER_DAG = 24

# Stop als zoveel dagen achter elkaar mislukken; dan is er iets structureels mis.
STOP_NA_OP_RIJ = 10

# Zelfregelende pauze. De herstelladder in api_get is adaptief BINNEN een
# verzoek, maar vergeet tussen verzoeken wat hij geleerd heeft: elke dag begint
# weer optimistisch en klimt opnieuw. Daarom onthouden we het tempo: omhoog
# zodra een dag een 429 raakt, langzaam omlaag zolang alles schoon binnenkomt.
# Zo zoekt het script zelf het tempo dat het platform op dat moment toelaat.
#
# WAAR DE REGELAAR OP REAGEERT: alleen op een VERLOREN dag.
#
# Een eerdere versie verhoogde de pauze ook wanneer een dag een 429 had gekregen
# maar door de ladder alsnog binnenkwam. Meting op 23-09-2026 liet zien hoe fout
# dat uitpakt - per 29 dagpogingen:
#
#     17 schoon  x0,85  -> -2,76        )
#      8 gered   x1,5   -> +3,24        ) netto +3,72 in log-termen:
#      4 mislukt x2,25  -> +3,24        ) de pauze STIJGT altijd
#
# Een geredde dag duwde de pauze dus even hard omhoog als een compleet verloren
# dag, terwijl het er een op de drie waren. Daardoor liep de pauze onvermijdelijk
# vast op PAUZE_MAX (gemeten: 12 -> 26 -> 46 -> 120 s), hoe de krimp ook stond.
#
# Maar een dag die de ladder binnenhaalt IS een geslaagde dag; het mechanisme
# deed precies waarvoor het bestaat. Alleen een dag die we kwijtraken bewijst
# dat we te snel gaan. Gered telt daarom als schoon.
#
# Bij het gemeten ritme zoekt de regelaar zo een evenwicht rond ongeveer 15%
# verlies. Die verloren dagen komen in een volgende ronde alsnog binnen, en dat
# is goedkoop sinds de lijststap eruit is.
PAUZE_MIN = 2.0
PAUZE_MAX = 120.0
PAUZE_GROEI = 2.5      # na een VERLOREN dag; een geredde dag telt als schoon
PAUZE_KRIMP = 0.85     # na elke dag die binnenkwam

# Herstelladder binnen één verzoek: wachttijden 5, 20 en 60 s.
#
# Kort gehouden ten opzichte van de oude 1-2-4-8-16-32-60-60: die verbrandde
# acht verzoeken in ruim drie minuten terwijl elke mislukte poging zélf een
# verzoek is dat meetelt. Maar niet KORTER dan nodig, want meten op 23-09-2026
# liet zien dat de ladder wel degelijk werkt, en dat langer wachten beter werkt:
#
#     na  5 s wachten: 3 van 12 dagen alsnog binnen  (25%)
#     na 20 s wachten: 5 van de resterende 9         (56%)
#     daarna verloren: 4
#
# Twee derde van de dagen met een weigering werd zo alsnog gered, en trede 3
# redde er meer dan trede 2. Daarom een trede erbij op 60 s: de kans is reeel
# dat die een deel van de resterende vier ook nog binnenhaalt.
#
# Blijft een dag ook daarna weg, dan wijken we: de dag wordt losgelaten, de
# pauze hieronder loopt op, en een volgende ronde haalt hem op als het rustiger
# is. Doorvechten binnen de dag helpt niet - dat is vanochtend getest met een
# ladder tot 60 s, en die redde niets tijdens zware throttling.
#
# HOE DE TWEE KLOKKEN IN ELKAAR GRIJPEN
# -------------------------------------
# Er wachten twee mechanismen, en ze doen iets anders:
#
#   dag N binnen
#      |
#      +-- PAUZE (zelfregelend, zie PAUZE_MIN hierboven)
#      |
#   dag N+1 begint
#      |
#      +-- poging 1  -> 429 -> WACHT_START             =  5 s
#      +-- poging 2  -> 429 -> WACHT_START * 4         = 20 s
#      +-- poging 3  -> 429 -> WACHT_START * 16        = 60 s (WACHT_MAX)
#      +-- poging 4  -> 429 -> GEEN wacht meer, opgeven
#      |
#   dag N+1 MISLUKT, pauze gaat maal PAUZE_GROEI
#      |
#      +-- PAUZE (nu tweeenhalf keer zo lang)
#      |
#   dag N+2 begint
#
# Na de LAATSTE poging volgt dus geen laddertrede meer. De ladder is op, de dag
# wordt losgelaten, en de eerstvolgende rust is de pauze tussen dagen - die net
# omhoog is gegaan juist omdat deze dag mislukte. Een verloren dag kost daarmee
# 85 s ladder plus de opgehoogde pauze, tegen 183 s in de oude opzet.
#
# WACHT_MAX begrenst de treden; verhoog je --pogingen verder, dan wordt het
# 5, 20, 60, 60, 60, ...
#
# LANGERE TREDEN IN PLAATS VAN MEER TREDEN (--maxwacht)
# ----------------------------------------------------
# Gemeten op 24 september, veegronde over 103 dagen met --pogingen 6:
#
#     trede 2 (na  5 s): 6 dagen gered
#     trede 3 (na 20 s): 10
#     trede 4 (na 60 s): 16
#     trede 5 (na 60 s): 12
#     trede 6 (na 60 s): 2
#
# Vanaf trede 3 staat de wachttijd stil op WACHT_MAX en loopt het rendement
# terug. Zesmaal een minuut wachten is iets anders dan eenmaal vijf minuten:
# bouwt de straf zich in minuten op, dan helpt alleen dat laatste. Met
# --maxwacht schuift het plafond omhoog: de treden groeien met factor 4, dus
# --pogingen 6 --maxwacht 300 geeft 5, 20, 80, 300, 300 s = 705 s per verloren
# dag, tegen 205 s met het standaardplafond.
#
# Alleen zinvol als er nog wéinig dagen te halen zijn. Bij 2191 dagen kost elke
# trede 2191 keer tijd; bij een restlijst van een stuk of twintig is geduld
# vrijwel gratis. Vuistregel: hoe korter de lijst, hoe langer de ladder mag.
POGINGEN = 4
WACHT_START = 5.0
WACHT_MAX = 60.0


def ladder(pogingen: int = None, maxwacht: float = None) -> list[float]:
    """De wachttijden tussen de pogingen, als lijst. Puur ter verantwoording:
    het script rekent ze in api_get zelf uit, maar zo zijn ze te tonen en te
    toetsen zonder een verzoek te doen."""
    if pogingen is None:
        pogingen = POGINGEN
    if maxwacht is None:
        maxwacht = WACHT_MAX
    # Na de laatste poging volgt geen wachttijd meer; vandaar pogingen - 1.
    return [min(WACHT_START * (4.0 ** n), maxwacht) for n in range(pogingen - 1)]

# Plekken waar een .env met KNMI_API_KEY kan staan, op volgorde van voorkeur.
ENV_ZOEKPADEN: tuple[Path, ...] = (
    Path.cwd() / ".env",
    Path(__file__).resolve().parent / ".env",
    Path(r"D:\KNMI") / ".env",
)


class ApiFout(RuntimeError):
    """Een verzoek bleef falen. De aanroeper bepaalt of dat fataal is."""


# Loopt op bij elke 429/5xx. De hoofdlus leest hem voor en na een dag uit en
# stelt daarmee de pauze bij; zie PAUZE_GROEI/PAUZE_KRIMP.
_aantal_429 = 0


# --------------------------------------------------------------------------
# Logboek
# --------------------------------------------------------------------------

_logbestand: TextIO | None = None


def log(regel: str = "") -> None:
    """Schrijf naar scherm en, als die openstaat, naar het logbestand."""
    print(regel, flush=True)
    if _logbestand is not None:
        _logbestand.write(regel + "\n")
        _logbestand.flush()


# --------------------------------------------------------------------------
# Sleutel
# --------------------------------------------------------------------------

def laad_env(extra: str | None = None) -> str | None:
    """Lees KEY=VALUE-regels uit een .env. Echte omgevingsvariabelen winnen.

    Geeft het pad terug van het gebruikte bestand, of None.
    """
    paden = ([Path(extra)] if extra else []) + list(ENV_ZOEKPADEN)
    for pad in paden:
        try:
            if not pad.is_file():
                continue
            for regel in pad.read_text(encoding="utf-8").splitlines():
                regel = regel.strip()
                if not regel or regel.startswith("#") or "=" not in regel:
                    continue
                sleutel, waarde = regel.split("=", 1)
                sleutel = sleutel.strip().removeprefix("export ").strip()
                os.environ.setdefault(
                    sleutel, waarde.strip().strip('"').strip("'")
                )
            return str(pad)
        except OSError:
            continue
    return None


# --------------------------------------------------------------------------
# API
# --------------------------------------------------------------------------

def api_get(path: str, api_key: str, params: dict[str, Any] | None = None,
            retries: int | None = None,
            sta_404_toe: bool = False,
            wat: str = "") -> dict[str, Any] | None:
    """GET op de Open Data API met backoff op 429/5xx.

    De herstelladder is kort en ruim gespreid (5, 20 s); zie POGINGEN voor het
    waarom. Retry-After wint als de server die meegeeft.

    `wat` is het etiket dat voor elke laddermelding komt te staan, doorgaans de
    datum. Deze functie kent alleen een pad, dus zonder etiket melden de regels
    een wachttijd zonder te zeggen waarvoor - en bij een trede van een kwartier
    kijk je dan lang naar uitvoer die niets prijsgeeft.

    Geeft None terug bij een 404 als `sta_404_toe`; dat betekent hier "dit
    bestand bestaat niet onder deze naam". Blijft het verzoek falen, dan volgt
    ApiFout - de aanroeper beslist of de run daarop stopt. Een 403 is wel
    meteen fataal: dan deugt de sleutel niet en heeft doorgaan geen zin.
    """
    global _aantal_429

    etiket = f"  {wat}  " if wat else "    "

    if retries is None:
        retries = POGINGEN
    url = f"{API_BASE}{path}"
    headers = {"Authorization": api_key}
    laatste = "onbekend"
    for poging in range(retries):
        try:
            resp = requests.get(url, headers=headers, params=params, timeout=60)
        except requests.exceptions.RequestException as fout:
            laatste = f"{type(fout).__name__}: {fout}"
            if poging == retries - 1:
                raise ApiFout(f"netwerkfout: {laatste}") from fout
            time.sleep(min(WACHT_START * (4.0 ** poging), WACHT_MAX))
            continue
        if resp.status_code == 404 and sta_404_toe:
            return None
        if resp.status_code in (429, 500, 502, 503, 504):
            _aantal_429 += 1
            laatste = (f"HTTP {resp.status_code}"
                       f" (uurbudget over: "
                       f"{resp.headers.get('X-Ratelimit-Remaining', '?')})")
            if poging == retries - 1:
                # Laatste trede: niet nog eens gaan liggen, want er volgt geen
                # poging meer. De eerstvolgende rust is de pauze tussen dagen.
                # Wel loggen, anders lijkt de ladder in de uitvoer stilletjes
                # op te houden na de voorlaatste poging.
                log(f"{etiket}poging {poging + 1}/{retries}: {laatste}, "
                    "opgegeven")
                break
            try:
                wacht = float(resp.headers.get("Retry-After", ""))
            except ValueError:
                wacht = min(WACHT_START * (4.0 ** poging), WACHT_MAX)
            log(f"{etiket}poging {poging + 1}/{retries}: {laatste}, "
                f"{wacht:.0f}s wachten")
            time.sleep(wacht)
            continue
        if resp.status_code == 403:
            raise SystemExit(
                "HTTP 403 - sleutel geweigerd. Controleer of KNMI_API_KEY een "
                "Open Data API-sleutel is (niet de EDR-sleutel)."
            )
        if resp.status_code == 404:
            raise SystemExit(
                f"HTTP 404 - dataset/versie niet gevonden: {path}. "
                "Controleer de naam en versie in de KNMI-catalogus."
            )
        resp.raise_for_status()
        return resp.json()
    raise ApiFout(f"bleef falen na {retries} pogingen ({laatste})")


def naam_voor_dag(dag: date) -> str:
    """Stel de tarnaam samen uit de datum."""
    return TARNAAM.format(begin=dag, eind=dag + timedelta(days=1))


def datum_uit_naam(naam: str) -> datetime | None:
    """Haal de BEGINtijd uit een KNMI-radarbestandsnaam.

    Tarnamen bevatten twee stempels; de eerste is het begin van de periode en
    bepaalt de dag. Daarom vooruit zoeken door de naamdelen, niet achteruit.
    """
    kern = Path(naam).stem
    for stuk in kern.split("_"):
        cijfers = "".join(c for c in stuk if c.isdigit())
        if len(cijfers) >= 8:
            for fmt, lengte in (("%Y%m%d%H%M", 12), ("%Y%m%d", 8)):
                try:
                    return datetime.strptime(cijfers[:lengte], fmt)
                except ValueError:
                    continue
    return None


def zoek_naam(dag: date, api_key: str) -> str | None:
    """Terugval na een 404: bestaat de dag echt niet, of heet hij anders?

    Doet EEN klein lijstverzoek (maxKeys=4) met `begin` op de vorige dag. Klein
    genoeg om door de limiet te komen. Geeft de werkelijke bestandsnaam terug,
    of None als de dag daadwerkelijk ontbreekt.
    """
    vorige = dag - timedelta(days=1)
    data = api_get(
        f"/datasets/{DATASET}/versions/{VERSIE}/files", api_key,
        params={"maxKeys": 4, "orderBy": "filename", "sorting": "asc",
                "begin": naam_voor_dag(vorige)},
        wat=f"{dag} (naamcontrole)",
    )
    for f in (data or {}).get("files", []):
        naam = f.get("filename", "")
        dt = datum_uit_naam(naam)
        if dt is not None and dt.date() == dag:
            return naam
    return None


def haal_bytes(tijdelijke_url: str, doel: Path) -> int:
    """Haal de bytes op via de tijdelijke URL (zonder auth-header)."""
    doel.parent.mkdir(parents=True, exist_ok=True)
    try:
        resp = requests.get(tijdelijke_url, stream=True, timeout=300)
    except requests.exceptions.RequestException as fout:
        raise ApiFout(f"download mislukt: {fout}") from fout
    with resp:
        resp.raise_for_status()
        tmp = doel.with_suffix(doel.suffix + ".part")
        with open(tmp, "wb") as fh:
            for blok in resp.iter_content(chunk_size=1 << 20):
                if blok:
                    fh.write(blok)
        tmp.replace(doel)
    return doel.stat().st_size


def pak_tar_uit(tarpad: Path, doelmap: Path) -> tuple[int, int, int]:
    """Pak een dagtar uit naar losse .h5-bestanden.

    Geeft (nieuw weggeschreven, BRUIKBARE .h5 in de tar, lege leden) terug. Dat
    onderscheid is nodig: nul nieuwe bestanden betekent "stonden er al", terwijl
    minder dan PER_DAG bruikbare leden een onvolledige dag in het archief
    aanwijst. Bij een leesfout is het tweede getal -1, zodat de aanroeper die
    dag niet als definitief onvolledig wegschrijft maar later opnieuw probeert.

    LEGE LEDEN TELLEN NIET MEE, EN WORDEN NIET WEGGESCHREVEN
    -------------------------------------------------------
    Sommige dagtars bevatten uurbestanden van 0 bytes: de naam staat er, op de
    juiste plek in de reeks, maar er zit niets in. Vastgesteld op 24 september
    2026 door de tar van 2013-04-01 te bewaren en de ledengroottes te bekijken -
    de uren 10 tot en met 13 waren leeg, de andere twintig 30 tot 36 kB. Twee
    onafhankelijke downloads gaven hetzelfde beeld, dus het zit in het archief.

    Zou je die leden wel tellen, dan komt zo'n dag op PER_DAG uit en geldt hij
    als compleet terwijl er uren ontbreken - een naam is geen waarneming. Door
    ze over te slaan valt de dag onder PER_DAG en krijgt hij hetzelfde
    merkbestand `onvolledig` als elk ander archiefgat. Geen uitzondering.
    """
    doelmap.mkdir(parents=True, exist_ok=True)
    aantal = in_tar = leeg = 0
    try:
        with tarfile.open(tarpad, "r:*") as tf:
            for lid in tf.getmembers():
                if not lid.isfile():
                    continue
                naam = Path(lid.name).name
                if not naam.lower().endswith((".h5", ".hdf5")):
                    continue
                if lid.size == 0:
                    leeg += 1
                    continue
                in_tar += 1
                doel = doelmap / naam
                if doel.exists():
                    continue
                bron = tf.extractfile(lid)
                if bron is None:
                    continue
                with bron, open(doel, "wb") as fh:
                    fh.write(bron.read())
                aantal += 1
    except (tarfile.TarError, OSError) as fout:
        log(f"  WAARSCHUWING: uitpakken van {tarpad.name} mislukt: {fout}")
        return aantal, -1, leeg
    return aantal, in_tar, leeg


def merkpad(maandmap: Path, dag: date, soort: str = "onvolledig") -> Path:
    """Pad van het merkbestand voor een dag die nooit compleet kan worden.

    Twee soorten, met opzet uit elkaar gehouden zodat de mappen leesbaar zijn:
      onvolledig  de tar is er, maar bevat minder dan PER_DAG uren
      ontbreekt   het dagbestand komt helemaal niet in het archief voor
    """
    return maandmap / f"{soort}_{dag:%Y%m%d}.txt"


def is_afgevinkt(maandmap: Path, dag: date) -> bool:
    """Is voor deze dag al vastgesteld dat hij nooit compleet wordt?"""
    return any(merkpad(maandmap, dag, soort).exists()
               for soort in ("onvolledig", "ontbreekt"))


def zet_merk(maandmap: Path, dag: date, soort: str, reden: str) -> None:
    """Leg vast dat deze dag niet nog eens hoeft te worden opgevraagd.

    Zonder zo'n merk probeert elke volgende run het opnieuw: voor de twaalf
    gaten in 2013-2018 is dat 24 verzoeken per ronde, weggegooid aan iets wat
    al vaststaat. Het archief over die jaren verandert niet meer. Wie het toch
    opnieuw wil laten toetsen, verwijdert het merkbestand.
    """
    maandmap.mkdir(parents=True, exist_ok=True)
    merkpad(maandmap, dag, soort).write_text(
        f"{dag}: {reden}\n\n"
        "Dit merkbestand voorkomt dat de download deze dag elke run opnieuw\n"
        "opvraagt. Verwijder het om het toch nog eens te proberen.\n"
        f"Vastgesteld op {datetime.now():%Y-%m-%d %H:%M}.\n",
        encoding="utf-8")


def dagen(start: date, eind: date) -> list[date]:
    """Alle dagen van start tot en met eind."""
    return [start + timedelta(days=n) for n in range((eind - start).days + 1)]


# --------------------------------------------------------------------------
# Hoofdprogramma
# --------------------------------------------------------------------------

def main() -> None:
    global _logbestand, POGINGEN, WACHT_MAX

    p = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--start", required=True, help="Startdatum JJJJMMDD (incl.)")
    p.add_argument("--end", required=True, help="Einddatum JJJJMMDD (incl.)")
    p.add_argument("--out-root", default=".",
                   help="Basismap; bestanden komen in <root>/radar/<JJJJ>/<MM>/")
    p.add_argument("--bewaar-tar", action="store_true",
                   help="Verwijder de .tar niet na uitpakken")
    p.add_argument("--api-key", default=None,
                   help="Open Data API-sleutel (anders uit KNMI_API_KEY/.env)")
    p.add_argument("--env-file", default=None,
                   help="Pad naar een .env met KNMI_API_KEY")
    p.add_argument("--anoniem", action="store_true",
                   help="Gebruik KNMI_ANONYMOUS_KEY in plaats van "
                        "KNMI_API_KEY. ALLEEN VOOR LOSSE DAGEN. Die sleutel "
                        "is gedeeld met alle gebruikers van het platform; "
                        "een grote reeks erover halen gaat ten koste van "
                        "anderen en loopt zelf ook vast.")
    p.add_argument("--list-only", action="store_true",
                   help="Toon alleen welke namen zouden worden opgehaald. "
                        "Kost geen enkel API-verzoek.")
    p.add_argument("--pauze", type=float, default=8.0,
                   help="STARTwaarde voor de pauze tussen dagen (standaard 8). "
                        "Het script stelt hem daarna zelf bij tussen "
                        f"{PAUZE_MIN:g} en {PAUZE_MAX:g} s. Met 0 blijft de "
                        "pauze uit en wordt er niet bijgeregeld.")
    p.add_argument("--pogingen", type=int, default=POGINGEN,
                   help=f"Pogingen per verzoek voordat een dag wordt "
                        f"opgegeven (standaard {POGINGEN}). Hoger is zelden "
                        "beter: elke mislukte poging is zelf een verzoek.")
    p.add_argument("--maxwacht", type=float, default=WACHT_MAX,
                   help=f"Plafond voor de wachttijd tussen twee pogingen "
                        f"(standaard {WACHT_MAX:g} s). De treden groeien maal "
                        "vier (5, 20, 80, 320 ...) tot dit plafond. Verhogen "
                        "is alleen zinvol bij een korte restlijst: langer "
                        "wachten redt meer dan vaker wachten, maar kost per "
                        "verloren dag evenredig veel tijd.")
    p.add_argument("--log", default=None,
                   help="Pad voor het logbestand "
                        "(standaard <out-root>/radar/download_<periode>.log)")
    args = p.parse_args()
    POGINGEN = max(1, args.pogingen)
    WACHT_MAX = max(WACHT_START, args.maxwacht)

    try:
        start = datetime.strptime(args.start, "%Y%m%d").date()
        eind = datetime.strptime(args.end, "%Y%m%d").date()
    except ValueError as fout:
        sys.exit(f"Datum moet JJJJMMDD zijn: {fout}")
    if eind < start:
        sys.exit("--end ligt voor --start")

    reeks = dagen(start, eind)
    root = Path(args.out_root)

    # --list-only raakt de API niet: de namen volgen uit de datum.
    if args.list_only:
        print(f"Dataset : {DATASET} v{VERSIE}")
        print(f"Periode : {start} t/m {eind}  ({len(reeks)} dagen)")
        print("Afgeleide namen (geen API-verzoek gedaan):")
        for dag in reeks[:5]:
            print(f"   {naam_voor_dag(dag)}")
        if len(reeks) > 5:
            print(f"   ... en nog {len(reeks) - 5}")
        return

    envpad = laad_env(args.env_file)
    sleutelnaam = "KNMI_ANONYMOUS_KEY" if args.anoniem else "KNMI_API_KEY"
    api_key = args.api_key or os.environ.get(sleutelnaam)
    if not api_key:
        sys.exit(
            f"Geen API-sleutel gevonden.\n"
            f"Gezocht in: {sleutelnaam}, "
            + ", ".join(str(q) for q in ENV_ZOEKPADEN) + "\n"
            "Geef --env-file of --api-key mee, of vraag een sleutel aan op\n"
            "  https://developer.dataplatform.knmi.nl/"
        )

    logpad = Path(args.log) if args.log else (
        root / "radar" / f"download_{args.start}_{args.end}.log")
    logpad.parent.mkdir(parents=True, exist_ok=True)
    verslagpad = logpad.with_name(logpad.stem + "_gemist.json")

    with open(logpad, "a", encoding="utf-8") as fh:
        _logbestand = fh

        log(f"\n=== {datetime.now():%Y-%m-%d %H:%M:%S} ===")
        if envpad:
            log(f"Sleutel : uit {envpad}")
        log(f"Dataset : {DATASET} v{VERSIE}  (3uur, tar per dag)")
        log(f"Periode : {start} t/m {eind}  ({len(reeks)} dagen)")
        log(f"Doelmap : {root / 'radar'}")
        log(f"Pauze   : {args.pauze:g} s tussen dagen"
            + (f", zelfregelend tussen {PAUZE_MIN:g} en {PAUZE_MAX:g} s"
               if args.pauze else " (vast)"))
        log(f"Pogingen: {POGINGEN} per verzoek, dan de dag overslaan")
        trap = ", ".join(f"{w:g}" for w in ladder()) or "geen"
        log(f"Ladder  : {trap} s tussen de pogingen "
            f"(maximaal {sum(ladder()):g} s per verloren dag)")
        log("Werkwijze: namen afgeleid uit de datum, geen lijstverzoek.")
        log("")

        nieuw = overgeslagen = uitgepakt = 0
        totaal_bytes = 0
        ontbreekt: list[str] = []      # niet in het archief (404, bevestigd)
        mislukt: list[str] = []        # wel aanwezig, maar niet binnengehaald
        afwijkend: list[str] = []      # bestaat onder een andere naam
        onvolledig: list[str] = []     # tar is binnen, maar bevat < PER_DAG uren
        op_rij = 0
        eerste_verzoek = True
        pauze = args.pauze
        pauze_laag = pauze_hoog = pauze

        for i, dag in enumerate(reeks, 1):
            maandmap = root / "radar" / f"{dag:%Y}" / f"{dag:%m}"
            # Hervatten gaat op wat er op SCHIJF staat, niet op een apart
            # administratiebestand - dat kan uit de pas lopen, de schijf niet.
            # De tar wordt na uitpakken verwijderd, dus tellen we de uitgepakte
            # .h5-bestanden. Dagen die nooit aan PER_DAG komen (onvolledig of
            # helemaal afwezig in het archief) dragen een merkbestand.
            if (len(list(maandmap.glob(f"*{dag:%Y%m%d}*.h5"))) >= PER_DAG
                    or is_afgevinkt(maandmap, dag)):
                overgeslagen += 1
                continue

            if not eerste_verzoek and pauze:
                time.sleep(pauze)
            eerste_verzoek = False

            voor_429 = _aantal_429
            dag_mislukt = False
            dag_compleet = False
            naam = naam_voor_dag(dag)
            try:
                data = api_get(
                    f"/datasets/{DATASET}/versions/{VERSIE}/files/"
                    f"{quote(naam, safe='')}/url",
                    api_key, sta_404_toe=True, wat=str(dag))

                if data is None:
                    # Bestaat niet onder de afgeleide naam. Even nagaan of hij
                    # anders heet voordat we hem als gat wegschrijven.
                    echte_naam = zoek_naam(dag, api_key)
                    if echte_naam is None:
                        log(f"  {dag}  ontbreekt in het archief")
                        ontbreekt.append(dag.isoformat())
                        zet_merk(maandmap, dag, "ontbreekt",
                                 "dit dagbestand komt niet voor in "
                                 f"{DATASET} v{VERSIE}. Bevestigd met een "
                                 "los lijstverzoek vanaf de vorige dag.")
                        op_rij = 0
                        continue
                    log(f"  {dag}  afwijkende naam: {echte_naam}")
                    afwijkend.append(f"{dag.isoformat()} -> {echte_naam}")
                    naam = echte_naam
                    data = api_get(
                        f"/datasets/{DATASET}/versions/{VERSIE}/files/"
                        f"{quote(naam, safe='')}/url", api_key,
                        wat=f"{dag} (nieuwe naam)")

                tijdelijk = (data or {}).get("temporaryDownloadUrl")
                if not tijdelijk:
                    raise ApiFout("geen temporaryDownloadUrl in het antwoord")

                doel = maandmap / naam
                totaal_bytes += haal_bytes(tijdelijk, doel)
                nieuw += 1
                op_rij = 0

                aantal, in_tar, leeg = pak_tar_uit(doel, maandmap)
                uitgepakt += aantal
                if in_tar < 0:
                    log(f"  {dag}  tar onleesbaar - volgende run opnieuw")
                    mislukt.append(dag.isoformat())
                elif in_tar < PER_DAG:
                    # De tar is binnen en heel, maar bevat minder bruikbare uren
                    # dan een volle dag. Dat is een gat in het archief, geen
                    # downloadfout. Of het om ontbrekende dan wel LEGE leden gaat
                    # staat erbij, want dat zijn twee verschillende gebreken aan
                    # de bron. De trede erachter: ook zo'n dag is opgehaald en
                    # telt dus mee bij de vraag of de wachttijden goed staan.
                    trede = _aantal_429 - voor_429
                    log(f"  {dag}  onvolledig in het archief: {in_tar} van "
                        f"{PER_DAG} uren"
                        + (f" ({leeg} leeg)" if leeg else "")
                        + (f" (gelukt bij poging {trede + 1})" if trede else ""))
                    onvolledig.append(f"{dag.isoformat()}: {in_tar}/{PER_DAG}"
                                      + (f" ({leeg} leeg)" if leeg else ""))
                    zet_merk(maandmap, dag, "onvolledig",
                             f"de tar in het KNMI-archief bevat {in_tar} van "
                             f"{PER_DAG} bruikbare uren"
                             + (f", waarvan {leeg} "
                                f"{'lid' if leeg == 1 else 'leden'} van 0 bytes"
                                if leeg else "")
                             + ". Dat is een gat in het archief, "
                               "geen downloadfout.")
                else:
                    dag_compleet = True
                if not args.bewaar_tar:
                    try:
                        doel.unlink()
                    except OSError:
                        pass

            except ApiFout as fout:
                log(f"  {dag}  MISLUKT: {fout}")
                mislukt.append(dag.isoformat())
                dag_mislukt = True
                op_rij += 1
                if op_rij >= STOP_NA_OP_RIJ:
                    log(f"\n{op_rij} dagen op rij mislukt - gestopt. "
                        "Waarschijnlijk is de sleutel geblokkeerd of ligt de "
                        "dienst eruit. Start later opnieuw; wat binnen is "
                        "blijft staan.")
                    break

            # Elke dag die binnenkomt krijgt een regel, ook als het meteen goed
            # ging. Eerder schreef alleen een GEREDDE dag iets weg, waardoor een
            # veegronde over een handvol dagen een leeg scherm gaf terwijl er
            # wel degelijk data binnenkwam - twee keer aanleiding geweest tot
            # de vraag of het script nog iets deed. Het aantal weigeringen
            # erbij houdt zichtbaar of de treden hun verzoeken waard zijn.
            weigeringen = _aantal_429 - voor_429
            if dag_compleet:
                hoe = (f"gelukt bij poging {weigeringen + 1}" if weigeringen
                       else "binnen")
                log(f"  {dag}  {hoe}")

            # Tempo bijstellen op wat deze dag heeft gekost. Een dag die we
            # helemaal hebben moeten opgeven weegt zwaarder dan een dag die na
            # een weigering alsnog binnenkwam, en telt daarom dubbel.
            if pauze:
                if dag_mislukt:
                    pauze = min(pauze * PAUZE_GROEI, PAUZE_MAX)
                    # Meteen tonen, want dit is de rust die nu volgt en in de
                    # uitvoer is anders niet te zien waar de ladder in overgaat.
                    log(f"    pauze nu {pauze:.0f}s tot de volgende dag")
                else:
                    # Ook een dag die pas bij poging 3 of 4 binnenkwam telt hier
                    # als geslaagd; zie de toelichting bij PAUZE_GROEI.
                    pauze = max(pauze * PAUZE_KRIMP, PAUZE_MIN)
                pauze_laag = min(pauze_laag, pauze)
                pauze_hoog = max(pauze_hoog, pauze)

            if nieuw and nieuw % 25 == 0:
                log(f"  {i}/{len(reeks)}  {dag}  nieuw={nieuw} "
                    f"overgeslagen={overgeslagen} h5={uitgepakt} "
                    f"{totaal_bytes / 1e9:.2f} GB  pauze={pauze:.0f}s")

        log(f"\nKlaar. Nieuw: {nieuw}, al aanwezig: {overgeslagen}, "
            f"{totaal_bytes / 1e9:.2f} GB gedownload.")
        log(f"Uitgepakte .h5-bestanden: {uitgepakt}")
        log(f"Niet in het archief : {len(ontbreekt)}")
        log(f"Onvolledig in archief: {len(onvolledig)}")
        log(f"Mislukt             : {len(mislukt)}")
        log(f"Afwijkende naam     : {len(afwijkend)}")
        if args.pauze:
            log(f"Pauze liep van {pauze_laag:.0f} tot {pauze_hoog:.0f} s, "
                f"eindigde op {pauze:.0f} s ({_aantal_429} keer 429)")
        for regel in onvolledig:
            log(f"   onvolledig: {regel}")
        if mislukt:
            log("Deze dagen opnieuw proberen door hetzelfde commando "
                "nogmaals te draaien:")
            for d in mislukt[:20]:
                log(f"   {d}")
            if len(mislukt) > 20:
                log(f"   ... en nog {len(mislukt) - 20}")

        verslagpad.write_text(json.dumps({
            "afgerond_op": datetime.now().isoformat(timespec="seconds"),
            "periode": [start.isoformat(), eind.isoformat()],
            "niet_in_archief": ontbreekt,
            "onvolledig_in_archief": onvolledig,
            "mislukt": mislukt,
            "afwijkende_naam": afwijkend,
            "aantal_429": _aantal_429,
        }, indent=2), encoding="utf-8")
        log(f"\nLogboek : {logpad}")
        log(f"Verslag : {verslagpad}")

    _logbestand = None


if __name__ == "__main__":
    main()
