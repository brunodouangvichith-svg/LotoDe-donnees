"""Veille juridique : nouvelles lois et contraintes qui touchent la gestion d'entreprise, la stratégie et les contrats.
Flux officiels, bibliothèque standard seulement. Écrit georges/data/veille_juridique.json et .md (les nouveautés s'ajoutent, 120 jours gardés).
Le tri par mots-clés est indicatif : il signale ce qu'il faut lire, il n'analyse pas les conséquences. Contenu externe stocké tel quel, jamais exécuté."""
import gzip, html, io, json, os, re, sys, tarfile, time, urllib.parse, urllib.request
from email.utils import parsedate_to_datetime
import xml.etree.ElementTree as ET

OUT = "georges/data"
FLUX = {
    "Vie publique (lois)": "https://www.vie-publique.fr/lois-feeds.xml",
    "Service-Public Entreprendre": "https://www.service-public.gouv.fr/abonnements/rss/actu-actu-pro.rss",
    "Ministère de l'Économie": "https://www.economie.gouv.fr/rss/toutesactualites",
    "CNIL": "https://www.cnil.fr/fr/rss.xml",
}
# Droit de l'UE : EUR-Lex bloque les robots, on interroge l'Office des publications (SPARQL), actes des 30 derniers jours.
# shortcut: le serveur renvoie parfois une réponse partielle (89 à 107 lignes constatées) ; la fenêtre de 30 jours relue chaque jour rattrape. Paginer si des actes manquent.
UE = "Union européenne (EUR-Lex)"
AUTRES = "Autres textes officiels (UE et Journal officiel)"
# Journal officiel « Lois et décrets » : données ouvertes de la DILA (Légifrance bloque les robots).
JO = "Journal officiel"
JORF = "https://echanges.dila.gouv.fr/OPENDATA/JORF/"
# Arrêtés sans portée pour une entreprise : personnes, concours, signatures.
INDIVIDUEL = r"nomination|délégation de (?:signature|gestion)|cessation de fonctions|tableau d.avancement|liste d.aptitude|concours|vacance d|à la retraite|portant promotion|examen professionnel|taux de promotion|dans l.emploi d|officiers publics ou ministériels"
SPARQL = """PREFIX cdm: <http://publications.europa.eu/ontology/cdm#>
SELECT DISTINCT ?celex ?date ?titre WHERE {
  ?w cdm:resource_legal_id_celex ?celex ; cdm:work_date_document ?date .
  ?e cdm:expression_belongs_to_work ?w ; cdm:expression_title ?titre ;
     cdm:expression_uses_language <http://publications.europa.eu/resource/authority/language/FRA> .
  FILTER(?date >= "%s"^^<http://www.w3.org/2001/XMLSchema#date>)
  FILTER(REGEX(STR(?celex), "^3[0-9]{4}[LR][0-9]{4}$"))
} ORDER BY DESC(?date) LIMIT 2000"""
# Débuts de mots : « contrat » couvre « contrats » et « contractuel » a sa propre entrée.
THEMES = {
    "Contrats": r"contrat|contractuel|bail|baux|clause|conditions générales|fournisseur|sous-trait|facturation|facture|créance|recouvrement|délais? de paiement|consommat|commande publique|marchés? publics?|résiliation|garantie",
    "Gestion d'entreprise": r"entreprise|employeur|salari|travail|paie\b|conventions? collectives?|accords? collectifs?|cotisation|urssaf|impôt|fiscal|tva\b|comptab|déclaration|obligation|dirigeant|société|micro-entrepr|données personnelles|rgpd|cybersécurité|sanction",
    "Stratégie": r"concurrence|investissement|subvention|aides? (aux|à l)|export|douan|environnement|climat|carbone|durabilité|csrd|énergie|émissions|antidumping|contingents? tarifaires?|intelligence artificielle|numérique|souveraineté|fusion|acquisition|reprise|transmission",
}

def texte(s):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s or "")).split())

def themes(t):
    return [n for n, mots in THEMES.items() if re.search(rf"\b(?:{mots})", t, re.I)]

def date_pub(i):
    """Date de publication AAAA-MM-JJ, ou "" si le flux n'en donne pas de lisible."""
    d = i.findtext("{http://purl.org/dc/elements/1.1/}date") or i.findtext("pubDate") or ""
    if re.match(r"\d{4}-\d\d-\d\d", d):
        return d[:10]
    try: return parsedate_to_datetime(d).strftime("%Y-%m-%d")
    except (ValueError, TypeError): return ""

