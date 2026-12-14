"""Zet een Markdown-notitie om naar een HKV-memo (Word) op basis van de template 'Memo HKV.dotx'.

Gebruik (mamba-omgeving 'stable', met pandoc en python-docx):
    python md_naar_hkv_memo.py notitie.md memo.docx --aan "Ruud" --van "Robin" --datum "15 oktober 2026" \
        --project "PR5635.10" [--onderwerp "..."] [--template "C:/HKV/Templates/HKV_algemeen/Memo HKV.dotx"]

Afspraken voor de Markdown:
- '# Titel' (eerste niveau) wordt het Onderwerp in de memokop, tenzij --onderwerp is opgegeven; hij komt niet in de tekst.
- '## 1 Hoofdstuk' wordt Kop 1 (Hoofdstuk HKV) en '### 1.2 Paragraaf' wordt Kop 2 (Paragraaf HKV). De HKV-koppen
  nummeren zelf, dus de nummers in de Markdown vervallen; houd ze gelijk aan de verwijzingen in de tekst.
- '## Kop zonder nummer' (zonder getal) wordt 'Kop 2 zonder nummer HKV' en telt niet mee in de nummering.
- Een blokcitaat ('> ...') wordt gewone tekst (Basistekst HKV).
- Tabellen krijgen 'Tabel HKV' (kopregel 'Tabelkopje HKV', cellen 'Tabeltekst HKV'), met kolombreedtes naar de inhoud;
  een tabel binnen een opsomming wordt smaller, zodat hij binnen de marge blijft.
- Een codeblok (bijv. een schema met lijntekens) komt in Consolas 7 pt met vaste regelafstand.
- Vóór en na elke tabel komt een lege regel.
- Alleen '1.', '2.', … maken een genummerde lijst; '(a)', 'b)', 'i.' aan het begin van een opsommingsregel blijven
  gewone tekst.

Werkwijze: (1) de Markdown aanpassen aan de memo; (2) pandoc met de template als referentie (stijlen, kop- en
voetteksten, marges); (3) HKV-stijlen op tekst en tabellen; (4) de memokop uit de template invoegen en invullen;
(5) kolombreedtes, tekststijl van lijsten en opmaak van codeblokken.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from docx import Document
from docx.enum.text import WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

STANDAARD_TEMPLATE = Path(r"C:\HKV\Templates\HKV_algemeen\Memo HKV.dotx")
PANDOC_KANDIDATEN = [r"<PATH_TO_PYTHON_ENV>\Library\bin\pandoc.exe"]
TEKSTSTIJLEN = ("FirstParagraph", "Plattetekst", "Compact", "Bloktekst", "BodyText")
TEKSTBREEDTE_CM = 16.0          # A4 met marges van 2,5 cm (template: 1418 twips links en rechts)
INSPRINGING_LIJST_CM = 1.4
NAMESPACES_TEMPLATE = {
    "wp14": "http://schemas.microsoft.com/office/word/2010/wordprocessingDrawing",
    "w14": "http://schemas.microsoft.com/office/word/2010/wordml",
    "w15": "http://schemas.microsoft.com/office/word/2012/wordml",
    "a14": "http://schemas.microsoft.com/office/drawing/2010/main",
}


def vind_pandoc() -> str:
    pad = shutil.which("pandoc")
    if pad:
        return pad
    for kandidaat in PANDOC_KANDIDATEN:
        if Path(kandidaat).exists():
            return kandidaat
    raise FileNotFoundError("pandoc niet gevonden (installeer het, of activeer de mamba-omgeving 'stable')")


def dotx_naar_docx(bron: Path, doel: Path) -> None:
    """Pandoc accepteert alleen .docx als referentie: alleen het content-type van het hoofddocument verandert."""
    with zipfile.ZipFile(bron) as zin, zipfile.ZipFile(doel, "w", zipfile.ZIP_DEFLATED) as zuit:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "[Content_Types].xml":
                data = data.replace(b"wordprocessingml.template.main+xml", b"wordprocessingml.document.main+xml")
            zuit.writestr(item, data)


def memo_markdown(tekst: str) -> tuple[str, str | None]:
    """Pas de Markdown aan de memo aan; geef ook de documenttitel terug (voor het Onderwerp)."""
    uit: list[str] = []
    titel: str | None = None
    in_code = False
    for regel in tekst.splitlines():
        if regel.startswith("```"):
            in_code = not in_code
            uit.append(regel)
            continue
        if in_code:
            uit.append(regel)
            continue
        if regel.startswith("# "):
            titel = titel or regel[2:].strip()
            continue
        if regel.startswith(">"):
            regel = regel[1:].lstrip(" ") if len(regel) > 1 else ""
        genummerd_h = re.match(r"^## \d+\.? (.*)$", regel)
        genummerd_p = re.match(r"^### \d+\.\d+\.? (.*)$", regel)
        if genummerd_h:
            regel = "# " + genummerd_h.group(1)
        elif genummerd_p:
            regel = "## " + genummerd_p.group(1)
        elif regel.startswith("## "):
            uit += ['::: {custom-style="Kop 2 zonder nummer HKV"}', regel[3:], ":::"]
            continue
        elif regel.startswith("### "):
            uit += ['::: {custom-style="Kop 3 zonder nummer HKV"}', regel[4:], ":::"]
            continue
        uit.append(regel)
    return "\n".join(uit) + "\n", titel


def xml_tekst(waarde: str) -> str:
    return waarde.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def memokop_xml(template: Path, velden: dict[str, str]) -> str:
    """De memokop (tabel met Aan/Van/Datum/Projectnummer/Onderwerp) uit de template, ingevuld als gewone tekst."""
    with zipfile.ZipFile(template) as z:
        x = z.read("word/document.xml").decode("utf-8")
    tabel = x[x.index("<w:tbl>"):x.index("</w:tbl>") + len("</w:tbl>")]
    vakken = list(re.finditer(
        r'(<w:p\b[^>]*>(?:(?!</w:p>).)*?<w:pStyle w:val="DocumentgegevensHKV"/>.*?</w:pPr>)(.*?)(</w:p>)',
        tabel, flags=re.S))
    waarden = [velden["aan"], velden["van"], velden["datum"], velden["project"], velden["onderwerp"]]
    if len(vakken) < len(waarden):
        raise ValueError("de memokop in de template heeft een andere opbouw dan verwacht")
    for m, w in reversed(list(zip(vakken[:5], waarden))):
        tabel = (tabel[:m.start()] + m.group(1) + f'<w:r><w:t xml:space="preserve">{xml_tekst(w)}</w:t></w:r>'
                 + m.group(3) + tabel[m.end():])
    return tabel + '<w:p><w:pPr><w:pStyle w:val="BasistekstHKV"/></w:pPr></w:p>'


def nabewerken_xml(pad: Path, template: Path, velden: dict[str, str], werkmap: Path) -> None:
    uitgepakt = werkmap / "uitgepakt"
    with zipfile.ZipFile(pad) as z:
        z.extractall(uitgepakt)
    doc = uitgepakt / "word" / "document.xml"
    x = doc.read_text(encoding="utf-8")
    for s in TEKSTSTIJLEN:
        x = re.sub(rf'<w:pStyle w:val="{s}"\s*/>', '<w:pStyle w:val="BasistekstHKV"/>', x)
    x = re.sub(r'<w:tblStyle w:val="Table"\s*/>', '<w:tblStyle w:val="TabelHKV"/>', x)
    begin = x.index("<w:document") + len("<w:document")
    kop = x[:x.index(">", begin)]
    decl = "".join(f' xmlns:{p}="{u}"' for p, u in NAMESPACES_TEMPLATE.items() if f"xmlns:{p}=" not in kop)
    x = x[:begin] + decl + x[begin:]
    i = x.index("<w:body>") + len("<w:body>")
    x = x[:i] + memokop_xml(template, velden) + x[i:]
    doc.write_text(x, encoding="utf-8")
    tijdelijk = werkmap / "herpakt.docx"
    with zipfile.ZipFile(pad) as zin, zipfile.ZipFile(tijdelijk, "w", zipfile.ZIP_DEFLATED) as zuit:
        for item in zin.infolist():
            zuit.writestr(item, b"" if item.is_dir() else (uitgepakt / item.filename).read_bytes())
    shutil.move(str(tijdelijk), str(pad))


def kolombreedtes(tabel, totaal_cm: float) -> None:
    """Verdeel de breedte naar de tekstlengte per kolom (wortel, zodat lange kolommen niet alles opeisen)."""
    n = len(tabel.columns)
    lengte = [0.0] * n
    for rij in tabel.rows:
        for k, cel in enumerate(rij.cells[:n]):
            lengte[k] = max(lengte[k], len(cel.text))
    gewicht = [max(4.0, lng) ** 0.5 for lng in lengte]
    breedte = [max(1.4, totaal_cm * g / sum(gewicht)) for g in gewicht]
    breedte = [b * totaal_cm / sum(breedte) for b in breedte]
    for k, gc in enumerate(tabel._tbl.tblGrid.findall(qn("w:gridCol"))):
        gc.set(qn("w:w"), str(int(Cm(breedte[k]).twips)))
    for rij in tabel.rows:
        for k, cel in enumerate(rij.cells[:n]):
            cel.width = Cm(breedte[k])
    tblPr = tabel._tbl.tblPr
    for tag, attrs in (("w:tblW", {"w:type": "dxa", "w:w": str(int(Cm(totaal_cm).twips))}),
                       ("w:tblLayout", {"w:type": "fixed"})):
        el = tblPr.find(qn(tag))
        if el is None:
            el = tblPr.makeelement(qn(tag), {})
            tblPr.append(el)
        for a, w in attrs.items():
            el.set(qn(a), w)


def lege_regel(stijl_id: str):
    p = OxmlElement("w:p")
    ppr = OxmlElement("w:pPr")
    ps = OxmlElement("w:pStyle")
    ps.set(qn("w:val"), stijl_id)
    ppr.append(ps)
    p.append(ppr)
    return p


def is_lege_alinea(el) -> bool:
    return el is not None and el.tag == qn("w:p") and not "".join(el.itertext()).strip()


def opmaak(pad: Path) -> tuple[int, int]:
    doc = Document(str(pad))
    namen = {s.style_id: s.name for s in doc.styles}
    for t, tabel in enumerate(doc.tables):
        if t == 0:                                    # de memokop
            continue
        # een lege regel vóór en na elke tabel (niet dubbel)
        if not is_lege_alinea(tabel._tbl.getprevious()):
            tabel._tbl.addprevious(lege_regel("BasistekstHKV"))
        if not is_lege_alinea(tabel._tbl.getnext()):
            tabel._tbl.addnext(lege_regel("BasistekstHKV"))
        vorige = tabel._tbl.getprevious()
        if is_lege_alinea(vorige):                   # de zojuist ingevoegde lege regel overslaan
            vorige = vorige.getprevious()
        in_lijst = vorige is not None and vorige.find(".//" + qn("w:numPr")) is not None
        kolombreedtes(tabel, TEKSTBREEDTE_CM - (INSPRINGING_LIJST_CM if in_lijst else 0.0))
        for r, rij in enumerate(tabel.rows):
            sid = "TabelkopjeHKV" if r == 0 else "TabeltekstHKV"
            if sid in namen:
                for cel in rij.cells:
                    for p in cel.paragraphs:
                        p.style = doc.styles[namen[sid]]
    basis = doc.styles[namen["BasistekstHKV"]]
    for p in doc.paragraphs:                          # o.a. losse lijsten krijgen van pandoc geen stijl
        if p.style is not None and p.style.style_id in ("Standaard", "Normal") and p.text.strip():
            p.style = basis
        if p.style is not None and p.style.style_id == "SourceCode":
            pf = p.paragraph_format
            pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
            pf.line_spacing = Pt(8.5)
            pf.space_before = Pt(6)
            pf.space_after = Pt(6)
            for run in p.runs:
                run.font.name = "Consolas"
                run.font.size = Pt(7)
    doc.save(str(pad))
    return len(doc.tables), len(doc.paragraphs)


def maak_memo(md: Path, uit: Path, velden: dict[str, str], template: Path) -> None:
    werkmap = Path(tempfile.mkdtemp(prefix="hkv_memo_"))
    try:
        ref = werkmap / "memo_ref.docx"
        dotx_naar_docx(template, ref)
        tekst, titel = memo_markdown(md.read_text(encoding="utf-8"))
        velden = dict(velden)
        velden["onderwerp"] = velden.get("onderwerp") or titel or md.stem
        md_memo = werkmap / "memo.md"
        md_memo.write_text(tekst, encoding="utf-8")
        tussen = werkmap / "memo.docx"
        # -fancy_lists: '(a) tekst' in een opsomming is tekst, geen genummerde sublijst (alleen 1., 2., … nummert)
        subprocess.run([vind_pandoc(), str(md_memo), "-f", "markdown+lists_without_preceding_blankline-fancy_lists",
                        "-t", "docx",
                        "--reference-doc", str(ref), "-o", str(tussen), "--metadata", "lang=nl-NL",
                        "--resource-path", str(md.parent)], check=True)
        nabewerken_xml(tussen, template, velden, werkmap)
        tabellen, alineas = opmaak(tussen)
        shutil.copyfile(tussen, uit)
        print(f"memo gemaakt: {uit} ({tabellen - 1} tabellen in de tekst, {alineas} alinea's)")
    finally:
        shutil.rmtree(werkmap, ignore_errors=True)


def main() -> None:
    p = argparse.ArgumentParser(description="Markdown-notitie → HKV-memo (Word)")
    p.add_argument("markdown", type=Path)
    p.add_argument("uitvoer", type=Path)
    p.add_argument("--aan", default="")
    p.add_argument("--van", default="")
    p.add_argument("--datum", default="")
    p.add_argument("--project", default="")
    p.add_argument("--onderwerp", default="", help="standaard: de '# Titel' uit de Markdown")
    p.add_argument("--template", type=Path, default=STANDAARD_TEMPLATE)
    a = p.parse_args()
    velden = {"aan": a.aan, "van": a.van, "datum": a.datum, "project": a.project, "onderwerp": a.onderwerp}
    maak_memo(a.markdown, a.uitvoer, velden, a.template)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError, zipfile.BadZipFile, KeyError) as fout:
        sys.exit(f"memo niet gemaakt: {fout}")
