"""
Nummert de koppen van een notebook en zet onder de titel een inhoudsopgave met links.

Gebruik (vanuit de hoofdmap van de repo; alleen standaard-Python nodig). Sla het notebook eerst op en kies daarna in
VS Code "Revert", anders overschrijft VS Code het resultaat:
    pixi run -e gabella python scripts/hulpmiddelen/nummer_notebook.py scripts/Meteobase_generatie.ipynb

Regels (opnieuw draaien na elke bewerking; oude nummers en ankers haalt het script eerst weg):

    # Titel                       eerste #-kop: geen nummer
    # Inleiding                -> 1.        (elke volgende #-kop: 1., 2., ...)
    ## Aanleiding              -> 1.1       (## onder een genummerde #-kop)
    ### ...                    -> 1.1.1
    ## A. Data ophalen         -> A.        (## met een fase-letter A-G houdt die letter)
    ### Inlezen                -> A.1
    ## Meer lezen                           (overige ##-koppen: geen nummer)

De inhoudsopgave linkt naar de id die VS Code zelf aan een kop geeft (zie slug()). Elke kop krijgt daarnaast een
anker <a id="..."></a> met diezelfde id, zodat de links ook werken in JupyterLab, nbviewer en HTML-export (die
zelf andere ids maken). Op GitHub werken links binnen een notebook niet.
"""
import json
import re
import sys
from pathlib import Path

INHOUD_ID = "inhoud"
INHOUD_BEGIN = "**Inhoud**"
OUD_NUMMER = re.compile(r"^(?:\d+\.(?:\d+(?:\.\d+)*\.?)?|[A-Z]\.(?:\d+(?:\.\d+)*\.?)?)\s+")  # "1.", "1.3", "1.3.", "B.2"
OUD_ANKER = re.compile(r'^<a id="[^"]*"></a>\n?', re.M)
KOP = re.compile(r"^(#{1,3}) (.*)$")
FASE = re.compile(r"^([A-G])\.\s+")
LEESTEKENS = re.compile(r"[\]\[!/'\"#$%&()*+,.:;<=>?@\\^{|}~`]")


def slug(kop):
    """Id die VS Code aan een kop geeft: kleine letters, spaties -> '-', leestekens weg ('1.2 Begrippen' ->
    '12-begrippen'). VS Code volgt geen <a id> in een andere cel, wel deze id."""
    tekst = re.sub(r"\s+", "-", kop.strip().lower())
    return LEESTEKENS.sub("", tekst).strip("-")


def is_inhoud(cel):
    return cel.get("id") == INHOUD_ID or "".join(cel["source"]).lstrip().startswith(INHOUD_BEGIN)


def nummer_koppen(cellen):
    """Zet nummers en ankers in de koppen; geeft de regels van de inhoudsopgave terug."""
    inhoud = []
    titel_gehad = False
    n_hoofdstuk = 0
    ouder = {1: None, 2: None}   # nummer van de laatste kop op dat niveau (None = zonder nummer)
    teller = {2: 0, 3: 0}        # volgnummer binnen de ouder
    diepte_ouder = {1: 0, 2: 0}  # inspringing in de inhoudsopgave

    for cel in cellen:
        if cel["cell_type"] != "markdown":
            continue
        regels = OUD_ANKER.sub("", "".join(cel["source"])).split("\n")
        for i, regel in enumerate(regels):
            m = KOP.match(regel)
            if not m:
                continue
            niveau, tekst = len(m.group(1)), m.group(2).strip()
            if niveau == 1 and not titel_gehad:
                titel_gehad = True
                continue
            fase = FASE.match(tekst) if niveau == 2 else None
            tekst = tekst[fase.end():] if fase else OUD_NUMMER.sub("", tekst).strip()

            if niveau == 1:
                n_hoofdstuk += 1
                nummer, label, diepte = f"{n_hoofdstuk}", None, 0
                teller[2] = 0
            elif fase:
                nummer, diepte = fase.group(1), 0
                label = f"Fase {nummer}. {tekst}"
            elif niveau == 2 and ouder[1] is not None:
                teller[2] += 1
                nummer, label, diepte = f"{ouder[1]}.{teller[2]}", None, diepte_ouder[1] + 1
            elif niveau == 3 and ouder[2] is not None:
                teller[3] += 1
                nummer, label, diepte = f"{ouder[2]}.{teller[3]}", None, diepte_ouder[2] + 1
            else:  # geen genummerde ouder: kop zonder nummer
                nummer, label, diepte = None, None, (0 if niveau <= 2 else diepte_ouder[2] + 1)

            if niveau < 3:
                ouder[niveau], diepte_ouder[niveau] = nummer, diepte
                if niveau == 1:
                    ouder[2] = None  # een nieuw hoofdstuk sluit een eerdere fase af
                teller[3] = 0
            if niveau == 2 and (fase or nummer is None):
                ouder[1] = None      # na een fase of een ongenummerde ## hoort een ## niet meer bij hoofdstuk 1

            # "1." en "A." met punt (hoofdstuk, fase); "1.2" en "A.1" zonder
            kop = f"{nummer}{'.' if '.' not in nummer else ''} {tekst}" if nummer else tekst
            regels[i] = f'<a id="{slug(kop)}"></a>\n{"#" * niveau} {kop}'
            inhoud.append("  " * diepte + f"- [{label or kop}](#{slug(kop)})")
        cel["source"] = "\n".join(regels).splitlines(True)
    return inhoud


def main(pad):
    pad = Path(pad)
    nb = json.loads(pad.read_text(encoding="utf-8"))
    cellen = [c for c in nb["cells"] if not is_inhoud(c)]
    inhoud = nummer_koppen(cellen)
    inhoudcel = {"cell_type": "markdown", "id": INHOUD_ID, "metadata": {},
                 "source": (f"{INHOUD_BEGIN} *(gemaakt met `scripts/hulpmiddelen/nummer_notebook.py`; "
                            "na bewerken opnieuw draaien)*\n\n" + "\n".join(inhoud)).splitlines(True)}
    titel = 1 if cellen and "".join(cellen[0]["source"]).lstrip().startswith("# ") else 0
    nb["cells"] = cellen[:titel] + [inhoudcel] + cellen[titel:]
    pad.write_text(json.dumps(nb, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{pad.name}: {len(inhoud)} koppen in de inhoudsopgave")


if __name__ == "__main__":
    main(sys.argv[1])
