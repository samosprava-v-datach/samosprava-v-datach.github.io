"""Write site/index.html from the data that the other sites publish.

Headlines are statements about the data. The build stops when one is no longer true,
and the last published page stays online.
"""

import csv
import json
import re
from datetime import date
from html import escape
from pathlib import Path
from statistics import median
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
HOME = "https://samosprava-v-datach.github.io/"
VOTES = f"{HOME}municipal-tracker/"
SPENDING = f"{HOME}trnava-crzp/"
SPENDING_BRATISLAVA = f"{HOME}bratislava-crzp/"
NONCOMMERCIAL = '<a href="https://creativecommons.org/licenses/by-nc/4.0/deed.sk">CC BY-NC 4.0</a>'
CITIES_HOUSING = f"{HOME}byvanie/"
BUDGETS = f"{HOME}rozpocty/"
TAXES = f"{HOME}dane-a-poplatky/"
COMPANIES = f"{HOME}mestske-podniky/"
COMPARISON = "https://raw.githubusercontent.com/samosprava-v-datach/rozpocty/main/data/comparison.json"
HOUSING = "https://raw.githubusercontent.com/samosprava-v-datach/byvanie/main/cities/{}/homes.json"
CONTACT = "samosprava.data.opravy@gmail.com"

# "39 € za …": topics of the spending site whose form changes after "za"
AFTER_ZA = {
    "Odpad a čistota": "odpad a čistotu",
    "Energie a voda": "energie a vodu",
    "Správa budov a majetku": "správu budov a majetku",
    "Školy a sociálna pomoc": "školy a sociálnu pomoc",
    "Kultúra a šport": "kultúru a šport",
    "Električky, trolejbusy a MHD": "električky, trolejbusy a MHD",
}
SPENDING_SITES = {"trnava": SPENDING, "bratislava": SPENDING_BRATISLAVA}
# Cities with a page about the budget and a page about flats
CAPITALS = {  # name, and its form after "v"
    "banska-bystrica": ("Banská Bystrica", "Banskej Bystrici"),
    "bratislava": ("Bratislava", "Bratislave"),
    "kosice": ("Košice", "Košiciach"),
    "nitra": ("Nitra", "Nitre"),
    "presov": ("Prešov", "Prešove"),
    "trencin": ("Trenčín", "Trenčíne"),
    "trnava": ("Trnava", "Trnave"),
    "zilina": ("Žilina", "Žiline"),
}
OTHER_SITES = {
    slug: [
        *([(SPENDING_SITES[slug], "Výdavky")] if slug in SPENDING_SITES else []),
        (f"{BUDGETS}{slug}/", "Rozpočet a dlh"),
        (f"{CITIES_HOUSING}{slug}/", "Byty a obyvatelia"),
        (f"{TAXES}{slug}/", "Dane a poplatky"),
        (f"{COMPANIES}{slug}/", "Mestské podniky"),
    ]
    for slug in CAPITALS
}


def fetch(url: str) -> str:
    with urlopen(Request(url, headers={"User-Agent": "samosprava-v-datach"}), timeout=60) as reply:
        return reply.read().decode("utf-8")


def fetch_json(url: str) -> dict:
    return json.loads(fetch(url))


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"Nothing was written: {message}")


def num(value: int) -> str:
    return f"{value:,}".replace(",", "\u00a0")


def millions(euros: float) -> str:
    return f"{euros / 1e6:.1f}".replace(".", ",")


def day(iso: str) -> str:
    year, month, number = iso.split("-")
    return f"{int(number)}.\u00a0{int(month)}.\u00a0{year}"


def finding(headline: str, chart: str, note: str, url: str = "", label: str = "") -> str:
    link = f'<a href="{url}">{label}</a>' if url else ""
    return f"""<article class="finding"><div class="wrap">
<h2>{headline}</h2>
{chart}
<div class="foot"><p class="note">{note}</p>{link}</div>
</div></article>
"""


