"""Gera site/dados.json (versão enxuta da base) para o painel web."""
import json, os, datetime as dt

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOTA_MINIMA = 4  # fontes gerais: entra se o tema aparece no título ou várias vezes no resumo


def entra(a):
    return a.get("detalhado") or a["grupo"] == "Empreendedorismo e MPEs" or a["nota"] >= NOTA_MINIMA


def main():
    artigos = json.load(open(os.path.join(RAIZ, "data", "artigos.json"), encoding="utf-8"))
    estado = json.load(open(os.path.join(RAIZ, "data", "estado.json"), encoding="utf-8"))
    saida = []
    for a in artigos:
        if not entra(a):
            continue
        r = {"i": a["id"], "f": a["fonte"], "g": a["grupo"], "t": a["titulo"], "a": a["autores"][:8],
             "d": a["data"], "u": a["url"], "r": a.get("resumo", ""), "c": a.get("citacoes"),
             "tm": a["temas"], "n": a["nota"], "v": a.get("visto_em")}
        if a.get("acesso_aberto"):
            r["oa"] = 1
        if a.get("detalhado"):
            r["det"] = 1
            r["m"] = a.get("metodo", [])
            r["p"] = a.get("paises", [])
            r["of"] = 1 if a.get("online_first") else 0
            r["vol"] = a.get("volume")
            r["num"] = a.get("numero")
        elif a.get("numero") and a["grupo"] == "Working papers":
            r["num"] = a["numero"]
        saida.append(r)
    meta = {"atualizado": estado.get("ultima_coleta"), "total_base": len(artigos), "gerado": dt.date.today().isoformat()}
    os.makedirs(os.path.join(RAIZ, "site"), exist_ok=True)
    with open(os.path.join(RAIZ, "site", "dados.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "artigos": saida}, f, ensure_ascii=False, separators=(",", ":"))
    print(f"site/dados.json: {len(saida)} de {len(artigos)} artigos")


if __name__ == "__main__":
    main()
