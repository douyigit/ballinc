import pandas as pd
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
lgs = ['EPL', 'TSL', 'La_Liga', 'Serie_A', 'Bundesliga', 'Ligue_1']

print("--- FINAL DATA INVESTIGATION ---")
for lg in lgs:
    path = os.path.join(BASE_DIR, 'data', 'raw', f'matches_{lg}_2025_2026.parquet')
    if not os.path.exists(path):
        print(f"{lg}: MISSING FILE")
        continue
    
    df = pd.read_parquet(path)
    unplayed = df[df['isResult'] == False]
    print(f"[{lg}] Total: {len(df)}, Upcoming: {len(unplayed)}")
    if len(unplayed) > 0:
        # Check first 2 upcoming matches
        for i in range(min(2, len(unplayed))):
            m = unplayed.iloc[i]
            print(f"  Match {i}: {m['home_team']} vs {m['away_team']} @ {m['datetime']} UTC")
    print("-" * 30)
