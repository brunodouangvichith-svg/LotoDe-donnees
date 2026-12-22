from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import unicodedata
import pandas as pd


FICHIERS_CSV = [
    "loto.csv",
    "loto2017.csv",
    "loto_201902.csv",
    "loto_201911.csv",
    "nouveau_loto.csv",
]


def normaliser_colonne(nom: str) -> str:
    """Nettoie un nom de colonne (minuscules, sans accents, underscores)."""
    texte = unicodedata.normalize("NFKD", str(nom))
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    texte = texte.lower().strip()
    return re.sub(r"[^a-z0-9]+", "_", texte).strip("_")


def lire_csv_fdj(chemin: Path) -> pd.DataFrame:
    """Charge un CSV FDJ en gérant encodage, séparateur et variantes de colonnes."""
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            df = pd.read_csv(
                chemin,
                sep=None,
                engine="python",
                encoding=enc,
                dtype=str,
            )
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError(f"Impossible de decoder {chemin}")

    df.columns = [normaliser_colonne(c) for c in df.columns]
    col_date = next(
        (c for c in df.columns if "date" in c and "tirage" in c),
        next((c for c in df.columns if "date" in c), None),
    )
    if col_date is None:
        raise KeyError(f"Colonne date introuvable dans {chemin} : {list(df.columns)}")

    # Les anciennes archives sont en AAAAMMJJ, les autres en JJ/MM/AAAA :
    # dayfirst=True sur AAAAMMJJ inverserait le jour et le mois.
    texte_date = df[col_date].str.strip()
    compact = texte_date.str.fullmatch(r"\d{8}", na=False)
    df["date_tirage"] = pd.to_datetime(
        texte_date.where(compact), format="%Y%m%d", errors="coerce"
    ).fillna(
        pd.to_datetime(
            texte_date.mask(compact), dayfirst=True, format="mixed", errors="coerce"
        )
    )
    df = df.dropna(subset=["date_tirage"]).copy()
    df["source_fichier"] = chemin.name
    return df


def dedoublonner_tirages(df: pd.DataFrame) -> pd.DataFrame:
    """Supprime les doublons en conservant les 1er et 2e tirages d'une même date."""
    cles = [
        c for c in ("date_tirage", "1er_ou_2eme_tirage", "tirage", "evenement", "source")
        if c in df.columns
    ]
    return df.drop_duplicates(subset=cles)


def extraire_colonnes_boules(df: pd.DataFrame, max_boules: int) -> list[str]:
    """Repère les colonnes des boules principales (en excluant annexes et 2nd tirage)."""
    motif = re.compile(r"^(?:boule|numero|n)_?([1-6])$")
    candidats: list[tuple[int, str]] = []
    for col in df.columns:
        if any(k in col for k in ("second", "comp", "chance", "joker")):
            continue
        m = motif.match(col)
        if m and int(m.group(1)) <= max_boules:
            candidats.append((int(m.group(1)), col))
    candidats.sort(key=lambda x: x[0])
    cols = [col for _, col in candidats]
    if len(cols) < max_boules:
        raise ValueError(
            f"Attendu {max_boules} boules, trouve {cols} dans {list(df.columns)}"
        )
    return cols


def extraire_colonne_annexe(df: pd.DataFrame, motifs: tuple[str, ...]) -> str | None:
    """Repère le numéro complémentaire ou le numéro Chance."""
    return next((c for c in df.columns if any(m in c for m in motifs)), None)


def compter_frequences(
    series_list: list[pd.Series], min_val: int, max_val: int
) -> pd.DataFrame:
    """Calcule effectifs et pourcentages sur une plage d'entiers."""
    total_tirages = len(series_list[0]) if series_list else 0
    valeurs: list[pd.Series] = []
    for s in series_list:
        nums = pd.to_numeric(s, errors="coerce").dropna().astype(int)
        valeurs.append(nums[(nums >= min_val) & (nums <= max_val)])
    concat = pd.concat(valeurs, ignore_index=True) if valeurs else pd.Series(dtype=int)

    idx = pd.Index(range(min_val, max_val + 1), name="numero")
    counts = concat.value_counts().reindex(idx, fill_value=0)
    out = pd.DataFrame(
        {
            "apparitions": counts.astype(int),
            "pct_tirages": (counts / total_tirages * 100).round(2)
            if total_tirages
            else 0.0,
        }
    ).reset_index()
    return out.sort_values(by=["apparitions", "numero"], ascending=[False, True])