def over_common_term(councils: list[dict]) -> list[dict]:
    """Give all councils the numbers of the same term, the newest that every one of them reached.

    The votes site moves a council to the new term after its fifth session. That happens at
    different times, and the councils here are compared with each other.
    """
    term = min(c["summary"]["compare_term_id"] for c in councils)
    result = []
    for council in councils:
        summary = council["summary"]
        if summary["compare_term_id"] != term:
            overview = fetch_json(f"{VOTES}assets/data/{council['slug']}/terms/{term}/overview_full_abs0n.json")
            summary = summary | {
                "compare_term_id": term,
                "compare_votes": overview["total_votes_in_window"],
                "compare_councilors": len(overview["councilors"]),
                "median_participation": median(c["participation_rate"] for c in overview["councilors"]),
            }
        result.append(council | {"summary": summary})
    return result


def voting(cities: list[dict]) -> str:
    """How often the councillors of the regional capitals vote, a dot for each of them."""
    require({c["slug"] for c in cities} == set(CAPITALS), "the votes are from other cities")
    cities = sorted(cities, key=lambda c: -c["summary"]["median_participation"])
    term = cities[0]["summary"]["compare_term_id"]
    rows = ""
    for city in cities:
        slug, typical = city["slug"], city["summary"]["median_participation"] * 100
        people = fetch_json(f"{VOTES}assets/data/{slug}/terms/{term}/overview_full_abs0n.json")["councilors"]
        require(len(people) == city["summary"]["compare_councilors"], f"the councillors of {slug} do not agree with the summary")
        dots = "".join(f'<i style="left:{person["participation_rate"] * 100:.1f}%"></i>' for person in people)
        rows += (
            f'<tr><th scope="row"><a href="{VOTES}?city={slug}&amp;term={term}">{escape(city["name"])}</a></th>'
            f'<td class="plot strip" aria-hidden="true"><span style="--zero:0%">{dots}<em style="left:{typical:.1f}%"></em></span></td>'
            f"<td>{len(people)}</td><td>{typical:.0f}\u00a0%</td></tr>"
        )
    low, high = (round(c["summary"]["median_participation"] * 100) for c in (cities[-1], cities[0]))
    require(low < high, "the councils of all cities vote equally often")
    return finding(
        f"Bežný poslanec krajského mesta sa zapojí do {low} až {high} zo 100 hlasovaní",
        '<table class="twin"><thead><tr><th>Mesto</th><td class="plot scale" aria-hidden="true"><b>0\u00a0%</b><b>100\u00a0%</b></td><th>Poslanci</th><th>Bežná účasť</th></tr></thead>'
        f"<tbody>{rows}</tbody></table>",
        f"Každý bod je jeden poslanec mestského zastupiteľstva v rokoch {term.replace('-', ' až ')}. Čiara označuje bežnú účasť, čiže medián: polovica "
        "poslancov má účasť vyššiu, polovica nižšiu. Ako neúčasť rátame aj to, keď bol poslanec v sále a nehlasoval. Zdroj: záznamy o hlasovaní miest.",
        VOTES,
        "Hlasovania v mestách a krajoch",
    )


