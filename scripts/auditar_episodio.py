"""Auditoria OFFLINE de um episodio: nao abre navegador, nao gasta credito.

Uso:
    python3 scripts/auditar_episodio.py episodios/<NN-slug> [saldo_inicial] [saldo_atual]

Confere, cena a cena:
  - estado no ledger (assets/gerados.json): pronta / gerada / solicitada / ausente
  - arquivo existe e o md5 bate com o ledger
  - nenhum md5 nem edit-id repetido entre cenas (= mesmo clipe em duas cenas)
  - cliques de geracao por cena (assets/geracoes.jsonl): >1 clique cobrado = credito em dobro
  - se os saldos forem informados: gasto real x gasto esperado (24cr por clipe pago)

Sai com codigo 1 se achar qualquer inconsistencia.
"""
import hashlib
import json
import os
import sys

CUSTO = int(os.environ.get("CUSTO_CENA", "24"))


def md5(path):
    """Calcula o hash MD5 de um arquivo em blocos."""
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    ep = sys.argv[1].rstrip("/")
    assets = os.path.join(ep, "assets")
    with open(os.path.join(assets, "cenas.json"), encoding="utf-8") as f:
        cenas = json.load(f)
    ledger_path = os.path.join(assets, "gerados.json")
    if os.path.exists(ledger_path):
        with open(ledger_path, encoding="utf-8") as f:
            ledger = json.load(f)
    else:
        ledger = {}
    clipes = os.path.join(assets, "clipes-cena")
    variantes = os.path.join(assets, "variantes")

    # Trilha de auditoria de cliques e falhas por cena (quando geracoes.jsonl existir).
    cliques, falhas = {}, {}
    gj = os.path.join(assets, "geracoes.jsonl")
    if os.path.exists(gj):
        with open(gj, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                ev = json.loads(line)
                c = ev.get("cena")
                if ev.get("evento") == "clique_gerar":
                    cliques[c] = cliques.get(c, 0) + 1
                elif ev.get("evento") in ("falha_silenciosa", "liberada"):
                    falhas[c] = falhas.get(c, 0) + 1

    problemas = []
    vistos_md5, vistos_eid = {}, {}
    pagos = 0
    print("%-5s %-11s %-9s %-9s %s" % ("cena", "estado", "md5", "edit-id", "obs"))
    for i in range(len(cenas)):
        ent = ledger.get(str(i)) or {}
        arq = os.path.join(clipes, "scene_%02d.mp4" % i)
        obs = []
        if not ent:
            estado = "ausente"
        elif ent.get("status") == "solicitada":
            estado = "SOLICITADA"
            obs.append("clique feito em %s; reexecute o lote para reconciliar" % ent.get("ts"))
        elif ent.get("md5"):
            estado = "pronta"
            pagos += 1
            if not os.path.exists(arq):
                estado = "SEM ARQ"
                problemas.append("cena %d: ledger tem md5 mas o arquivo sumiu (rebaixar, nao regerar)" % i)
            elif md5(arq) != ent["md5"]:
                estado = "MD5 DIF"
                problemas.append("cena %d: arquivo difere do ledger" % i)
        else:
            estado = "gerada"
            pagos += 1
            obs.append("clipe existe no Flow, falta baixar (reexecute o lote)")
        m, e = ent.get("md5", ""), ent.get("edit_id", "")
        if m:
            if m in vistos_md5:
                problemas.append("cenas %d e %d com o MESMO arquivo (md5)" % (vistos_md5[m], i))
            vistos_md5[m] = i
        if e:
            if e in vistos_eid:
                problemas.append("cenas %d e %d apontam para o MESMO clipe do Flow" % (vistos_eid[e], i))
            vistos_eid[e] = i
        cobrados = cliques.get(i, 0) - falhas.get(i, 0)
        if cobrados > 1:
            problemas.append("cena %d: %d cliques cobrados (credito em dobro)" % (i, cobrados))
        if ent.get("nota"):
            obs.append(ent["nota"][:70])
        print("%-5d %-11s %-9s %-9s %s" % (i, estado, m[:8], e[:8], "; ".join(obs)))

    # Variante = clipe pago que nao esta em uso (copia do clipe oficial nao conta 2x).
    extras = []
    if os.path.isdir(variantes):
        for fname in sorted(os.listdir(variantes)):
            if fname.endswith(".mp4") and md5(os.path.join(variantes, fname)) not in vistos_md5:
                extras.append(fname)
    if extras:
        print("\nvariantes pagas e nao usadas (%d): %s" % (len(extras), ", ".join(extras)))
    total_pago = pagos + len(extras)
    print("\nclipes pagos: %d em uso + %d variantes = %d  ->  %dcr" % (pagos, len(extras), total_pago, total_pago * CUSTO))
    print("faltam gerar: %d cenas  ->  %dcr" % (len(cenas) - pagos, (len(cenas) - pagos) * CUSTO))
    if extras:
        print("desperdicio: %dcr (%d clipe(s) pago(s) fora do video)" % (len(extras) * CUSTO, len(extras)))

    if len(sys.argv) >= 4:
        ini, atual = int(sys.argv[2]), int(sys.argv[3])
        real = ini - atual
        print("saldo: %d -> %d = %dcr gastos | esperado %dcr" % (ini, atual, real, total_pago * CUSTO))
        if real != total_pago * CUSTO:
            problemas.append("gasto real (%dcr) != esperado (%dcr): ha geracao nao registrada ou pendente"
                             % (real, total_pago * CUSTO))

    if problemas:
        print("\nPROBLEMAS:")
        for p in problemas:
            print("  -", p)
        return 1
    print("\nOK: nenhuma inconsistencia.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