def charger_archives_fdj(
    dossier_data: Path, borne: pd.Timestamp, pivot: pd.Timestamp
) -> tuple[list[pd.DataFrame], list[pd.DataFrame]]:
    """Lit les 5 CSV FDJ et les répartit avant/après le changement de formule."""
    frames_avant: list[pd.DataFrame] = []
    frames_apres: list[pd.DataFrame] = []

    for nom in FICHIERS_CSV:
        chemin = dossier_data / nom
        if not chemin.exists():
            print(f"[AVERTISSEMENT] Fichier absent : {chemin}")
            continue
        df = lire_csv_fdj(chemin)
        df = df[df["date_tirage"] >= borne].copy()

        has_chance = extraire_colonne_annexe(df, ("chance",)) is not None
        if has_chance:
            frames_apres.append(df)
        else:
            avant_part = df[df["date_tirage"] < pivot]
            apres_part = df[df["date_tirage"] >= pivot]
            if not avant_part.empty:
                frames_avant.append(avant_part)
            if not apres_part.empty:
                frames_apres.append(apres_part)

    return frames_avant, frames_apres


def charger_historique_site(
    chemin: Path, borne: pd.Timestamp, pivot: pd.Timestamp
) -> tuple[list[pd.DataFrame], list[pd.DataFrame]]:
    """Lit l'historique produit par collecte_loto.py.

    Super Loto et Grand Loto sont inclus. Depuis 2008, le second tirage
    (sans numéro Chance) est exclu.
    """
    if not chemin.exists():
        raise FileNotFoundError(
            f"{chemin} absent : lancez d'abord collecte_loto.py (ou --source fdj)."
        )
    df = pd.read_csv(chemin, sep=";", encoding="utf-8-sig", dtype=str)
    df["date_tirage"] = pd.to_datetime(df["date"], format="%Y-%m-%d")
    df = df[df["date_tirage"] >= borne]

    avant = df[df["date_tirage"] < pivot].drop(columns=["numero_chance"])
    apres = df[(df["date_tirage"] >= pivot) & df["numero_chance"].notna()]
    apres = apres.drop(columns=["complementaire", "boule_6"])
    return [f for f in (avant,) if not f.empty], [f for f in (apres,) if not f.empty]


def analyser_loto(
    dossier_base: Path,
    date_debut: str = "1996-08-01",
    source: str = "site",
) -> Path:
    """Sépare les deux régimes de jeu et écrit les CSV de fréquences."""
    dossier_data = dossier_base / "data"
    dossier_sortie = dossier_base / "resultats_loto"
    dossier_sortie.mkdir(parents=True, exist_ok=True)
    borne = pd.Timestamp(date_debut)
    pivot_2008 = pd.Timestamp("2008-10-06")

    if source == "site":
        frames_avant, frames_apres = charger_historique_site(
            dossier_base / "historique_site" / "tirages_loto.csv", borne, pivot_2008
        )
    else:
        frames_avant, frames_apres = charger_archives_fdj(
            dossier_data, borne, pivot_2008
        )

    if frames_avant:
        df_avant = dedoublonner_tirages(pd.concat(frames_avant, ignore_index=True))
        cols_avant = extraire_colonnes_boules(df_avant, max_boules=6)
        freq_avant = compter_frequences([df_avant[c] for c in cols_avant], 1, 49)
        freq_avant.to_csv(
            dossier_sortie / "frequences_boules_1996_2008.csv", index=False
        )

        col_comp = extraire_colonne_annexe(df_avant, ("complementaire", "comp"))
        if col_comp:
            compter_frequences([df_avant[col_comp]], 1, 49).to_csv(
                dossier_sortie / "frequences_complementaire_1996_2008.csv",
                index=False,
            )
        print(f"Tirages 1996-2008 retenus : {len(df_avant)}")
        print(freq_avant.head(5).to_string(index=False))

    if frames_apres:
        df_apres = dedoublonner_tirages(pd.concat(frames_apres, ignore_index=True))
        cols_apres = extraire_colonnes_boules(df_apres, max_boules=5)
        freq_apres = compter_frequences([df_apres[c] for c in cols_apres], 1, 49)
        freq_apres.to_csv(
            dossier_sortie / "frequences_boules_2008_present.csv", index=False
        )

        col_chance = extraire_colonne_annexe(df_apres, ("chance",))
        if col_chance:
            freq_chance = compter_frequences([df_apres[col_chance]], 1, 10)
            freq_chance.to_csv(
                dossier_sortie / "frequences_chance_2008_present.csv", index=False
            )
            print("\nTop 3 Chance :")
            print(freq_chance.head(3).to_string(index=False))
        print(f"\nTirages 2008-present retenus : {len(df_apres)}")
        print(freq_apres.head(5).to_string(index=False))

    return dossier_sortie


