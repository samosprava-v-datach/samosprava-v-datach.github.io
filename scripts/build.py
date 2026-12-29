"""Write site/index.html from the data that the other sites publish.

Headlines are statements about the data. The build stops when one is no longer true,
and the last published page stays online.
"""

import json
import re
from datetime import date
from html import escape
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
HOME = "https://samosprava-v-datach.github.io/"
VOTES = f"{HOME}municipal-tracker/"
SPENDING = f"{HOME}trnava-crzp/"
SPENDING_BRATISLAVA = f"{HOME}bratislava-crzp/"
NONCOMMERCIAL = '<a href="https://creativecommons.org/licenses/by-nc/4.0/deed.sk">CC BY-NC 4.0</a>'
CITIES_HOUSING = f"{HOME}byvanie/"
BUDGETS = f"{HOME}rozpocty/"
BUDGET = f"{BUDGETS}trnava/"
BUDGET_BRATISLAVA = f"{BUDGETS}bratislava/"
FINANCE = "https://raw.githubusercontent.com/samosprava-v-datach/rozpocty/main/cities/{}/finance.json"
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


def finding(headline: str, chart: str, note: str, url: str, label: str) -> str:
    return f"""<article class="finding"><div class="wrap">
<h2>{headline}</h2>
{chart}
<div class="foot"><p class="note">{note}</p><a href="{url}">{label}</a></div>
</div></article>
"""


def columns(bars: list[tuple[str, float, bool]], label: str, show=num) -> str:
    """Bars of (label, value, incomplete year)."""
    top = max(value for _, value, _ in bars)
    items = "".join(
        f'<li{" class=part" if part else ""}><b>{show(value)}</b>'
        f'<i style="height:{value / top * 190:.0f}px"></i><span>{name}</span></li>'
        for name, value, part in bars
    )
    return f'<ol class="cols" role="img" aria-label="{escape(label)}">{items}</ol>'