def lire(source, xml):
    for i in ET.fromstring(xml).iter("item"):
        url = (i.findtext("link") or "").strip().split("?xtor=")[0]
        if not url.startswith("https://") or "/particuliers/" in url:
            continue
        titre, extrait = texte(i.findtext("title")), texte(i.findtext("description"))[:300]
        th = themes(f"{titre} {extrait}")
        if th:
            yield {"source": source, "titre": titre[:200], "url": url, "extrait": extrait, "themes": th, "publie": date_pub(i)}

def lire_ue(brut):
    """Règlements et directives. Les actes d'exécution (très techniques) sont écartés."""
    for b in json.loads(brut)["results"]["bindings"]:
        celex, titre = b["celex"]["value"], texte(b["titre"]["value"])
        if re.search(r"d[’']exécution", titre.split(" du ")[0]):
            continue
        titre = re.sub(r"\s*\(Texte présentant de l[’']intérêt pour l[’']EEE\.?\)", "", titre)
        yield {"source": UE, "titre": titre[:300], "url": f"https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX:{celex}",
               "extrait": "", "themes": themes(titre) or [AUTRES], "publie": b["date"]["value"][:10]}

def jour(n, forme="%Y-%m-%d"):
    """Date d'il y a n jours."""
    return time.strftime(forme, time.gmtime(time.time() - n * 86400))

def lire_jo(archive, depuis):
    """Lois, ordonnances et décrets numérotés, plus les arrêtés qui touchent un thème (trop nombreux pour les garder tous)."""
    with tarfile.open(fileobj=io.BytesIO(archive)) as t:  # lu en mémoire, rien n'est extrait sur le disque
        for m in t:
            if not (m.isfile() and "/texte/version/" in m.name):
                continue
            x = ET.fromstring(t.extractfile(m).read())
            ident, titre = x.findtext(".//ID") or "", texte(x.findtext(".//TITREFULL"))
            publie = x.findtext(".//DATE_PUBLI") or ""
            nature, th = x.findtext(".//NATURE"), themes(titre)
            if nature == "ARRETE":
                garde = th and not re.search(INDIVIDUEL, titre, re.I)
            else:
                garde = nature in ("LOI", "ORDONNANCE", "DECRET") and re.search(r"n[°º]", titre)
            if not garde or publie < depuis:
                continue
            yield {"source": JO, "titre": titre[:300], "url": f"https://www.legifrance.gouv.fr/jorf/id/{ident}",
                   "extrait": "", "themes": th or [AUTRES], "publie": publie}

def archives_jo(index, jours):
    noms = sorted(set(re.findall(r'href="(JORF_(\d{8})-\d{6}\.tar\.gz)"', index.decode("utf-8", "replace"))))
    if not noms:
        raise ValueError("aucune archive dans l'index")
    for nom, d in noms:
        if d >= jour(jours, "%Y%m%d"):
            yield from lire_jo(telecharge(JORF + nom), jour(30))

