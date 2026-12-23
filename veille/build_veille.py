#!/usr/bin/env python3
"""Veille quotidienne des consultations ouvertes (BOAMP / DILA) pour la page publique.

Genere, sans dependance externe :
  veille/index.html   la page publique (tableau filtrable cote navigateur)
  veille/feed.xml     un flux RSS (une entree par consultation)
  veille/veille.json  les donnees brutes

Regles de justesse apprises a la dure :
  - le BOAMP garde l'avis initial ET publie le rectificatif comme un avis separe,
    avec le meme contractfolderid : on garde l'avis de dateparution la plus recente ;
  - `datelimitereponse` est en UTC, les acheteurs lisent l'heure de Paris ;
  - un marche reserve (res-ws) ne se propose pas a une entreprise classique :
    on l'affiche, c'est une information publique, mais on ne le vend pas.

Aucune donnee personnelle : uniquement des avis publics.
"""
import datetime as dt
import html
import json
import os
import sys
import urllib.parse
import urllib.request

BASE = ("https://boamp-datadila.opendatasoft.com/api/explore/v2.1"
        "/catalog/datasets/boamp/records")
UA = {"User-Agent": "Mozilla/5.0 mika-veille-marches-publics"}
OUT = os.path.dirname(os.path.abspath(__file__))
JOURS = int(os.environ.get("VEILLE_JOURS", "21"))

THEMES = {
    "nettoyage": ['search(objet,"nettoyage")', 'search(objet,"propreté")',
                  'search(objet,"entretien des locaux")', 'search(objet,"vitrerie")'],
    "espaces verts": ['search(objet,"espaces verts")', 'search(objet,"espaces naturels")',
                      'search(objet,"élagage")'],
    "denrées": ['search(objet,"denrées")', 'search(objet,"restauration collective")',
                'search(objet,"fruits et légumes")'],
    "travaux": ['search(objet,"travaux")', 'search(objet,"réhabilitation")',
                'search(objet,"rénovation")'],
}


def fetch(where, limit=100):
    params = {"where": where, "limit": str(limit),
              "order_by": "datelimitereponse asc"}
    url = BASE + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.load(r)


def paris(datestr):
    """datetime ISO UTC -> (date, heure) de Paris, en texte court."""
    if not datestr:
        return "", ""
    s = datestr.replace("Z", "+00:00")
    try:
        d = dt.datetime.fromisoformat(s)
    except ValueError:
        return datestr[:10], ""
    if d.tzinfo is None:
        d = d.replace(tzinfo=dt.timezone.utc)
    try:
        from zoneinfo import ZoneInfo
        p = d.astimezone(ZoneInfo("Europe/Paris"))
    except Exception:  # noqa: BLE001
        p = d.astimezone(dt.timezone(dt.timedelta(hours=1)))
    return p.date().isoformat(), p.strftime("%H:%M")


def collect(days):
    today = dt.date.today()
    start = today + dt.timedelta(days=1)
    end = today + dt.timedelta(days=days)
    rows = []
    for theme, parts in THEMES.items():
        where = (
            'nature_libelle="Avis de marché" '
            f"and dateparution >= date'{(today - dt.timedelta(days=40)).isoformat()}' "
            f"and datelimitereponse > date'{start.isoformat()}' "
            f"and datelimitereponse < date'{end.isoformat()}' "
            "and (" + " or ".join(parts) + ")"
        )
        try:
            data = fetch(where)
        except Exception as e:  # noqa: BLE001
            print(f"[warn] {theme}: {e}", file=sys.stderr)
            continue
        for r in data.get("results", []):
            lim = r.get("datelimitereponse") or ""
            if not lim:
                continue
            rows.append({
                "theme": theme,
                "idweb": r.get("idweb") or "",
                "folder": r.get("contractfolderid") or "",
                "paru": r.get("dateparution") or "",
                "objet": " ".join((r.get("objet") or "").split())[:160],
                "acheteur": " ".join((r.get("nomacheteur") or "").split()),
                "dept": ", ".join(r.get("code_departement") or []),
                "limite_utc": lim,
                "url": r.get("url_avis") or
                       f"https://www.boamp.fr/pages/avis/?q=idweb:{r.get('idweb')}",
            })
    resolve_rectificatifs(rows)
    out, seen = [], set()
    for r in rows:
        d, h = paris(r["limite_utc"])
        r["date"], r["heure"] = d, h
        if not (start.isoformat() <= d < end.isoformat()):
            continue
        if r["idweb"] in seen:
            continue
        seen.add(r["idweb"])
        r.pop("folder", None)
        r.pop("paru", None)
        r.pop("limite_utc", None)
        out.append(r)
    out.sort(key=lambda x: (x["date"], x["heure"], x["theme"]))
    return out


