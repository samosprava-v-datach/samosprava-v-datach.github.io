# Samospráva v dátach

Home page of the organization: <https://samosprava-v-datach.github.io/>.
It shows one finding from every site, and every city and region with links to what
the sites have about it.

You need Python 3.11 or newer and no packages.

```bash
python scripts/build.py           # read the live sites, write site/index.html
python -m http.server -d site
```

A push to `main` builds and publishes the page. It is also rebuilt every Monday, so it
takes over new numbers from the other sites. `site/index.html` is not in git.

The headlines are statements about the data. `build.py` stops when one is no longer
true or a site changed its form, and the last published page stays online. Then change
the headline or the reading of the data in `scripts/build.py`.

All councils are shown for the same term. After an election the page keeps the previous term
until every council has five sessions with votes in the new one, while the votes site moves
each council on its own.

GitHub turns the weekly build off after 60 days without a commit in this repository.
Turn it on again in the Actions tab.

## Add a site

Write a function that returns `finding(headline, chart, note, url, label)` and add it to
`main()`. Add a new topic to the footer, and a site about one city to `SPENDING_SITES`. A city with pages
about its budget and flats belongs to `CAPITALS`. The footer never lists cities.

## Design

`site/samosprava.css`, `site/theme.js`, `site/report.js`, `site/logo/` and the fonts are copies from the
shared `design` repository. Change them there and copy them here. `site/style.css` has
only what this page adds.