def spending() -> tuple[str, str, str]:
    """Where 100 € of the invoices go in each city, their total and its year, as the spending sites state them."""
    strips, topics, totals, years = "", [], [], set()
    for slug, url in SPENDING_SITES.items():
        city, where = CAPITALS[slug]
        page = fetch(url)
        lead = re.search(r'<p class="lead">(.+?) mesto dostalo faktúry za <strong>(([\d,]+)\smil\.\s€)</strong>', page)
        pieces = [
            (name, int(euros), short)
            for name, euros, short in re.findall(
                r'title="([^"]+): (\d+) € zo 100 €".*?<span class="short">(.+?)</span>', page
            )
        ]
        require(bool(lead) and len(pieces) >= 6, f"the spending site of {city} has a different form")
        require(max(pieces, key=lambda p: p[1])[0] != "Nezaradené", f"most invoices of {city} have no topic")
        period, total, amount = lead.groups()
        loaded = re.search(r"<tr>(?:(?!</tr>).)*?[Ff]aktúry(?:(?!</tr>).)*?(\d+\.\s\d+\.\s\d{4})", fetch(f"{url}metodika/"), re.S)
        require(bool(loaded), f"the methodology of {city} does not say when the invoices were loaded")
        # A smaller piece has no room for its label.
        named = [piece for piece in pieces if piece[0] != "Nezaradené" and piece[1] >= 5][:6]
        rest = 100 - sum(euros for _, euros, _ in named)
        parts = "".join(
            f'<li style="flex:{euros}"><b>{euros}\u00a0€</b><span>{name if euros >= 10 else short}</span></li>'
            for name, euros, short in [*named, ("Ostatné", rest, "Ostatné")]
        )
        strips += (
            f'<h3 class="city"><a href="{url}">Výdavky mesta {city}</a> <span>{period}, spolu {total}, údaje z {loaded[1]}</span></h3>'
            f'<ul class="eu">{parts}</ul>'
        )
        name = named[0][0]
        topics.append(f"v\u00a0{where} za {AFTER_ZA.get(name, name[0].lower() + name[1:])}")
        totals.append(float(amount.replace(",", ".")))
        years |= set(re.findall(r"\b20\d\d\b", period))
    html = finding(
        f"Najviac peňazí na faktúrach je {', '.join(topics)}",
        strips,
        "Každý pás je 100\u00a0€ z faktúr, ktoré mesto dostalo. Mestá dopĺňajú faktúry aj spätne, preto sa súčty môžu ešte zvýšiť. Tému sme odhadli podľa predmetu faktúry. Každé mesto má vlastné členenie tém, "
        "preto sa pásy nedajú porovnať položku po položke. Príspevok Bratislavy na prevádzku MHD medzi faktúrami takmer nie je. "
        "Zdroj: otvorené dáta mesta Trnava a Mesto Bratislava - "
        f'<a href="https://data.bratislava.sk/">https://data.bratislava.sk</a>, {NONCOMMERCIAL}, len na nekomerčné použitie.',
    )
    return html, f"{sum(totals):.1f}".replace(".", ",") + "\u00a0mil.\u00a0€", " a ".join(sorted(years))


def budgets(comparison: dict) -> str:
    """Debt of all regional capitals as a share of what they receive in a year."""
    cities, year = sorted(comparison["peers"]["cities"], key=lambda c: -c["debt_pct"]), comparison["peers"]["year"]
    require({c["slug"] for c in cities} == set(CAPITALS), "the comparison of budgets has other cities")
    top = cities[0]["debt_pct"]
    require(top > cities[1]["debt_pct"] and cities[-1]["debt_pct"] < cities[-2]["debt_pct"], "two cities share the highest or the lowest debt")
    rows = "".join(
        f'<tr><th scope="row"><a href="{BUDGETS}{c["slug"]}/">{c["name"]}</a></th>'
        f'<td class="plot" aria-hidden="true"><span style="--zero:0%"><i class="debt" style="left:0;width:{c["debt_pct"] / top * 100:.1f}%"></i></span></td>'
        f'<td>{millions(c["debt"])}</td><td>{str(c["debt_pct"]).replace(".", ",")}\u00a0%</td></tr>'
        for c in cities
    )
    return finding(
        f"V pomere k výnosom dlhuje z krajských miest najviac {cities[0]['name']}, najmenej {cities[-1]['name']}",
        '<table class="twin"><thead><tr><th>Mesto</th><td class="plot"></td><th>Dlh v mil.\u00a0€</th><th>K výnosom</th></tr></thead>'
        f"<tbody>{rows}</tbody></table>",
        f"Bankové úvery a pôžičky od štátu na konci roka {year}, bez úverov zo Štátneho fondu rozvoja bývania a z Environmentálneho fondu. "
        "Porovnávame ich s výnosmi mesta za celý rok, bez rezerv a opravných položiek. Dlh a ukazovateľ podľa zákona sú na stránkach miest a môžu sa líšiť. "
        "Bratislava a Košice odovzdávajú časť daní mestským častiam, preto sa s ostatnými mestami dajú porovnať iba približne. "
        "Zdroj: Register účtovných závierok.",
        BUDGETS,
        "Rozpočty a dlhy miest",
    )


