import pandas as pd
import os
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
lgs = ['La_Liga', 'TSL', 'EPL', 'Serie_A', 'Bundesliga', 'Ligue_1']

for lg in lgs:
    path = os.path.join(BASE_DIR, 'data', 'raw', f'matches_{lg}_2025_2026.parquet')
    print(f"--- {lg} ---")
    if not os.path.exists(path):
        print("FILE NOT FOUND!")
        continue
    
    df = pd.read_parquet(path)
    if len(df) > 0:
        print(f"Columns: {df.columns.tolist()}")
        if 'isResult' in df.columns:
            unplayed = df[df['isResult'] == False]
            played = df[df['isResult'] == True]
            print(f"Played: {len(played)}, Unplayed: {len(unplayed)}")
            if len(unplayed) > 0:
                print(f"First unplayed: {unplayed.iloc[0]['datetime']} (UTC) - {unplayed.iloc[0]['home_team']} vs {unplayed.iloc[0]['away_team']}")
            if len(played) > 0:
                print(f"Last played: {played.iloc[-1]['datetime']} (UTC) - {played.iloc[-1]['home_team']} vs {played.iloc[-1]['away_team']}")
    else:
        print("No isResult column!")
    
    print("\n")
