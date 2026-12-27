"""Veille juridique : nouvelles lois et contraintes qui touchent la gestion d'entreprise, la stratégie et les contrats.
Flux officiels, bibliothèque standard seulement. Écrit georges/data/veille_juridique.json et .md (les nouveautés s'ajoutent, 120 jours gardés).
Le tri par mots-clés est indicatif : il signale ce qu'il faut lire, il n'analyse pas les conséquences. Contenu externe stocké tel quel, jamais exécuté."""
import gzip, html, json, os, re, sys, time, urllib.request
from email.utils import parsedate_to_datetime
import xml.etree.ElementTree as ET

OUT = "georges/data"
FLUX = {
    "Vie publique (lois)": "https://www.vie-publique.fr/lois-feeds.xml",
    "Service-Public Entreprendre": "https://www.service-public.gouv.fr/abonnements/rss/actu-actu-pro.rss",
    "Ministère de l'Économie": "https://www.economie.gouv.fr/rss/toutesactualites",
    "CNIL": "https://www.cnil.fr/fr/rss.xml",
}
# Débuts de mots : « contrat » couvre « contrats » et « contractuel » a sa propre entrée.
THEMES = {
    "Contrats": r"contrat|contractuel|bail|baux|clause|conditions générales|fournisseur|sous-trait|facturation|facture|créance|recouvrement|délais? de paiement|consommat|commande publique|marchés? publics?|résiliation|garantie",
    "Gestion d'entreprise": r"entreprise|employeur|salari|travail|paie\b|cotisation|urssaf|impôt|fiscal|tva\b|comptab|déclaration|obligation|dirigeant|société|micro-entrepr|données personnelles|rgpd|cybersécurité|sanction",
    "Stratégie": r"concurrence|investissement|subvention|aides? (aux|à l)|export|douan|environnement|climat|carbone|durabilité|csrd|énergie|intelligence artificielle|numérique|souveraineté|fusion|acquisition|reprise|transmission",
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

def telecharge(url):
    req = urllib.request.Request(url, headers={"User-Agent": "veille-juridique/1.0", "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=30) as r:
        b = r.read()
    return gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b

def markdown(date, items):
    L = [f"# Veille juridique entreprise : {date}", "", "*Tri automatique par mots-clés à partir de flux officiels : à vérifier sur le texte source, ce n'est pas un avis juridique.*", ""]
    for th in THEMES:
        L += [f"## {th}", ""]
        L += [f"- {x['publie'] or 'repéré le ' + x['vu_le']} · [{x['titre'].replace('[', '(').replace(']', ')')}]({x['url'].replace(')', '%29')}) ({x['source']}) : {x['extrait'][:200].replace('<', '&lt;')}" for x in sorted(items, key=lambda x: x["publie"] or x["vu_le"], reverse=True) if th in x["themes"]] or ["Rien à signaler."]
        L.append("")
    return "\n".join(L)

def test():
    xml = """<rss><channel><item><title>Contrats : nouvelle clause</title><link>https://x.fr/a?xtor=RSS-1</link><pubDate>Mon, 21 Dec 2026 13:00:00 +0100</pubDate><description>&lt;p&gt;Pour les entreprises&lt;/p&gt;</description></item>
    <item><title>Aide au logement</title><link>https://x.fr/particuliers/b</link><description>contrat</description></item></channel></rss>"""
    r = list(lire("t", xml))
    assert [(x["url"], x["extrait"], x["themes"]) for x in r] == [("https://x.fr/a", "Pour les entreprises", ["Contrats", "Gestion d'entreprise"])], r
    assert r[0]["publie"] == "2026-12-21"
    assert themes("Le débat sur la corrida") == []

def main():
    os.makedirs(OUT, exist_ok=True)
    chemin = os.path.join(OUT, "veille_juridique.json")
    anc = json.load(open(chemin, encoding="utf-8")) if os.path.exists(chemin) else {}
    date = time.strftime("%Y-%m-%d")
    limite = time.strftime("%Y-%m-%d", time.gmtime(time.time() - 120 * 86400))
    vus = anc.get("vus", {})  # url -> dernier jour présente dans un flux
    items, nouveaux, pannes = anc.get("items", []), [], []
    for source, url in FLUX.items():
        try:
            for x in lire(source, telecharge(url)):
                if x["url"] not in vus:
                    nouveaux.append({**x, "vu_le": date})
                vus[x["url"]] = date
        except Exception as e:
            pannes.append(source)
            print(f"::warning::{source} indisponible : {str(e)[:100]}", flush=True)
    if len(pannes) == len(FLUX):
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
