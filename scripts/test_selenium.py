from selenium import webdriver
from selenium.webdriver.chrome.options import Options
import json
import time

options = Options()
options.add_argument("--headless")
options.add_argument("--disable-gpu")
options.add_argument("--no-sandbox")
options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

url = "https://www.sofascore.com/api/v1/unique-tournament/52/season/77805/events/next/0"
print(f"Testing Selenium with URL: {url}")

try:
    driver = webdriver.Chrome(options=options)
    driver.get(url)
    time.sleep(5)  # Wait for cloudflare or any blocks
    pre = driver.find_element("tag name", "pre").text
    data = json.loads(pre)
    events = data.get("events", [])
    print(f"Found {len(events)} events via Selenium.")
    for e in events[:5]:
        print(f"  {e['homeTeam']['name']} - {e['awayTeam']['name']}")
    driver.quit()
except Exception as e:
    print(f"Selenium failed: {e}")
