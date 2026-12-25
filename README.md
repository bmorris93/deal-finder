# Deal finder

Ranks houses in Alexandria and Arlington, VA that may suit a full renovation, from county open data.

## Website
GitHub Actions refreshes the data weekly and publishes to GitHub Pages. The data is encrypted; the page asks for a password.
1. Settings > Pages > Source: **GitHub Actions**
2. Settings > Secrets and variables > Actions > new secret `SITE_PASSWORD` (14+ characters)
3. Actions > Refresh and publish > Run workflow

Status and notes are saved only in your own browser.
GitHub pauses scheduled workflows in public repositories after 60 days without repository activity.

## Run locally
`python3 fetch.py && python3 score.py`, then open `app.html`. It is not encrypted: keep it private.

## Scoring
One point per signal, no weights: land 75%+ of assessed value, built before 1950, building assessment cut 15%+, held 15+ years
(or no priced sale), passed by will or survivorship, foreclosure/bank/short sale, owner mails elsewhere, owner out of area,
no permit in 15+ years, unpaid taxes. A permit or sale in the last 3 years shows as a warning and does not change the score.

Neighborhoods are Arlington civic associations and Alexandria small area plans.
Alexandria has no assessments or sales history, so it scores lower than Arlington; year built comes from the listing when listed.

## Comparable sales
Up to six sales from the last year, of the same kind of home: same street, then same subdivision, then within 1/4 and 1/2 mile.
Arlington's come from county records, Alexandria's from RentCast. "Below comps" means the asking price is under their median
(at least three sales). It does not adjust for size or condition. Price per square foot is shown where living area is known;
for Arlington that comes from RentCast sale records, refreshed monthly. Comps are shown for listed, estate and unpaid-tax homes.

## Design
`template.html` uses Tailwind. `styles.css` is the compiled output; after changing classes, rebuild it:
`npx @tailwindcss/cli -i tailwind.css -o styles.css --minify` (needs `npm i tailwindcss @tailwindcss/cli`).

## Houses for sale
- Or add a `RENTCAST_API_KEY` Actions secret to pull listings weekly. Check that RentCast's terms allow your use.

## Unpaid taxes
Add rows to `delinquent.csv` from the county notices. Leave `account` empty to match by address.
Arlington's list is a PDF on its [delinquent tax page](https://www.arlingtonva.us/Government/Programs/Taxes/Delinquent-Tax-Account-Lists), which refuses automated downloads, so it is not loaded yet.

## Limits
Alexandria has no assessed values, year built or sales (its assessment site disallows automated access).
Vacant houses cannot be detected from county data: mark them after a drive-by.
Not included: code violations, direct MLS access.