def resolve_rectificatifs(rows):
    folders = sorted({r.get("folder") for r in rows if r.get("folder")})
    latest = {}
    for i in range(0, len(folders), 25):
        chunk = folders[i:i + 25]
        where = "contractfolderid in (" + ",".join('"%s"' % f for f in chunk) + ")"
        try:
            data = fetch(where, limit=100)
        except Exception as e:  # noqa: BLE001
            print(f"[warn] rectificatifs: {e}", file=sys.stderr)
            continue
        for r in data.get("results", []):
            f = r.get("contractfolderid") or ""
            k = (r.get("dateparution") or "", r.get("idweb") or "")
            if f and (f not in latest or k > latest[f][0]):
                latest[f] = (k, r)
    for r in rows:
        rec = latest.get(r.get("folder") or "")
        if rec and rec[1].get("datelimitereponse"):
            r["limite_utc"] = rec[1]["datelimitereponse"]
            if rec[1].get("objet"):
                r["objet"] = " ".join(rec[1]["objet"].split())[:160]


CSS = """
:root{--ink:#111827;--muted:#6b7280;--line:#e5e7eb;--acc:#0f172a}
*{box-sizing:border-box}
body{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;margin:0;
color:var(--ink);line-height:1.55;background:#fff}
header,main,footer{max-width:1000px;margin:0 auto;padding:0 1.1rem}
header{padding-top:2rem}
h1{font-size:1.7rem;margin:.2rem 0 .4rem}
h2{font-size:1.15rem;margin:2rem 0 .5rem}
p.lead{color:#374151;margin:.3rem 0 1rem}
.bar{display:flex;gap:.6rem;flex-wrap:wrap;align-items:center;margin:1rem 0}
input[type=search]{padding:.55rem .7rem;border:1px solid var(--line);border-radius:8px;
font-size:1rem;min-width:260px}
.cta{background:var(--acc);color:#fff;border-radius:10px;padding:1rem 1.1rem;margin:1.3rem 0}
.cta a{color:#7dd3fc}
table{border-collapse:collapse;width:100%;font-size:.92rem}
th,td{border-bottom:1px solid var(--line);padding:.45rem .5rem;text-align:left;
vertical-align:top}
th{background:#f3f4f6;font-weight:600;position:sticky;top:0}
td.when{white-space:nowrap;font-variant-numeric:tabular-nums}
td.d{color:var(--muted);white-space:nowrap}
small,footer{color:var(--muted)}
footer{padding:2rem 1.1rem 3rem;font-size:.8rem}
.badge{display:inline-block;font-size:.72rem;background:#eef2ff;color:#3730a3;
border-radius:999px;padding:.1rem .5rem;margin-left:.35rem}
a{color:#1d4ed8}
"""


