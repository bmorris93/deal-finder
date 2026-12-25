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

## Houses for sale
- Upload a CSV export of active Arlington listings on the page. It needs an address column. It stays in your browser.
- Or add a `RENTCAST_API_KEY` Actions secret to pull listings weekly. Check that RentCast's terms allow your use.

## Unpaid taxes
Add rows to `delinquent.csv` from the county notices. Leave `account` empty to match by address.
Arlington's list is a PDF on its [delinquent tax page](https://www.arlingtonva.us/Government/Programs/Taxes/Delinquent-Tax-Account-Lists), which refuses automated downloads, so it is not loaded yet.

## Limits
Alexandria has no assessed values, year built or sales (its assessment site disallows automated access).
Vacant houses cannot be detected from county data: mark them after a drive-by.
Not included: code violations, direct MLS access.
