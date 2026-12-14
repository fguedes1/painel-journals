"""Coletor de artigos para o painel de journals.

Uso:
  python coletor/coletar.py --historico   # carga completa desde os anos do fontes.yaml
  python coletor/coletar.py               # atualização: últimos 180 dias (journals/NBER) e IZA novos

Saída: data/artigos.json (lista de artigos) e data/estado.json.
"""
import argparse, datetime as dt, html, json, os, re, sys, time, urllib.parse, urllib.request
import yaml
from concurrent.futures import ThreadPoolExecutor

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = os.path.join(RAIZ, "config")
DADOS = os.path.join(RAIZ, "data")
OPENALEX = "https://api.openalex.org/works"
NBER_OPENALEX = "S2809516038"
UA = "painel-journals/0.1 (coletor academico)"
HOJE = dt.date.today()

TIPOS_OK = {"article", "review", "preprint", "report", "letter"}
LIXO = re.compile(r"^(correction|erratum|corrigendum|retraction|editorial|editor'?s note|front matter|back matter|issue information|introduction to the special issue|reviewers?|acknowledg|table of contents|book review)", re.I)

PAISES = ["Afghanistan","Albania","Algeria","Argentina","Armenia","Australia","Austria","Bangladesh","Belgium","Bolivia","Brazil","Bulgaria","Burkina Faso","Cambodia","Cameroon","Canada","Chile","China","Colombia","Costa Rica","Croatia","Czech","Denmark","Ecuador","Egypt","Estonia","Ethiopia","Finland","France","Germany","Ghana","Greece","Guatemala","Hungary","India","Indonesia","Iran","Ireland","Israel","Italy","Japan","Jordan","Kenya","Korea","Latvia","Lithuania","Malawi","Malaysia","Mexico","Morocco","Mozambique","Netherlands","New Zealand","Nigeria","Norway","Pakistan","Paraguay","Peru","Philippines","Poland","Portugal","Romania","Russia","Rwanda","Saudi Arabia","Senegal","Serbia","Singapore","Slovakia","Slovenia","South Africa","Spain","Sri Lanka","Sweden","Switzerland","Taiwan","Tanzania","Thailand","Tunisia","Turkey","Uganda","Ukraine","United Kingdom","UK","United States","US","USA","Uruguay","Vietnam","Zambia","Zimbabwe",
          "Europe","European Union","EU","Africa","Sub-Saharan Africa","Latin America","Asia","OECD","MENA","Middle East"]
NORMALIZA_PAIS = {"UK": "United Kingdom", "US": "United States", "USA": "United States", "EU": "European Union"}


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def get(url, tentativas=4, json_=True):
    for t in range(tentativas):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                corpo = r.read().decode("utf-8", "replace")
            return json.loads(corpo) if json_ else corpo
        except Exception as e:  # noqa: BLE001
            espera = 2 ** t * 3
            log(f"  falha ({e}); nova tentativa em {espera}s")
            time.sleep(espera)
    raise RuntimeError(f"não consegui baixar {url}")


def resumo_de_indice(ii):
    if not ii:
        return ""
    pos = {}
    for palavra, posicoes in ii.items():
        for p in posicoes:
            pos[p] = palavra
    return " ".join(pos[i] for i in sorted(pos))


def limpa(txt):
    txt = re.sub(r"<[^>]+>", " ", txt or "")
    txt = html.unescape(txt)
    txt = re.sub(r"^\s*(abstract|summary)\s*[:.]?\s*", "", re.sub(r"\s+", " ", txt).strip(), flags=re.I)
    return txt


# ---------------------------------------------------------------- classificação
class Classificador:
    def __init__(self, temas_cfg):
        self.temas = []
        for nome, t in temas_cfg["temas"].items():
            self.temas.append((nome, t["peso"], self._rx(t["termos"])))
        self.metodos = [(nome, self._rx(termos)) for nome, termos in temas_cfg["metodo"].items()]
        self.paises = [(p, re.compile(r"\b" + re.escape(p) + r"\b" if p.isupper() else r"\b" + re.escape(p), re.I if not p.isupper() else 0)) for p in PAISES]

    @staticmethod
    def _rx(termos):
        partes = []
        for t in termos:
            esc = re.escape(t)
            # siglas (SME, TFP, RCT...) exigem caixa e palavra inteira; demais aceitam plural/sufixo
            if t.replace("&", "").isupper():
                partes.append(r"(?-i:\b" + esc + r"s?\b)")
            else:
                partes.append(r"\b" + esc)
        return re.compile("|".join(partes), re.I)

    def aplica(self, art, detalhado):
        texto = f"{art['titulo']} {art['titulo']} {art.get('resumo', '')}"  # título conta em dobro
        temas, nota = [], 0
        for nome, peso, rx in self.temas:
            n = len(rx.findall(texto))
            if n:
                temas.append(nome)
                nota += peso * min(n, 3)
        art["temas"] = temas
        art["nota"] = nota
        if detalhado:
            art["metodo"] = [nome for nome, rx in self.metodos if rx.search(texto)]
            vistos = []
            for p, rx in self.paises:
                if rx.search(texto):
                    p2 = NORMALIZA_PAIS.get(p, p)
                    if p2 not in vistos:
                        vistos.append(p2)
            art["paises"] = vistos


