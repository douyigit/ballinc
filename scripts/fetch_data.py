import requests
import json
import pandas as pd
import os
import ScraperFC as sfc
import time

from utils import normalize_team_name

# Get project root directory relative to this script
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def fetch_sofascore_events_selenium(tournament_id, season_id, period='next'):
    """
    Fetches matches from SofaScore API using Selenium.
    period: 'next' for upcoming, 'last' for past.
    """
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    import json
    import time

    print(f"Fetching {period} SofaScore events for Tournament {tournament_id} Season {season_id} via Selenium...")
    options = Options()
    options.add_argument("--headless")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

    all_events = []
    # Fetch multiple pages (0, 1, 2) to get enough matches
    for page in range(3):
        url = f"https://www.sofascore.com/api/v1/unique-tournament/{tournament_id}/season/{season_id}/events/{period}/{page}"
        driver = None
        try:
            driver = webdriver.Chrome(options=options)
            driver.get(url)
            time.sleep(4) 
            pre = driver.find_element("tag name", "pre").text
            data = json.loads(pre)
            events = data.get("events", [])
            if not events: break
            all_events.extend(events)
            print(f"Page {page}: Found {len(events)} events.")
        except Exception as e:
            print(f"Selenium fetch failed on page {page}: {e}")
            break
        finally:
            if driver: driver.quit()
            
    return pd.DataFrame(all_events) if all_events else None

def process_sofascore_df(df):
    """Normalize SofaScore data and ensure no nested dicts remain for Parquet."""
    if df is None or df.empty: return df
    
    # Flatten home and away teams
    df['home_team'] = df['homeTeam'].apply(lambda x: normalize_team_name(x.get('name')) if isinstance(x, dict) else None)
    df['away_team'] = df['awayTeam'].apply(lambda x: normalize_team_name(x.get('name')) if isinstance(x, dict) else None)
    
    # Goals - convert to numeric
    def get_score(val):
        if isinstance(val, dict):
            display = val.get('display')
            return int(display) if display is not None and str(display).isdigit() else None
        return None
        
    df['home_goals'] = df['homeScore'].apply(get_score)
    df['away_goals'] = df['awayScore'].apply(get_score)
    
    # Round Info
    if 'roundInfo' in df.columns:
        df['round'] = df['roundInfo'].apply(lambda x: x.get('round') if isinstance(x, dict) else None)
    
    # Datetime (timestamp in seconds)
    if 'startTimestamp' in df.columns:
        df['datetime'] = pd.to_datetime(df['startTimestamp'], unit='s')
        
    df['isResult'] = df['status'].apply(lambda x: x.get('type') == 'finished' if isinstance(x, dict) else False)
    
    # KEEP CLEAN COLUMNS
    keep_cols = ['datetime', 'home_team', 'away_team', 'home_goals', 'away_goals', 'isResult', 'id', 'round']
    available_cols = [c for c in keep_cols if c in df.columns]
    df = df[available_cols].copy()
    
    return df

def fetch_understat_league(league_slug, year):
    """
    Fetches league data directly from Understat's AJAX endpoint.
    """
    url = f"https://understat.com/getLeagueData/{league_slug}/{year}"
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'X-Requested-With': 'XMLHttpRequest'
    }
    
    print(f"Requesting {url}...")
    response = requests.get(url, headers=headers)
    
    if response.status_code == 200:
        data = response.json()
        # The response can be a dict or a list
        if isinstance(data, list):
            return pd.DataFrame(data)
        if isinstance(data, dict):
            if 'dates' in data: return pd.DataFrame(data['dates'])
            if 'datesData' in data: return pd.DataFrame(data['datesData'])
        return None
    else:
        print(f"Failed to fetch data: Status {response.status_code}")
        return None

