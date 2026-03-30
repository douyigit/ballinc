from ScraperFC import Sofascore
import json

scraper = Sofascore()
tournament_id = 52
season_id = 77805
url = f"https://www.sofascore.com/api/v1/unique-tournament/{tournament_id}/season/{season_id}/events/next/0"

print(f"Testing URL: {url}")
r = scraper.session.get(url)
print(f"Status: {r.status_code}")
if r.status_code == 200:
    data = r.json()
    events = data.get("events", [])
    print(f"Found {len(events)} events.")
    for e in events[:5]:
        print(f"  {e['homeTeam']['name']} - {e['awayTeam']['name']} at {e['startTimestamp']}")
else:
    print(r.text[:500])