def telecharge(url):
    req = urllib.request.Request(url, headers={"User-Agent": "veille-juridique/1.0", "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=90) as r:
        b = r.read()
    return gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b

def markdown(date, items):
    L = [f"# Veille juridique entreprise : {date}", "", "*Tri automatique par mots-clés à partir de flux officiels : à vérifier sur le texte source, ce n'est pas un avis juridique.*", ""]
    for th in [*THEMES, AUTRES]:
        L += [f"## {th}", ""]
        L += [f"- {x['publie'] or 'repéré le ' + x['vu_le']} · [{x['titre'].replace('[', '(').replace(']', ')')}]({x['url'].replace(')', '%29')}) ({x['source']})" + (f" : {x['extrait'][:200]}".replace("<", "&lt;") if x["extrait"] else "") for x in sorted(items, key=lambda x: x["publie"] or x["vu_le"], reverse=True) if th in x["themes"]] or ["Rien à signaler."]
        L.append("")
    return "\n".join(L)

def test():
    xml = """<rss><channel><item><title>Contrats : nouvelle clause</title><link>https://x.fr/a?xtor=RSS-1</link><pubDate>Mon, 21 Dec 2026 13:00:00 +0100</pubDate><description>&lt;p&gt;Pour les entreprises&lt;/p&gt;</description></item>
    <item><title>Aide au logement</title><link>https://x.fr/particuliers/b</link><description>contrat</description></item></channel></rss>"""
    r = list(lire("t", xml))
    assert [(x["url"], x["extrait"], x["themes"]) for x in r] == [("https://x.fr/a", "Pour les entreprises", ["Contrats", "Gestion d'entreprise"])], r
    assert r[0]["publie"] == "2026-12-21"
    b = lambda c, t: {"celex": {"value": c}, "date": {"value": "2026-12-01"}, "titre": {"value": t}}
    u = list(lire_ue(json.dumps({"results": {"bindings": [b("32026R0001", "Règlement d’exécution (UE) 2026/1 de la Commission"),
        b("32026L0002", "Directive (UE) 2026/2 du Conseil sur les contrats (Texte présentant de l’intérêt pour l’EEE)"), b("32026R0003", "Règlement (UE) 2026/3 sur les abeilles")]}})))
    assert [(x["titre"], x["themes"]) for x in u] == [("Directive (UE) 2026/2 du Conseil sur les contrats", ["Contrats"]), ("Règlement (UE) 2026/3 sur les abeilles", [AUTRES])], u
    tampon = io.BytesIO()
    with tarfile.open(fileobj=tampon, mode="w:gz") as t:
        for n, (nature, titre) in enumerate([("DECRET", "Décret n° 2026-1 relatif aux contrats"), ("DECRET", "Décret du 1er mai portant nomination"), ("ARRETE", "Arrêté du 2 mai sur la TVA"), ("ARRETE", "Arrêté portant nomination au ministère du travail"), ("ARRETE", "Arrêté relatif aux abeilles")]):
            x = f"<T><ID>JORFTEXT{n}</ID><NATURE>{nature}</NATURE><DATE_PUBLI>2026-12-24</DATE_PUBLI><TITREFULL>{titre}</TITREFULL></T>".encode()
            info = tarfile.TarInfo(f"a/jorf/global/texte/version/{n}.xml"); info.size = len(x)
            t.addfile(info, io.BytesIO(x))
    d = list(lire_jo(tampon.getvalue(), "2026-12-01"))
    assert [(x["url"][-9:], x["themes"]) for x in d] == [("JORFTEXT0", ["Contrats"]), ("JORFTEXT2", ["Gestion d'entreprise"])], d
    assert themes("Le débat sur la corrida") == []

def main():
    os.makedirs(OUT, exist_ok=True)
    chemin = os.path.join(OUT, "veille_juridique.json")
    anc = json.load(open(chemin, encoding="utf-8")) if os.path.exists(chemin) else {}
    date = time.strftime("%Y-%m-%d")
    limite = jour(120)
    vus = anc.get("vus", {})  # url -> dernier jour présente dans un flux
    items, nouveaux, pannes = anc.get("items", []), [], []
    depuis = jour(30)
    jours_jo = 7 if any(x["source"] == JO and x["titre"].startswith("Arrêté") for x in items) else 30  # premier passage : un mois de rattrapage
    ue = "https://publications.europa.eu/webapi/rdf/sparql?" + urllib.parse.urlencode({"query": SPARQL % depuis, "format": "application/sparql-results+json"})
    sources = [(s, u, lambda b, s=s: lire(s, b)) for s, u in FLUX.items()] + [(UE, ue, lire_ue), (JO, JORF, lambda b: archives_jo(b, jours_jo))]
    for source, url, parse in sources:
        try:
            for x in parse(telecharge(url)):
                if x["url"] not in vus:
                    nouveaux.append({**x, "vu_le": date})
                vus[x["url"]] = date
        except Exception as e:
            pannes.append(source)
            print(f"::warning::{source} indisponible : {str(e)[:100]}", flush=True)
    if len(pannes) == len(sources):
        raise SystemExit("abandon : aucun flux lisible, rien n'est écrit")
    j = {"date": date, "nouveaux": len(nouveaux), "pannes": pannes,
         "items": nouveaux + [x for x in items if x["vu_le"] >= limite],
         "vus": {u: d for u, d in vus.items() if d >= limite}}
    with open(chemin + ".tmp", "w", encoding="utf-8") as f:
        json.dump(j, f, ensure_ascii=False, indent=1)
    os.replace(chemin + ".tmp", chemin)
    with open(os.path.join(OUT, "veille_juridique.md"), "w", encoding="utf-8") as f:
        f.write(markdown(date, j["items"]))
    print(f"{len(nouveaux)} nouveautés, {len(j['items'])} au total, pannes : {pannes or 'aucune'}")

if __name__ == "__main__":
    test()
    if "--test" not in sys.argv:
        main()