def process_understat_df(df):
    """Flatten nested columns and normalize team names."""
    if df is None or df.empty:
        return df
        
    if 'h' in df.columns:
        df['home_team'] = df['h'].apply(lambda x: normalize_team_name(x['title']) if isinstance(x, dict) else None)
    if 'a' in df.columns:
        df['away_team'] = df['a'].apply(lambda x: normalize_team_name(x['title']) if isinstance(x, dict) else None)
        
    if 'goals' in df.columns:
        df['home_goals'] = df['goals'].apply(lambda x: x['h'] if isinstance(x, dict) else None)
        df['away_goals'] = df['goals'].apply(lambda x: x['a'] if isinstance(x, dict) else None)
        
    if 'xG' in df.columns:
        df['home_xG'] = df['xG'].apply(lambda x: x['h'] if isinstance(x, dict) else None)
        df['away_xG'] = df['xG'].apply(lambda x: x['a'] if isinstance(x, dict) else None)
    
    # Rename 'round' if it's named 'week' or similar
    if 'round' not in df.columns and 'week' in df.columns:
        df = df.rename(columns={'week': 'round'})
        
    cols_to_drop = ['h', 'a', 'goals', 'xG']
    df = df.drop(columns=[c for c in cols_to_drop if c in df.columns])
    return df