def build_html(rows, days, stamp):
    h = ["<!doctype html><html lang=fr><head><meta charset=utf-8>",
         "<meta name=viewport content='width=device-width,initial-scale=1'>",
         "<title>Consultations ouvertes en France : nettoyage, espaces verts, "
         "denrées, travaux</title>",
         "<meta name=description content=\"Les avis de marché publics (BOAMP) dont "
         "la date limite de dépôt tombe dans les "
         f"{days} prochains jours, en nettoyage, espaces verts, denrées et travaux. "
         "Mise à jour automatique chaque matin.\">",
         "<link rel=alternate type=application/rss+xml title=\"Consultations ouvertes\" "
         "href=\"feed.xml\">",
         "<link rel=canonical href=\"https://mortyon.github.io/mika-memoire-technique/veille/\">",
         "<style>" + CSS + "</style></head><body>",
         "<header><h1>Consultations ouvertes</h1>",
         "<p class=lead>Les appels d'offres publics dont la date limite de dépôt tombe "
         f"dans les {days} prochains jours, dans quatre familles de marchés : nettoyage, "
         "espaces verts, denrées et restauration collective, travaux. "
         "Données officielles du BOAMP (DILA), régénérées automatiquement chaque matin. "
         "Dates et heures de Paris.</p>",
         "<p class=lead><small>Relevé du " + stamp + " · "
         f"{len(rows)} consultations ouvertes · "
         "<a href='feed.xml'>flux RSS</a> · "
         "<a href='../marches/'>les mêmes consultations par département</a> · "
         "<a href='https://mortyon.github.io/mika-memoire-technique/plan.html'>"
         "générateur de plan gratuit</a></small></p>",
         "</header><main>",
         "<div class=cta><strong>Recevez cette liste chaque lundi, filtrée sur votre métier "
         "et vos départements.</strong> C'est gratuit et sans inscription : un mot suffit, "
         "je l'envoie le lundi matin avec les dates de dépôt en heure de Paris. "
         "<br><a href='mailto:berry@getmikai.fr?subject=Veille%20nettoyage&body=Bonjour%2C%20je%20veux%20recevoir%20la%20veille%20nettoyage%20chaque%20lundi.%20Mes%20d%C3%A9partements%20%3A%20'>"
         "Veille nettoyage</a> · "
         "<a href='mailto:berry@getmikai.fr?subject=Veille%20espaces%20verts&body=Bonjour%2C%20je%20veux%20recevoir%20la%20veille%20espaces%20verts%20chaque%20lundi.%20Mes%20d%C3%A9partements%20%3A%20'>"
         "espaces verts</a> · "
         "<a href='mailto:berry@getmikai.fr?subject=Veille%20denr%C3%A9es&body=Bonjour%2C%20je%20veux%20recevoir%20la%20veille%20denr%C3%A9es%20chaque%20lundi.%20Mes%20d%C3%A9partements%20%3A%20'>"
         "denrées</a> · "
         "<a href='mailto:berry@getmikai.fr?subject=Veille%20travaux&body=Bonjour%2C%20je%20veux%20recevoir%20la%20veille%20travaux%20chaque%20lundi.%20Mes%20d%C3%A9partements%20%3A%20'>"
         "travaux</a></div>",
         "<div class=cta><strong>Le mémoire technique est la pièce qui fait perdre "
         "des marchés.</strong> Plan section par section, pièces à joindre, rétroplanning "
         "jusqu'à l'heure limite : le générateur est gratuit et ne demande rien. "
         "<br><a href='https://mortyon.github.io/mika-memoire-technique/plan.html'>"
         "Générer le plan de mon mémoire</a> · "
         "<a href='https://mortyon.github.io/mika-memoire-technique/modele-memoire-technique.html'>"
         "Modèle Word gratuit</a></div>",
         "<div class=bar><input id=q type=search placeholder="
         "\"Filtrer par ville, acheteur ou objet…\" aria-label=Filtrer>"
         "<small id=n></small></div>",
         "<table id=t><thead><tr><th>Dépôt</th><th>Objet</th><th>Acheteur</th>"
         "<th>Dépt</th></tr></thead><tbody>"]
    for r in rows:
        d = dt.date.fromisoformat(r["date"]).strftime("%d/%m")
        h.append("<tr><td class=when>{} {}</td><td>{}{}</td><td>{}</td>"
                 "<td class=d>{}</td></tr>".format(
                     d, r["heure"] or "",
                     html.escape(r["objet"]),
                     "<span class=badge>{}</span>".format(html.escape(r["theme"]))
                     if r["theme"] != "nettoyage" else "",
                     html.escape(r["acheteur"]), html.escape(r["dept"])))
    h += ["</tbody></table>",
          "</main><footer>",
          "<p>Page éditée par Mika Consulting SAS, 60 rue François 1er, 75008 Paris, "
          "SIREN 989 321 658. Elle est produite par un agent IA de Mika, sans "
          "intervention humaine.</p>",
          "<p>Source : avis d'appel public à la concurrence et avis de marché publiés "
          "au <a href='https://www.boamp.fr/'>BOAMP</a> (DILA), licence ouverte. "
          "Les avis rectificatifs sont pris en compte (dernier avis publié par dossier). "
          "Aucune donnée personnelle. Aucun conseil juridique : seul le dossier de "
          "consultation fait foi.</p>",
          "<p><a href='https://mortyon.github.io/mika-memoire-technique/'>Rédaction du "
          "mémoire technique</a> · <a href='https://mortyon.github.io/mika-memoire-technique/"
          "veille-marque-blanche/'>Recevoir cette veille chaque lundi à votre nom (29 € TTC/mois)</a>"
          " · <a href='feed.xml'>RSS</a></p>",
          "<p><img src='https://hits.sh/mortyon.github.io/mika-memoire-technique/veille.svg' "
          "alt='vues' width='48' height='20'></p>",
          "</footer>",
          "<script>",
          "const q=document.getElementById('q'),rows=[...document.querySelectorAll"
          "('#t tbody tr')],n=document.getElementById('n');",
          "function upd(){const v=q.value.toLowerCase().trim();let c=0;"
          "for(const r of rows){const ok=!v||r.textContent.toLowerCase().includes(v);"
          "r.style.display=ok?'':'none';if(ok)c++;}"
          "n.textContent=c+' / '+rows.length+' consultations';}",
          "q.addEventListener('input',upd);upd();",
          "</script>",
          "</body></html>"]
    return "\n".join(h)