def construire_resume_resultats(dossier_sortie: Path, top_n: int = 5) -> dict:
    """Lit les CSV générés dans resultats_loto et prépare un résumé compact."""
    fichiers = {
        "boules_1996_2008": "frequences_boules_1996_2008.csv",
        "complementaire_1996_2008": "frequences_complementaire_1996_2008.csv",
        "boules_2008_present": "frequences_boules_2008_present.csv",
        "chance_2008_present": "frequences_chance_2008_present.csv",
    }
    resume: dict = {}

    for cle, nom in fichiers.items():
        chemin = dossier_sortie / nom
        if not chemin.exists():
            resume[cle] = {"present": False}
            continue

        df = pd.read_csv(chemin)
        total_apparitions = (
            int(df["apparitions"].sum()) if "apparitions" in df.columns else 0
        )
        top = df.head(top_n).to_dict(orient="records")
        bottom = df.tail(top_n).iloc[::-1].to_dict(orient="records")

        resume[cle] = {
            "present": True,
            "nb_numeros": int(len(df)),
            "total_apparitions": total_apparitions,
            "top": top,
            "bottom": bottom,
        }

    return resume


def commenter_resultats_gpt63(
    dossier_sortie: Path,
    model: str = "gpt-6.3-astra",
    top_n: int = 5,
    fichier_sortie: Path | None = None,
) -> str | None:
    """Envoie le résumé agrégé des CSV à l'API OpenAI (optionnel)."""
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        print("[INFO] OPENAI_API_KEY absente : résumé GPT-6.3 ignoré.")
        return None

    try:
        from openai import OpenAI
    except ImportError:
        print("[INFO] Package 'openai' non installé (py -m pip install openai).")
        return None

    resume = construire_resume_resultats(dossier_sortie, top_n=top_n)
    client = OpenAI(api_key=api_key)

    response = client.responses.create(
        model=model,
        input=[
            {
                "role": "system",
                "content": (
                    "Tu es un analyste de données factuel. À partir des fréquences Loto FDJ "
                    "2008-present (5 boules parmi 49 + 1 numéro Chance parmi 10) : "
                    "1) rappelle brièvement que chaque tirage est indépendant et qu'aucun numéro n'est prédictible ; "
                    "2) signale toute anomalie de total (ex. lignes manquantes sur Chance) ; "
                    "3) propose 3 grilles de jeu illustratives (5 numéros uniques entre 1 et 49 + 1 numéro Chance entre 1 et 10) : "
                    "   - Grille A ('Fréquences hautes') : puisée dans le top des apparitions 2008-present ; "
                    "   - Grille B ('Fréquences basses') : puisée dans le bas du classement 2008-present ; "
                    "   - Grille C ('Équilibrée') : mix de numéros fréquents, moyens et moins sortis. "
                    "Présente les 3 grilles clairement en fin de réponse."
                ),
            },
            {
                "role": "user",
                "content": (
                    "Voici le résumé JSON des CSV générés dans resultats_loto :\n"
                    + json.dumps(resume, ensure_ascii=False, indent=2)
                ),
            },
        ],
    )

    texte = response.output_text
    cible = fichier_sortie or (dossier_sortie / "resume_gpt63.md")
    cible.write_text(texte, encoding="utf-8")
    print(f"\nSynthèse GPT-6.3 enregistrée dans : {cible}")
    print("\n" + texte)
    return texte


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Analyse des tirages du Loto")
    parser.add_argument(
        "--base-dir",
        type=Path,
        default=Path(r"C:\Users\bruno\Documents\LotoDe"),
        help="Dossier racine contenant data/ et resultats_loto/",
    )
    parser.add_argument(
        "--date-debut",
        default="1996-08-01",
        help="Date minimale des tirages au format AAAA-MM-JJ",
    )
    parser.add_argument(
        "--source",
        choices=("site", "fdj"),
        default="site",
        help="site : historique_site/ (défaut) ; fdj : archives de data/",
    )
    parser.add_argument(
        "--gpt-resume",
        action="store_true",
        help="Envoie le résumé des CSV de resultats_loto à gpt-6.3-astra",
    )
    parser.add_argument(
        "--model",
        default="gpt-6.3-astra",
        help="Identifiant du modèle OpenAI (défaut: gpt-6.3-astra)",
    )
    args = parser.parse_args()

    dossier_sortie = analyser_loto(
        args.base_dir, date_debut=args.date_debut, source=args.source
    )

    if args.gpt_resume:
        commenter_resultats_gpt63(dossier_sortie, model=args.model)