"""Kopieer Meteobase_generatie.ipynb naar het overdrachtspakket.

Het notebook herkent zelf of het in de repo of in het overdrachtspakket staat (instelling OPLEVERING). Alleen de
figuren staan anders: in de repo naast het notebook (scripts/figuren/), in het pakket in code/figuren/ terwijl het
notebook in de hoofdmap staat. Dit script past die verwijzingen aan bij het kopiëren.

Gebruik (vanuit de hoofdmap van de repo):
    pixi run -e gabella python scripts/hulpmiddelen/naar_oplevering.py "P:/PR/5635.10/Opleveringen/Eindoplevering"
"""
import json
import sys
from pathlib import Path

bron = Path(__file__).resolve().parents[1] / "Meteobase_generatie.ipynb"
if len(sys.argv) != 2:
    sys.exit(__doc__)
doelmap = Path(sys.argv[1])
if not (doelmap / "code").is_dir() or not (doelmap / "data").is_dir():
    sys.exit(f"{doelmap} is geen overdrachtspakket (code/ en data/ ontbreken)")
doel = doelmap / "Meteobase_generatie.ipynb"

nb = json.loads(bron.read_text(encoding="utf-8"))
n = 0
for cel in nb["cells"]:
    if cel["cell_type"] != "markdown":
        continue
    tekst = "".join(cel["source"])
    nieuw = tekst.replace("](figuren/", "](code/figuren/")
    if nieuw != tekst:
        n += tekst.count("](figuren/")
        cel["source"] = nieuw.splitlines(True)
with open(doel, "w", encoding="utf-8", newline="\n") as f:
    json.dump(nb, f, ensure_ascii=False, indent=1)
    f.write("\n")
ontbreekt = [p for p in (doelmap / "code" / "figuren").glob("*")] == []
print(f"{doel} geschreven; {n} figuurverwijzing(en) naar code/figuren/"
      + ("; LET OP: code/figuren/ is leeg" if ontbreekt else ""))
