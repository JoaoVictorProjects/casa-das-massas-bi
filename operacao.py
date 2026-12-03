import argparse
from pathlib import Path
import sqlite3
import subprocess
import sys

from exportar_powerbi import publicar


def main():
    parser = argparse.ArgumentParser(description="Carga diária no servidor da Casa das Massas")
    parser.add_argument("--entrada", required=True, type=Path)
    parser.add_argument("--banco", required=True, type=Path)
    parser.add_argument("--exportacao", required=True, type=Path)
    args = parser.parse_args()
    args.banco.parent.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(
            [sys.executable, str(Path(__file__).with_name("pipeline.py")),
             "--banco", str(args.banco), "carregar", str(args.entrada)],
            check=True,
        )
        publicar(args.banco, args.exportacao, permissoes=0o640)
    except (subprocess.CalledProcessError, OSError, sqlite3.Error) as erro:
        parser.exit(1, f"Carga ou exportação interrompida: {erro}\n")
    print(f"Exportação concluída: {args.exportacao}", flush=True)


if __name__ == "__main__":
    main()
