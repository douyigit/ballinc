import pandas as pd
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
lgs = ['TSL', 'Ligue_1', 'La_Liga', 'EPL', 'Bundesliga', 'Serie_A']

for lg in lgs:
    path = os.path.join(BASE_DIR, 'data', 'raw', f'matches_{lg}_2025_2026.parquet')
    if not os.path.exists(path):
        print(f"--- {lg} ---")
        print("FILE NOT FOUND!")
        continue
    
    df = pd.read_parquet(path)
    print(f"--- {lg} ---")
    print(f"Columns: {df.columns.tolist()}")
    print(f"Total Rows: {len(df)}")
    print(f"isResult counts:\n{df['isResult'].value_counts()}")
    if 'round' in df.columns:
        print(f"Unique Rounds (first 5): {sorted(df['round'].unique())[:5]}")
        future_rounds = df[df['isResult'] == False]['round'].unique()
        print(f"Future match round numbers (first 5): {sorted(future_rounds)[:5]}")
    else:
        print("No round column!")
    
    print(f"First 2 rows:\n{df.head(2).to_dict()}\n")