# ---------------------------------------------------------------- OpenAlex
CAMPOS = "id,doi,title,publication_date,publication_year,type,is_paratext,authorships,abstract_inverted_index,cited_by_count,biblio,primary_location,open_access"


def openalex_fonte(source_id, desde, ate=None):
    """Pagina por número de página (sem chave de API o OpenAlex limita a 10 mil resultados por consulta),
    então a consulta é quebrada por ano."""
    ano_ini, ano_fim = int(desde[:4]), HOJE.year + 1
    for ano in range(ano_ini, ano_fim + 1):
        ini = max(desde, f"{ano}-01-01")
        filtro = f"primary_location.source.id:{source_id},from_publication_date:{ini},to_publication_date:{ano}-12-31"
        pagina = 1
        while True:
            q = urllib.parse.urlencode({"filter": filtro, "select": CAMPOS, "per_page": 200, "page": pagina, "sort": "publication_date:desc"})
            d = get(f"{OPENALEX}?{q}")
            yield from d["results"]
            if len(d["results"]) < 200 or pagina * 200 >= min(d["meta"]["count"], 10000):
                break
            pagina += 1
            time.sleep(0.15)


def de_openalex(w, fonte):
    titulo = limpa(w.get("title") or "")
    if not titulo or w.get("is_paratext") or LIXO.search(titulo):
        return None
    if w.get("type") not in TIPOS_OK:
        return None
    doi = (w.get("doi") or "").replace("https://doi.org/", "")
    autores = [a["author"]["display_name"] for a in w.get("authorships", []) if a.get("author")]
    bib = w.get("biblio") or {}
    loc = w.get("primary_location") or {}
    return {
        "id": doi.lower() or w["id"].split("/")[-1],
        "fonte": fonte["nome"],
        "grupo": fonte["grupo"],
        "titulo": titulo,
        "autores": autores[:15],
        "data": w.get("publication_date"),
        "ano": w.get("publication_year"),
        "doi": doi,
        "url": f"https://doi.org/{doi}" if doi else (loc.get("landing_page_url") or w["id"]),
        "resumo": limpa(resumo_de_indice(w.get("abstract_inverted_index"))),
        "citacoes": w.get("cited_by_count", 0),
        "volume": bib.get("volume"),
        "numero": bib.get("issue"),
        "online_first": not bib.get("volume"),
        "acesso_aberto": bool((w.get("open_access") or {}).get("is_oa")),
    }


def resumo_crossref(doi):
    try:
        d = get(f"https://api.crossref.org/works/{urllib.parse.quote(doi)}", tentativas=2)
        return limpa(d["message"].get("abstract", ""))
    except Exception:  # noqa: BLE001
        return ""


# ---------------------------------------------------------------- IZA
IZA_LISTA = "https://www.iza.org/publications/dp?limit=100&page={}"
MESES = {m: i for i, m in enumerate(["January","February","March","April","May","June","July","August","September","October","November","December"], 1)}


def iza_lista(pagina):
    h = get(IZA_LISTA.format(pagina), json_=False)
    itens = []
    for bloco in re.findall(r"<article.*?</article>", h, re.S):
        m = re.search(r"Discussion Paper No\.\s*(\d+)", bloco)
        u = re.search(r'href="(https://www\.iza\.org/publications/dp/\d+/[^"]+)"[^>]*>\s*(.*?)\s*</a>', bloco, re.S)
        if m and u:
            itens.append((int(m.group(1)), u.group(1), limpa(u.group(2))))
    return itens


def iza_detalhe(numero, url, titulo):
    h = get(url, json_=False)
    data_txt = re.search(r">\s*(January|February|March|April|May|June|July|August|September|October|November|December) (\d{4})\s*<", h)
    ano, mes = (int(data_txt.group(2)), MESES[data_txt.group(1)]) if data_txt else (HOJE.year, HOJE.month)
    res = re.search(r'element-copyexpandable cms-richtext[^>]*>(.*?)</div>', h, re.S)
    aut = re.search(r'text-\[#000\] font-inter text-\[14px\][^>]*>(.*?)</div>', h, re.S)
    autores = [limpa(a) for a in limpa_html_lista(aut.group(1))] if aut else []
    return {
        "id": f"iza-dp-{numero}",
        "fonte": "IZA Discussion Papers",
        "grupo": "Working papers",
        "titulo": titulo,
        "autores": autores,
        "data": f"{ano}-{mes:02d}-01",
        "ano": ano,
        "doi": "",
        "url": url,
        "resumo": limpa(res.group(1)) if res else "",
        "citacoes": None,
        "volume": None, "numero": f"DP {numero}", "online_first": False, "acesso_aberto": True,
    }


