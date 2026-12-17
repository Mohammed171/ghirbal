# Ghirbal (غِرْبال)

**Environment news from Egypt and Africa, collected from open sources and classified by topic, country and date.**

A working tool for environmental journalism and research: it reads public RSS feeds
every three hours, keeps every story in an archive inside the repository, classifies
each one by topic and country, and serves a single page you can filter and search.
No server, no database, no API keys.

- App: <https://mohammed171.github.io/ghirbal/>
- Raw archive: [`data/`](data/) — one JSON file per month.

## How it works

1. **Collect** — `scripts/collect.py` reads 48 feeds listed in `sources.json`:
   Egyptian, Arab and African outlets; environment desks (Carbon Brief, Mongabay,
   Dialogue Earth, Guardian Environment, BBC Science & Environment, AllAfrica
   Environment); institutions (IPCC, Copernicus, UN News); organisations from the
   food-sovereignty sector (La Via Campesina, AFSA); and Google News searches that
   cover the Egyptian press which blocks direct feeds.
2. **Classify** — every item gets topics (climate, water, agriculture and
   agroecology, pollution, biodiversity, energy, policy and law), the countries it
   concerns (Egypt plus 50 African countries), the region, and its language.
   Classification is keyword-based and bilingual, so it is transparent and easy to
   change; it is not a machine-learning model.
3. **Keep** — each item is stored once in `data/items/YYYY-MM.json` under a stable
   key (cleaned link + title), so it never duplicates and never vanishes when a
   feed rolls over.
4. **Publish** — a GitHub Action runs the collection every three hours and commits
   what is new; GitHub Pages serves the page over those same JSON files.

## The page

- A dated feed, newest first.
- Filter by topic (several at once), country, and period (7 days / 30 days /
  everything collected).
- Search across headlines and summaries.
- A **Sources** tab showing each source's status in the last run, how many items it
  read and how many were kept, with the error message when it fails, so a dead feed
  cannot disappear quietly.
- Arabic RTL by default with an EN toggle; each headline and summary sets its own
  text direction.

## Run it locally

```bash
python3 scripts/collect.py          # collect, classify, write data/
python3 scripts/collect.py --only carbon-brief --verbose
python3 -m unittest discover -s tests
python3 -m http.server 8000         # then open http://localhost:8000
```

Standard library only.

## Add a source

Add a line to `sources.json`:

```json
{"id": "my-source", "name": "Source name", "url": "https://example.org/feed",
 "site": "https://example.org", "lang": "en", "country": "EG", "desk": false}
```

`desk: true` means the whole feed is about the environment, so every item is kept;
`desk: false` means an item is kept only when it carries a clear environment signal
from the vocabulary. The scheduled run picks up the new source automatically.

## What does not work

- **Outlets that block collection** (HTTP 403 from a firewall): Al-Ahram and Ahram
  Online, Ahram Gate, Al-Shorouk, Youm7, Al-Masry Al-Youm, Masrawy, Amwal Al Ghad,
  Egypt Today, Climate Home News, Daily Maverick, Mail & Guardian, TheCable, Addis
  Standard, Nation Africa, The East African, Daily Monitor, Morocco World News, the
  African Development Bank. Their Egyptian coverage arrives through Google News
  searches instead.
- **Google News items** show the outlet's own name, but their link goes through
  Google News (it opens the article in a browser). The archive also stores the
  outlet name and domain.
- **Keyword classification** can miss an environment story phrased unusually, or
  file one under two topics. That is deliberate: the vocabulary is in
  `scripts/collect.py` where it can be reviewed and edited, rather than inside a
  black box.
- **Retention**: items older than 120 days are not added on collection (so old
  Google News results do not flood the archive), but anything once collected stays.

## Licence

MIT — see [LICENSE](LICENSE).