def companies(rows: list[dict]) -> str:
    """Bank loans of the companies in which a regional capital has more than half."""
    slugs = {name: slug for slug, (name, _) in CAPITALS.items()}
    require({r["mesto"] for r in rows} == set(slugs), "the companies are from other cities")
    years = {r["rok"] for r in rows}
    require(len(years) == 1, f"the companies have statements from different years: {sorted(years)}")
    loans = {name: [float(r["bankove_uvery_eur"]) for r in rows if r["mesto"] == name and r["skupina_podielu"] == "vacsinovy"] for name in slugs}
    require(all(loans.values()), "a city has no company with a majority share")
    cities = sorted(((name, len(own), sum(own)) for name, own in loans.items()), key=lambda row: -row[2])
    top = cities[0]
    require(top[2] > sum(debt for _, _, debt in cities[1:]), "companies of one city no longer owe more than all the others together")
    body = "".join(
        f'<tr><th scope="row"><a href="{COMPANIES}{slugs[name]}/">{name}</a></th>'
        f'<td class="plot" aria-hidden="true"><span style="--zero:0%"><i class="debt" style="left:0;width:{debt / top[2] * 100:.1f}%"></i></span></td>'
        f"<td>{count}</td><td>{millions(debt)}</td></tr>"
        for name, count, debt in cities
    )
    return finding(
        f"Mestské firmy v {CAPITALS[slugs[top[0]]][1]} dlhujú bankám viac ako firmy všetkých ostatných krajských miest spolu",
        '<table class="twin"><thead><tr><th>Mesto</th><td class="plot"></td><th>Firmy</th><th>Úvery v mil.\u00a0€</th></tr></thead>'
        f"<tbody>{body}</tbody></table>",
        f"Bankové úvery na konci roka {years.pop()} v akciových spoločnostiach a s. r. o., v ktorých má mesto viac ako polovicu. Počítame celý úver firmy, "
        "aj keď v nej má podiel aj niekto iný. Tieto úvery nie sú v dlhu miest v grafe vyššie. Spoločné podniky s podielom 50\u00a0% a menšinové účasti sú na stránkach miest. "
        "Zdroj: Register účtovných závierok a dokumenty miest.",
        COMPANIES,
        "Mestské podniky krajských miest",
    )


def housing(cities: dict[str, dict]) -> str:
    """Flats and residents of all regional capitals, by slug."""
    change = lambda rows: (rows["2021"] - rows["2011"]) / rows["2011"] * 100
    changes = sorted(((slug, change(d["flats"]), change(d["census"])) for slug, d in cities.items()), key=lambda row: -row[1])
    require(min(flats for _, flats, _ in changes) > 0, "flats no longer rose in every regional capital")
    grown = [CAPITALS[slug][1] for slug, _, people in changes if people > 0]
    require(0 < len(grown) < len(changes) / 2, "residents no longer rose only in a few regional capitals")
    values = [v for row in changes for v in row[1:]]
    low, span = min(values), max(values) - min(values)
    percent = lambda v: f"{'+' if v > 0 else '−'}{abs(v):.0f}\u00a0%"
    bar = lambda v, name: f'<i class="{name}" style="left:{(min(v, 0) - low) / span * 100:.1f}%;width:{abs(v) / span * 100:.1f}%"></i>'
    rows = "".join(
        f'<tr><th scope="row"><a href="{CITIES_HOUSING}{slug}/">{CAPITALS[slug][0]}</a></th>'
        f'<td class="plot" aria-hidden="true"><span style="--zero:{-low / span * 100:.1f}%">{bar(flats, "flats")}{bar(people, "people")}</span></td>'
        f"<td>{percent(flats)}</td><td>{percent(people)}</td></tr>"
        for slug, flats, people in changes
    )
    where = " a ".join(filter(None, (", ".join(grown[:-1]), grown[-1])))
    return finding(
        f"Bytov pribudlo vo všetkých krajských mestách, obyvateľov len v {where}",
        '<table class="twin"><thead><tr><th>Mesto</th><td class="plot"></td><th class="flats">Byty</th><th class="people">Obyvatelia</th></tr></thead>'
        f"<tbody>{rows}</tbody></table>",
        "Zmena medzi sčítaniami v rokoch 2011 a 2021. Počítame všetky byty a obyvateľov s trvalým pobytom. "
        "Rozdiel medzi sčítaniami nie je počet dokončených bytov. Zdroj: Štatistický úrad SR.",
        f"{CITIES_HOUSING}porovnanie/",
        "Porovnanie krajských miest",
    )