def iza_detalhe_seguro(item):
    try:
        return iza_detalhe(*item)
    except Exception as e:  # noqa: BLE001
        log(f"  IZA DP {item[0]}: ignorado nesta coleta ({e})")
        return None


def limpa_html_lista(trecho):
    return [p for p in (x.strip() for x in limpa(trecho).split(",")) if p]


# ---------------------------------------------------------------- principal
def carrega(caminho, padrao):
    if os.path.exists(caminho):
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    return padrao


def salva(caminho, obj):
    tmp = caminho + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        if isinstance(obj, list):  # um artigo por linha: diffs pequenos no git
            f.write("[\n" + ",\n".join(json.dumps(o, ensure_ascii=False, separators=(",", ":")) for o in obj) + "\n]\n")
        else:
            json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, caminho)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--historico", action="store_true")
    ap.add_argument("--sem-iza", action="store_true")
    ap.add_argument("--so", help="coletar só fontes cujo nome contenha este texto")
    args = ap.parse_args()

    fontes = yaml.safe_load(open(os.path.join(CFG, "fontes.yaml"), encoding="utf-8"))
    temas = yaml.safe_load(open(os.path.join(CFG, "temas.yaml"), encoding="utf-8"))
    clf = Classificador(temas)
    os.makedirs(DADOS, exist_ok=True)
    arq_artigos, arq_estado = os.path.join(DADOS, "artigos.json"), os.path.join(DADOS, "estado.json")
    artigos = {a["id"]: a for a in carrega(arq_artigos, [])}
    estado = carrega(arq_estado, {})
    novos = 0

    def registra(art, detalhado):
        nonlocal novos
        antigo = artigos.get(art["id"])
        if antigo:
            art["visto_em"] = antigo["visto_em"]
            if not art.get("resumo") and antigo.get("resumo"):
                art["resumo"] = antigo["resumo"]
        else:
            # na carga histórica, marca como visto na data de publicação (não aparece como "novo")
            art["visto_em"] = (art["data"] if args.historico else HOJE.isoformat()) or HOJE.isoformat()
            novos += 1
        if detalhado:
            art["detalhado"] = True
        clf.aplica(art, detalhado)
        artigos[art["id"]] = art

    janela = (HOJE - dt.timedelta(days=180)).isoformat()
    lista = list(fontes["journals"]) + [{"nome": "NBER Working Papers", "grupo": "Working papers", "openalex": NBER_OPENALEX, "nber": True}]
    for f in lista:
        if args.so and args.so.lower() not in f["nome"].lower():
            continue
        detalhado = bool(f.get("detalhado"))
        ano0 = fontes["historico_inicio"]["detalhado" if detalhado else "demais"]
        desde = f"{ano0}-01-01" if args.historico else janela
        n = 0
        for w in openalex_fonte(f["openalex"], desde):
            if f.get("nber") and "10.3386/w" not in (w.get("doi") or ""):
                continue
            art = de_openalex(w, f)
            if not art:
                continue
            if f.get("nber"):
                art["numero"] = "w" + art["doi"].split("/w")[-1]
                art["online_first"] = False
            if not art["resumo"] and art["doi"] and (detalhado or f["grupo"] == "Empreendedorismo e MPEs"):
                art["resumo"] = artigos.get(art["id"], {}).get("resumo") or resumo_crossref(art["doi"])
            registra(art, detalhado)
            n += 1
        log(f"{f['nome']}: {n} artigos")
        salva(arq_artigos, sorted(artigos.values(), key=lambda a: a.get("data") or "", reverse=True))

    if not args.sem_iza and (not args.so or "iza" in args.so.lower()):
        ultimo = estado.get("iza_ultimo", 0)
        corte_ano = fontes["historico_inicio"]["demais"]
        pagina, parar, n = 1, False, 0
        while not parar:
            itens = iza_lista(pagina)
            if not itens:
                break
            pendentes = []
            for numero, url, titulo in itens:
                if numero <= ultimo or f"iza-dp-{numero}" in artigos:
                    if not args.historico:
                        parar = True
                        break
                    continue
                pendentes.append((numero, url, titulo))
            with ThreadPoolExecutor(max_workers=4) as ex:
                detalhes = list(ex.map(iza_detalhe_seguro, pendentes))
            for art in detalhes:
                if art is None:
                    continue
                if art["ano"] < corte_ano:
                    parar = True
                    continue
                registra(art, False)
                n += 1
            log(f"  IZA: {n} (página {pagina})")
            salva(arq_artigos, sorted(artigos.values(), key=lambda a: a.get("data") or "", reverse=True))
            pagina += 1
        estado["iza_ultimo"] = max([ultimo] + [int(k.split("-")[-1]) for k in artigos if k.startswith("iza-dp-")])
        log(f"IZA Discussion Papers: {n} novos")

    estado["ultima_coleta"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    salva(arq_artigos, sorted(artigos.values(), key=lambda a: a.get("data") or "", reverse=True))
    salva(arq_estado, estado)
    log(f"Total: {len(artigos)} artigos ({novos} novos nesta coleta)")


if __name__ == "__main__":
    main()
