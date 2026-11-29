"""List candidate series so IDs are chosen from the APIs' own catalogs, never guessed.

  python tools/discover.py datos "IPC nacional nivel general"
  python tools/discover.py bcra  "TAMAR|A 3500|referencia"
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pipeline import fetch as F  # noqa: E402
from pipeline.common import load_config  # noqa: E402


def main(argv):
    if len(argv) != 3 or argv[1] not in ("datos", "bcra"):
        print(__doc__)
        return 2
    cfg = load_config()
    if argv[1] == "datos":
        for c in F.datos_search(cfg["apis"]["datos"], argv[2]):
            print(f"{c['id']:<34} {str(c['frequency']):<8} {str(c['start'])[:10]}..{str(c['end'])[:10]}  "
                  f"{c['title']} | {c['dataset_title']} | {c['units']}")
    else:
        rx = re.compile(argv[2], re.I)
        for e in F.bcra_catalog(cfg["apis"]["bcra"]):
            if rx.search(e.get("descripcion", "")):
                print(f"{e['idVariable']:<6} {e.get('periodicidad')} {e.get('ultFechaInformada')}  "
                      f"{e['descripcion']} | {e.get('unidadExpresion')}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