def voting(trnava: dict) -> str:
    slug, term = trnava["slug"], trnava["summary"]["compare_term_id"]
    overview = fetch_json(f"{VOTES}assets/data/{slug}/terms/{term}/overview_full_abs0n.json")
    people = sorted(overview["councilors"], key=lambda c: c["participation_rate"])
    typical = trnava["summary"]["median_participation"] * 100
    stacks: dict[int, int] = {}
    dots = ""
    for person in people:
        rate = person["participation_rate"] * 100
        place = min(int(rate // 2) * 2 + 1, 99)
        level = stacks.get(place, 0)
        stacks[place] = level + 1
        title = escape(f"{person['councilor_name']}: {rate:.0f} %")
        dots += f'<i style="left:{place}%;bottom:{level * 1.5}em" title="{title}"></i>'
    axis = "".join(
        f'<span style="left:{x}%">{x}{" %" if x == 100 else ""}</span>' for x in range(0, 101, 20)
    )
    low, high = (round(p["participation_rate"] * 100) for p in (people[0], people[-1]))
    label = f"Účasť {len(people)} poslancov Trnavy od {low} do {high} %, medián je {typical:.0f} %"
    chart = (
        f'<div class="dots" role="img" aria-label="{label}">'
        f'<div class="pl" style="height:{max(stacks.values()) * 1.5 + 0.4:.1f}em">{dots}'
        f'<em style="left:{typical:.1f}%"></em></div><div class="ax">{axis}</div></div>'
    )
    return finding(
        f"Bežný trnavský poslanec sa zapojí do {typical:.0f} zo 100 hlasovaní",
        chart,
        f"Každý bod je jeden poslanec mestského zastupiteľstva v rokoch {term.replace('-', ' až ')}. Čiara označuje "
        "medián: polovica poslancov má účasť vyššiu, polovica nižšiu. Zdroj: záznamy o hlasovaní mesta Trnava.",
        VOTES,
        "Hlasovania v mestách a krajoch",
    )


def spending(url: str, city: str, accusative: str, source: str) -> tuple[str, str, str]:
    """The finding, the total and its period, as the spending site states them."""
    page = fetch(url)
    lead = re.search(r'<p class="lead">(.+?) mesto dostalo faktúry za <strong>(.+?)</strong>', page)
    pieces = [
        (name, int(euros), short)
        for name, euros, short in re.findall(
            r'title="([^"]+): (\d+) € zo 100 €".*?<span class="short">(.+?)</span>', page
        )
    ]
    require(bool(lead) and len(pieces) >= 6, f"the spending site of {city} has a different form")
    period, total = lead.groups()
    # A smaller piece has no room for its label.
    named = [piece for piece in pieces if piece[0] != "Nezaradené" and piece[1] >= 5][:6]
    require(max(pieces, key=lambda p: p[1])[0] != "Nezaradené", f"most invoices of {city} have no topic")
    rest = 100 - sum(euros for _, euros, _ in named)
    parts = "".join(
        f'<li style="flex:{euros}"><b>{euros}\u00a0€</b><span>{name if euros >= 10 else short}</span></li>'
        for name, euros, short in [*named, ("Ostatné", rest, "Ostatné")]
    )
    name, euros, _ = named[0]
    topic = AFTER_ZA.get(name, name[0].lower() + name[1:])
    html = finding(
        f"Z každých 100\u00a0€ na faktúrach pre {accusative} je {euros}\u00a0€ za {topic}",
        f'<ul class="eu">{parts}</ul>',
        f"Faktúry {period[0].lower() + period[1:]}, spolu {total}. Tému sme odhadli podľa predmetu faktúry. {source}",
        url,
        f"Výdavky mesta {city}",
    )
    return html, total, period


def trnava_budget(data: dict) -> str:
    years = data["individual"]
    last = years[-1]
    lowest = min(years, key=lambda y: y["bank_loans"])
    require(last["bank_loans"] > 3 * lowest["bank_loans"], "the bank loans of Trnava are no longer three times the lowest")
    return finding(
        f"Trnava dlhuje bankám viac ako trojnásobok sumy z roku {lowest['year']}",
        columns(
            [(f"{y['year'] % 100:02}", y["bank_loans"], False) for y in years],
            f"Bankové úvery mesta Trnava na konci roka v miliónoch eur, {years[0]['year']} až {last['year']}",
            show=millions,
        ),
        f"Bankové úvery mesta na konci roka v miliónoch eur. "
        f"Koncom roka {last['year']} pripadalo na jedného prihláseného obyvateľa {num(round(last['debt_per_capita']))}\u00a0€. "
        "Zdroj: Register účtovných závierok.",
        BUDGET,
        "Rozpočet a dlh Trnavy",
    )


def bratislava_budget(data: dict) -> str:
    years = data["individual"]
    first, last = years[0], years[-1]
    require(2 <= last["debt"] / first["debt"] < 3, "the debt of Bratislava is no longer twice the first year")
    return finding(
        f"Dlh Bratislavy sa od roku {first['year']} zdvojnásobil",
        columns(
            [(f"{y['year'] % 100:02}", y["debt"], False) for y in years],
            f"Dlh hlavného mesta na konci roka v miliónoch eur, {first['year']} až {last['year']}",
            show=lambda euros: f"{euros / 1e6:.0f}",
        ),
        f"Dlh hlavného mesta na konci roka v miliónoch eur, bez mestských častí a mestských firiem. "
        f"Koncom roka {last['year']} pripadalo na jedného prihláseného obyvateľa {num(round(last['debt_per_capita']))}\u00a0€. "
        "Zdroj: záverečné účty mesta a Register účtovných závierok.",
        BUDGET_BRATISLAVA,
        "Rozpočet a dlh Bratislavy",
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


def main() -> None:
    councils = [
        c for c in fetch_json(f"{VOTES}assets/data/jurisdictions.json")["jurisdictions"] if c["has_data"]
    ]
    terms = {c["summary"]["compare_term_id"] for c in councils}
    require(len(terms) == 1, f"councils are compared over different terms: {sorted(terms)}")
    term = terms.pop().replace("-", " až ")
    trnava = next(c for c in councils if c["slug"] == "trnava")
    people = sum(c["summary"]["compare_councilors"] for c in councils)
    votes = sum(c["summary"]["compare_votes"] for c in councils)

    money, total, period = spending(SPENDING, "Trnava", "Trnavu", "Zdroj: otvorené dáta mesta Trnava.")
    money_bratislava, _, _ = spending(
        SPENDING_BRATISLAVA, "Bratislava", "Bratislavu",
        "Príspevok mesta na prevádzku MHD medzi nimi takmer nie je. Zdroj údajov: Mesto Bratislava - "
        f'<a href="https://data.bratislava.sk/">https://data.bratislava.sk</a>, {NONCOMMERCIAL}, len na nekomerčné použitie.',
    )
    findings = (
        voting(trnava)
        + money
        + money_bratislava
        + trnava_budget(fetch_json(FINANCE.format("trnava")))
        + bratislava_budget(fetch_json(FINANCE.format("bratislava")))
        + housing({slug: fetch_json(HOUSING.format(slug.replace("-", "_"))) for slug in CAPITALS})
    )
    description = (
        "Ako hlasujú poslanci, na čo mestá míňajú, koľko dlhujú a koľko bytov v nich pribúda. "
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
<p class="lead">Z verejných záznamov zisťujeme, ako hlasujú poslanci, na čo mestá míňajú, koľko dlhujú a koľko bytov v nich pribúda. Pri každom grafe je odkaz na podrobné údaje, takže si čísla môžete overiť.</p>
<p class="lead"><a href="#mesta">Nájdite svoje mesto alebo kraj</a></p>
<dl class="figures">
  <div><dt>poslancov v {len(councils)} mestských a krajských zastupiteľstvách</dt><dd>{num(people)}</dd></div>
  <div><dt>hlasovaní v rokoch {term}</dt><dd>{num(votes)}</dd></div>
  <div><dt>na faktúrach, ktoré dostala Trnava {period[0].lower() + period[1:]}</dt><dd>{total}</dd></div>
</dl>
</div>

{findings}
<section class="block" id="mesta"><div class="wrap">
<h2>Nájdite svoje mesto alebo kraj</h2>
{places(councils)}
<p class="note">Účasť je podiel hlasovaní, do ktorých sa v rokoch {term} zapojil bežný poslanec. Ide o medián, čiže polovica poslancov mala účasť vyššiu a polovica nižšiu.</p>
</div></section>

<section class="block"><div class="wrap">
<h2>O projekte</h2>
<dl class="about">
  <div id="zdroje"><dt>Odkiaľ sú údaje</dt><dd>Hlasovania berieme zo záznamov, ktoré mestá a kraje zverejňujú na svojich stránkach. Údaje o výdavkoch sú z <a href="https://egov.trnava.sk/default.aspx?NavigationState=1100:0:">otvorených dát mesta Trnava</a>, z <a href="https://www.crz.gov.sk/">Centrálneho registra zmlúv</a> a z <a href="https://data.bratislava.sk/">Open Data Bratislava</a>. Údaje o bytoch a obyvateľoch sú najmä zo <a href="https://statdata.statistics.sk/">Štatistického úradu SR</a> a z otvorených dát miest. Rozpočty a dlhy pochádzajú z <a href="https://www.registeruz.sk/">Registra účtovných závierok</a> a z dokumentov miest. Údaje o výdavkoch Bratislavy môžete použiť len nekomerčne, majú licenciu {NONCOMMERCIAL}. Ďalšie zdroje nájdete pri jednotlivých prehľadoch.</dd></div>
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
<nav class="foot-links" aria-label="Ďalšie stránky"><div><b>Témy</b><ul><li><a href="{VOTES}">Hlasovania v mestách a krajoch</a></li><li><a href="{BUDGETS}">Rozpočty a dlhy miest</a></li><li><a href="{CITIES_HOUSING}">Byty a obyvatelia miest</a></li></ul></div><div><b>Mestá a kraje</b><ul><li><a href="#mesta">Nájdite svoje mesto alebo kraj</a></li><li><a href="{CITIES_HOUSING}porovnanie/">Porovnanie krajských miest</a></li></ul></div></nav>
<p class="note">Neoficiálny projekt, ktorý neprevádzkujú mestá ani kraje. Čísla na tejto stránke sme načítali {day(date.today().isoformat())}.</p>
</div></footer>
</body>
</html>
"""
    (ROOT / "site" / "index.html").write_text(html, encoding="utf-8", newline="\n")
    print("site/index.html written")


if __name__ == "__main__":
    main()