def main():
    raw_data_dir = os.path.join(BASE_DIR, 'data', 'raw')
    os.makedirs(raw_data_dir, exist_ok=True)
    
    # Tournament Mapping for SofaScore Fixtures (2025/2026)
    SOFASCORE_TOURNAMENTS = {
        'EPL': (17, 76986, 'English Premier League'),
        'Serie_A': (23, 76457, 'Italy Serie A'),
        'Bundesliga': (35, 77333, 'Germany Bundesliga'),
        'Ligue_1': (34, 77356, 'France Ligue 1'),
        'TSL': (52, 77805, 'Turkiye Super Lig')
    }

    # 1. Understat Data (Historical + Current xG)
    understat_leagues = {
        'EPL': 'EPL',
        'Serie_A': 'Serie_A',
        'Bundesliga': 'Bundesliga',
        'Ligue_1': 'Ligue_1'
    }
    understat_seasons = {'2023': '2023_2024', '2024': '2024_2025', '2025': '2025_2026'}
    
    for league_key, league_file_prefix in understat_leagues.items():
        for year_slug, season_name in understat_seasons.items():
            print(f"Processing Understat data for {league_key} {year_slug}...")
            df = fetch_understat_league(league_key, year_slug)
            if df is not None:
                df = process_understat_df(df)
                if 'datetime' in df.columns:
                    df['datetime'] = pd.to_datetime(df['datetime'])
                
                # Fetch accurate fixtures from SofaScore if it matches league_file_prefix and 25/26
                # ITEM 1: Bypass SofaScore for La Liga as requested
                if year_slug == '2025' and league_file_prefix in SOFASCORE_TOURNAMENTS and league_file_prefix != 'La_Liga':
                    tid, sid, ss_name = SOFASCORE_TOURNAMENTS[league_file_prefix]
                    print(f"Syncing all 25/26 events for {league_file_prefix} from SofaScore...")
                    df_ss_next = fetch_sofascore_events_selenium(tid, sid, 'next')
                    df_ss_last = fetch_sofascore_events_selenium(tid, sid, 'last')
                    
                    df_ss = pd.concat([d for d in [df_ss_next, df_ss_last] if d is not None], ignore_index=True)
                    
                    if not df_ss.empty:
                        df_ss = process_sofascore_df(df_ss)
                        
                        # --- LEAGUE INTEGRITY FILTER ---
                        # Only keep matches where at least one team exists in the Understat history for this league
                        known_teams = set(df['home_team'].unique()) | set(df['away_team'].unique())
                        initial_count = len(df_ss)
                        df_ss = df_ss[df_ss['home_team'].isin(known_teams) | df_ss['away_team'].isin(known_teams)]
                        filtered_count = len(df_ss)
                        if initial_count != filtered_count:
                            print(f"Filtered out {initial_count - filtered_count} irrelevant matches from SofaScore stream for {league_file_prefix}.")
                        
                        if 'datetime' in df_ss.columns:
                            df_ss['datetime'] = pd.to_datetime(df_ss['datetime'])
                        
                        # Use Understat for results (quality xG), but SofaScore for Fixture Times & Rounds
                        df['isResult'] = df['isResult'].astype(str).str.lower() == 'true'
                        past = df[df['isResult'] == True].copy()
                        
                        # Align columns for concat
                        for d in [past, df_ss]:
                            if 'id' in d.columns: d['id'] = d['id'].astype(str)
                        
                        # Merge: Keep Understat's past (with xG) and SofaScore's full fixture
                        df = pd.concat([past, df_ss], ignore_index=True)
                        # Remove duplicates, prioritized completed games
                        df = df.sort_values('isResult', ascending=False)
                        df = df.drop_duplicates(subset=['home_team', 'away_team'], keep='first')
                else:
                    # If we skip SofaScore (Item 1 for La Liga), we still need to ensure isResult is bool
                    if 'isResult' in df.columns:
                        df['isResult'] = df['isResult'].astype(str).str.lower() == 'true'
                
                # Final Clean and Type Safety
                numeric_cols = ['home_goals', 'away_goals', 'home_xG', 'away_xG']
                for col in numeric_cols:
                    if col in df.columns:
                        df[col] = pd.to_numeric(df[col], errors='coerce').astype(float)
                    else:
                        df[col] = float('nan')
                
                if 'id' in df.columns: df['id'] = df['id'].astype(str)
                if 'isResult' in df.columns: df['isResult'] = df['isResult'].astype(bool)
                
                filename = os.path.join(raw_data_dir, f"matches_{league_file_prefix}_{season_name}.parquet")
                df.to_parquet(filename, index=False)
                print(f"Saved {len(df)} matches to {filename}")
            time.sleep(1)

    # 2. TSL Specialized Handle (Since it's ONLY from SofaScore)
    sofascore_seasons = {'23/24': '2023_2024', '24/25': '2024_2025', '25/26': '2025_2026'}
    scraper = sfc.Sofascore()
    tid, sid, ss_name = SOFASCORE_TOURNAMENTS['TSL']

    for year_slug, season_name in sofascore_seasons.items():
        print(f"Processing TSL {year_slug}...")
        df_hist = None
        if year_slug != '25/26':
            try:
                matches_hist = scraper.get_match_dicts(year=year_slug, league='Turkiye Super Lig')
                df_hist = pd.DataFrame(matches_hist) if matches_hist else None
            except: df_hist = None
            
        df_ss_all = None
        if year_slug == '25/26':
            df_ss_next = fetch_sofascore_events_selenium(tid, sid, 'next')
            df_ss_last = fetch_sofascore_events_selenium(tid, sid, 'last')
            df_ss_all = pd.concat([d for d in [df_ss_next, df_ss_last] if d is not None], ignore_index=True)
            
        if df_hist is not None or (df_ss_all is not None and not df_ss_all.empty):
            processed_hist = process_sofascore_df(df_hist)
            processed_all = process_sofascore_df(df_ss_all)
            df_list = [d for d in [processed_hist, processed_all] if d is not None and not d.empty]
            if df_list:
                df = pd.concat(df_list, ignore_index=True)
                df = df.sort_values('isResult', ascending=False)
                df = df.drop_duplicates(subset=['home_team', 'away_team'], keep='first')
                
                # For 25/26, ensure we don't have old matches
                if season_name == '2025_2026':
                    df = df[df['datetime'] > '2025-06-01']
                    
                if 'home_xG' not in df.columns: df['home_xG'] = 1.3
                if 'away_xG' not in df.columns: df['away_xG'] = 1.1
                filename = os.path.join(raw_data_dir, f"matches_TSL_{season_name}.parquet")
                df.to_parquet(filename, index=False)
                print(f"Saved {len(df)} matches to {filename}")
        time.sleep(2)

if __name__ == "__main__":
    main()