def build_feed(rows, days, stamp):
    base = "https://mortyon.github.io/mika-memoire-technique/veille/"
    items = []
    for r in rows[:120]:
        d = dt.date.fromisoformat(r["date"]).strftime("%d/%m")
        title = f"dépôt {d} {r['heure']} · {r['objet']} · {r['acheteur']}"
        desc = (f"{r['objet']} — {r['acheteur']}"
                + (f" (dép. {r['dept']})" if r["dept"] else "")
                + f" — limite de dépôt : {d} {r['heure']} (heure de Paris).")
        items.append(
            "  <item>\n"
            f"    <title>{html.escape(title)}</title>\n"
            f"    <link>{html.escape(r['url'])}</link>\n"
            f"    <guid isPermaLink=\"false\">{html.escape(r['idweb'])}</guid>\n"
            f"    <category>{html.escape(r['theme'])}</category>\n"
            f"    <description>{html.escape(desc)}</description>\n"
            "  </item>")
    return ("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
            "<rss version=\"2.0\"><channel>\n"
            "  <title>Consultations ouvertes (BOAMP) — Mika</title>\n"
            f"  <link>{base}</link>\n"
            "  <description>Appels d'offres publics dont la date limite de dépôt "
            f"tombe dans les {days} prochains jours.</description>\n"
            "  <language>fr</language>\n"
            f"  <lastBuildDate>{dt.datetime.now(dt.timezone.utc).strftime('%a, %d %b %Y %H:%M:%S +0000')}</lastBuildDate>\n"
            + "\n".join(items) + "\n</channel></rss>\n")


def main():
    days = JOURS
    rows = collect(days)
    stamp = dt.datetime.now(dt.timezone.utc).astimezone().strftime("%d/%m/%Y à %H:%M")
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "index.html"), "w", encoding="utf-8") as f:
        f.write(build_html(rows, days, stamp))
    with open(os.path.join(OUT, "feed.xml"), "w", encoding="utf-8") as f:
        f.write(build_feed(rows, days, stamp))
    with open(os.path.join(OUT, "veille.json"), "w", encoding="utf-8") as f:
        json.dump({"genere_le": dt.datetime.now(dt.timezone.utc).isoformat(),
                   "jours": days, "count": len(rows), "consultations": rows},
                  f, ensure_ascii=False, indent=1)
    print(f"veille: {len(rows)} consultations, fenetre {days} jours -> {OUT}")


if __name__ == "__main__":
    main()