def taxes(cities: list[dict]) -> str:
    """What the same household pays in a year in each regional capital."""
    total_key, pass_key, year_key = "Modelová domácnosť spolu (€/rok)", "MHD najlacnejšie na celý rok (€)", "Platnosť daní (rok)"
    require({c["Slug"] for c in cities} == set(CAPITALS), "the taxes and fees are from other cities")
    years = {c[year_key] for c in cities}
    require(len(years) == 1, f"the taxes are from different years: {sorted(years)}")
    bills = sorted(((c["Slug"], float(c[total_key]), 2 * float(c[pass_key])) for c in cities), key=lambda row: -row[1])
    require(round(bills[0][1]) > round(bills[1][1]) and round(bills[-1][1]) < round(bills[-2][1]), "two cities share the highest or the lowest bill")
    rows = "".join(
        f'<tr><th scope="row"><a href="{TAXES}{slug}/">{CAPITALS[slug][0]}</a></th>'
        f'<td class="plot" aria-hidden="true"><span style="--zero:0%"><i class="debt" style="left:0;width:{total / bills[0][1] * 100:.1f}%"></i></span></td>'
        f"<td>{fares:.0f}\u00a0€</td><td>{total:.0f}\u00a0€</td></tr>"
        for slug, total, fares in bills
    )
    return finding(
        f"Za daň z bytu, odpad a MHD zaplatí rovnaká domácnosť najviac v {CAPITALS[bills[0][0]][1]}, najmenej v {CAPITALS[bills[-1][0]][1]}",
        '<table class="twin"><thead><tr><th>Mesto</th><td class="plot"></td><th>Z toho MHD</th><th>Spolu za rok</th></tr></thead>'
        f"<tbody>{rows}</tbody></table>",
        f"Trojčlenná domácnosť v 70 m² byte v roku {years.pop()}, dvaja dospelí jazdia MHD celý rok na najlacnejší predplatný lístok. Pri kúpe mesačných "
        "lístkov je poradie miest iné. V Bratislave sa za odpad platí podľa nádob, preto je jej suma skôr spodným odhadom. "
        "Zdroj: všeobecne záväzné nariadenia miest a cenníky dopravcov.",
        TAXES,
        "Dane a poplatky v krajských mestách",
    )


def places(councils: list[dict]) -> str:
    """Every city and region with links to all that the sites have about it."""
    order = str.maketrans("áäčďéíĺľňóôŕšťúýž", "aacdeillnoorstuyz")

    def table(level_name: str, rows: list[dict], more: bool) -> str:
        body = ""
        for council in sorted(rows, key=lambda c: c["name"].lower().translate(order)):
            summary = council["summary"]
            url = f"{VOTES}?city={council['slug']}&amp;term={summary['compare_term_id']}"
            links = ", ".join(
                f'<a href="{link}">{text}</a>' for link, text in OTHER_SITES.get(council["slug"], [])
            )
            body += (
                f'<tr><td><a href="{url}">{escape(council["name"].replace(" (VÚC)", ""))}</a></td>'
                f'<td class="num">{summary["median_participation"] * 100:.0f}\u00a0%</td>'
                f"{f'<td>{links}</td>' if more else ''}</tr>\n"
            )
        head = "<th>Ďalšie prehľady</th>" if more else ""
        return (
            f'<table class="data"><thead><tr><th>{level_name}</th><th class="num">Účasť</th>{head}'
            f"</tr></thead><tbody>\n{body}</tbody></table>"
        )

    regions = [c for c in councils if c["level"] == "region"]
    cities = [c for c in councils if c["level"] != "region"]
    return f'<div class="places">{table("Mesto", cities, True)}{table("Kraj", regions, False)}</div>'


def fetch_csv(url: str) -> list[dict]:
    return list(csv.DictReader(fetch(url).removeprefix("\ufeff").splitlines()))


def main() -> None:
    councils = over_common_term(
        [c for c in fetch_json(f"{VOTES}assets/data/jurisdictions.json")["jurisdictions"] if c["has_data"]]
    )
    term = councils[0]["summary"]["compare_term_id"].replace("-", " až ")
    people = sum(c["summary"]["compare_councilors"] for c in councils)
    votes = sum(c["summary"]["compare_votes"] for c in councils)

    money, total, year = spending()
    findings = (
        voting([c for c in councils if c["level"] == "city"])
        + money
        + budgets(fetch_json(COMPARISON))
        + companies(fetch_csv(f"{COMPANIES}mestske-podniky.csv"))
        + housing({slug: fetch_json(HOUSING.format(slug.replace("-", "_"))) for slug in CAPITALS})
        + taxes(fetch_csv(f"{TAXES}dane-a-poplatky.csv"))
    )
    description = (
        "Ako hlasujú poslanci, na čo mestá míňajú, koľko dlhujú ony a ich firmy, koľko bytov v nich pribúda a koľko v nich domácnosti platia na daniach a poplatkoch. "
        "Prehľady z verejných záznamov slovenských miest a krajov."
    )
    html = f"""<!doctype html>
<html lang="sk">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Samospráva v dátach</title>
<meta name="description" content="{description}">
<link rel="canonical" href="{HOME}">
<meta property="og:type" content="website">
<meta property="og:locale" content="sk_SK">
<meta property="og:url" content="{HOME}">
<meta property="og:title" content="Samospráva v dátach">
<meta property="og:description" content="{description}">
<meta property="og:image" content="{HOME}logo/avatar-500.png">
<link rel="icon" href="logo/favicon.svg">
<link rel="stylesheet" href="samosprava.css">
<link rel="stylesheet" href="style.css">
<script src="theme.js"></script>
<script src="report.js" defer></script>
</head>
<body>
<a class="skip" href="#obsah">Preskočiť na obsah</a>
<header class="site-head"><div class="wrap"><img src="logo/logo.svg" alt=""><b><a href="./">Samospráva v dátach</a></b><small>neoficiálny projekt</small><a class="src" href="#zdroje">Odkiaľ sú údaje</a><a class="report" href="https://github.com/samosprava-v-datach/samosprava-v-datach.github.io/issues/new?template=chyba.yml" target="_blank" rel="noopener">Nahlásiť chybu</a></div></header>
<main id="obsah">
<div class="wrap intro">
<h1>Slovenské mestá a kraje v číslach</h1>
<p class="lead">Z verejných záznamov zisťujeme, ako hlasujú poslanci, na čo mestá míňajú, koľko dlhujú ony a ich firmy, koľko bytov v nich pribúda a koľko v nich domácnosti platia na daniach a poplatkoch. Pri každom grafe je odkaz na podrobné údaje, takže si čísla môžete overiť.</p>
<p class="lead"><a href="#mesta">Nájdite svoje mesto alebo kraj</a></p>
<dl class="figures">
  <div><dt>poslancov v {len(councils)} mestských a krajských zastupiteľstvách (kto sedel v dvoch, je tu dvakrát)</dt><dd>{num(people)}</dd></div>
  <div><dt>hlasovaní z volebného obdobia {term}, ktoré sme zozbierali</dt><dd>{num(votes)}</dd></div>
  <div><dt>na faktúrach, ktoré dostali Trnava a Bratislava v\u00a0roku\u00a0{year}</dt><dd>{total}</dd></div>
</dl>
</div>

{findings}
<section class="block" id="mesta"><div class="wrap">
<h2>Nájdite svoje mesto alebo kraj</h2>
{places(councils)}
<p class="note">Účasť je podiel hlasovaní, do ktorých sa v rokoch {term} zapojil bežný poslanec. Ide o medián, čiže polovica poslancov mala účasť vyššiu a polovica nižšiu. Chýbajú hlasovania, pri ktorých nemáme mená poslancov, napríklad tajné.</p>
</div></section>

<section class="block"><div class="wrap">
<h2>O projekte</h2>
<dl class="about">
  <div id="zdroje"><dt>Odkiaľ sú údaje</dt><dd>Hlasovania berieme zo záznamov, ktoré mestá a kraje zverejňujú na svojich stránkach. Údaje o výdavkoch sú z <a href="https://egov.trnava.sk/default.aspx?NavigationState=1100:0:">otvorených dát mesta Trnava</a>, z <a href="https://www.crz.gov.sk/">Centrálneho registra zmlúv</a> a z <a href="https://data.bratislava.sk/">Open Data Bratislava</a>. Údaje o bytoch a obyvateľoch sú najmä zo <a href="https://statdata.statistics.sk/">Štatistického úradu SR</a> a z otvorených dát miest. Rozpočty, dlhy a čísla mestských firiem pochádzajú z <a href="https://www.registeruz.sk/">Registra účtovných závierok</a> a z dokumentov miest. Dane, poplatky a ceny MHD sú zo všeobecne záväzných nariadení miest a z cenníkov dopravcov. Údaje o výdavkoch Bratislavy môžete použiť len nekomerčne, majú licenciu {NONCOMMERCIAL}. Ďalšie zdroje nájdete pri jednotlivých prehľadoch.</dd></div>
  <div><dt>Neoficiálny projekt</dt><dd>Samosprávu v dátach neprevádzkujú mestá ani kraje a nezodpovedajú za naše výpočty.</dd></div>
  <div><dt>Čo z čísel nevyčítate</dt><dd>Čísla neukazujú príčiny. Poslanec mohol chýbať pre chorobu a nový byt môže byť prázdny. V každom prehľade preto vysvetľujeme, ako údaje čítať.</dd></div>
  <div><dt>Súkromie</dt><dd>V prehľadoch výdavkov, rozpočtov a bytov neuvádzame mená súkromných osôb. Stránka nepoužíva cookies. Návštevnosť meriame nástrojom GoatCounter, ktorý jednotlivých ľudí nesleduje.</dd></div>
  <div><dt>Ako to počítame</dt><dd>Zdrojový kód všetkých prehľadov je verejný na <a href="https://github.com/samosprava-v-datach">GitHube</a>.</dd></div>
  <div><dt>Našli ste chybu?</dt><dd>Napíšte na <a href="mailto:{CONTACT}">{CONTACT}</a> a pridajte odkaz na stránku, na ktorej ste ju našli.</dd></div>
</dl>
</div></section>
</main>
<footer class="site-foot"><div class="wrap">
<b>Samospráva v dátach</b>
<nav class="foot-links" aria-label="Ďalšie stránky"><div><b>Témy</b><ul><li><a href="{VOTES}">Hlasovania v mestách a krajoch</a></li><li><a href="{BUDGETS}">Rozpočty a dlhy miest</a></li><li><a href="{COMPANIES}">Mestské podniky krajských miest</a></li><li><a href="{CITIES_HOUSING}">Byty a obyvatelia miest</a></li><li><a href="{TAXES}">Dane a poplatky miest</a></li></ul></div><div><b>Mestá a kraje</b><ul><li><a href="#mesta">Nájdite svoje mesto alebo kraj</a></li><li><a href="{CITIES_HOUSING}porovnanie/">Porovnanie krajských miest</a></li></ul></div></nav>
<p class="note">Neoficiálny projekt, ktorý neprevádzkujú mestá ani kraje. Čísla na tejto stránke sme načítali {day(date.today().isoformat())}.</p>
</div></footer>
</body>
</html>
"""
    (ROOT / "site" / "index.html").write_text(html, encoding="utf-8", newline="\n")
    print("site/index.html written")


if __name__ == "__main__":
    main()
