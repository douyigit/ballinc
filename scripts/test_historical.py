import pandas as pd
import numpy as np
import pickle
import os
import json
from datetime import datetime, timedelta

# Get project root directory relative to this script
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def get_rolling_stats_at_date(df, date, window=5, venue_specific=None):
    """
    Calculates rolling stats using only data available BEFORE 'date'.
    """
    # 1. Strict time filter to avoid data leakage
    df_past = df[df['datetime'] < date].copy()
    
    if df_past.empty: return {}
    
    # 2. Filter played matches in the past
    df_past = df_past[df_past['isResult'] == True].copy()
    
    home_perf = df_past[['datetime', 'home_team', 'home_goals', 'away_goals', 'home_xG', 'away_xG']].copy()
    home_perf.columns = ['datetime', 'team', 'goals_for', 'goals_against', 'xG_for', 'xG_against']
    home_perf['was_home'] = 1
    
    away_perf = df_past[['datetime', 'away_team', 'away_goals', 'home_goals', 'away_xG', 'home_xG']].copy()
    away_perf.columns = ['datetime', 'team', 'goals_for', 'goals_against', 'xG_for', 'xG_against']
    away_perf['was_home'] = 0
    
    team_perf = pd.concat([home_perf, away_perf], ignore_index=True)
    team_perf = team_perf.sort_values(['team', 'datetime'])
    
    # Points calculation
    def get_points(row):
        if row['goals_for'] > row['goals_against']: return 3
        if row['goals_for'] == row['goals_against']: return 1
        return 0
    team_perf['points'] = team_perf.apply(get_points, axis=1)
    
    # Filter venue
    if venue_specific == 'home':
        team_perf = team_perf[team_perf['was_home'] == 1]
    elif venue_specific == 'away':
        team_perf = team_perf[team_perf['was_home'] == 0]
        
    stats = {}
    rolling_cols = ['goals_for', 'goals_against', 'xG_for', 'xG_against', 'points']
    for team, group in team_perf.groupby('team'):
        team_data = {}
        for col in rolling_cols:
            team_data[f'rolling_{col}_{window}'] = group[col].tail(window).mean()
        stats[team] = team_data
    return stats

def main():
    test_date_str = '2026-03-16'
    league_code = 'EPL' # Change to 'TSL' for Turkish league
    test_date = datetime.strptime(test_date_str, '%Y-%m-%d')
    
    # 1. Load trained model and artifacts
    model_dir = os.path.join(BASE_DIR, 'models')
    model_path = os.path.join(model_dir, 'football_model.pkl')
    map_path = os.path.join(model_dir, 'team_mapping.json')
    
    with open(model_path, 'rb') as f:
        model = pickle.load(f)
    with open(map_path, 'r') as f:
        team_to_id = json.load(f)
        
    # 2. Load League Data
    raw_file = os.path.join(BASE_DIR, 'data', 'raw', f'matches_{league_code}_2025_2026.parquet')
    if not os.path.exists(raw_file):
        print(f"Error: {raw_file} not found.")
        return
        
    df = pd.read_parquet(raw_file)
    df['datetime'] = pd.to_datetime(df['datetime'])
    
    # Fill NaN xG (Mostly for TSL)
    df['home_xG'] = pd.to_numeric(df['home_xG'], errors='coerce').fillna(1.3)
    df['away_xG'] = pd.to_numeric(df['away_xG'], errors='coerce').fillna(1.1)
    
    # 3. Find matches on test date
    matches_on_date = df[df['datetime'].dt.strftime('%Y-%m-%d') == test_date_str].copy()
    
    if matches_on_date.empty:
        print(f"No {league_code} matches found on {test_date_str}")
        return
        
    print(f"--- Historical Test: {league_code} Matches on {test_date_str} ---")
    
    results = []
    for idx, row in matches_on_date.iterrows():
        h, a = row['home_team'], row['away_team']
        # Rolling stats calculated strictly BEFORE this match datetime
        m_dt = row['datetime']
        stat_gen = get_rolling_stats_at_date(df, m_dt)
        stat_home = get_rolling_stats_at_date(df, m_dt, venue_specific='home')
        stat_away = get_rolling_stats_at_date(df, m_dt, venue_specific='away')
        h_id = team_to_id.get(h)
        a_id = team_to_id.get(a)
        
        if all([stat_gen.get(h), stat_home.get(h), stat_gen.get(a), stat_away.get(a), h_id is not None, a_id is not None]):
            s_h_g, s_h_h = stat_gen[h], stat_home[h]
            s_a_g, s_a_a = stat_gen[a], stat_away[a]
            
            input_data = [
                h_id, a_id,
                s_h_g['rolling_goals_for_5'], s_h_g['rolling_goals_against_5'], s_h_g['rolling_xG_for_5'], s_h_g['rolling_xG_against_5'], s_h_g['rolling_points_5'],
                s_h_h['rolling_goals_for_5'], s_h_h['rolling_goals_against_5'], s_h_h['rolling_xG_for_5'], s_h_h['rolling_xG_against_5'], s_h_h['rolling_points_5'],
                s_a_g['rolling_goals_for_5'], s_a_g['rolling_goals_against_5'], s_a_g['rolling_xG_for_5'], s_a_g['rolling_xG_against_5'], s_a_g['rolling_points_5'],
                s_a_a['rolling_goals_for_5'], s_a_a['rolling_goals_against_5'], s_a_a['rolling_xG_for_5'], s_a_a['rolling_xG_against_5'], s_a_a['rolling_points_5']
            ]
            
            proba = model.predict_proba([input_data])[0]
            
            # Real Result
            real_score = f"{row['home_goals']} - {row['away_goals']}"
            if row['home_goals'] > row['away_goals']: outcome = "Home Win (1)"
            elif row['home_goals'] < row['away_goals']: outcome = "Away Win (2)"
            else: outcome = "Draw (X)"
            
            results.append({
                'Home': h, 'Away': a,
                'Prediction (1-X-2)': f"{round(proba[0]*100,1)}% - {round(proba[1]*100,1)}% - {round(proba[2]*100,1)}%",
                'Real Score': real_score,
                'Outcome': outcome
            })
            
    if results:
        res_df = pd.DataFrame(results)
        print(res_df.to_string(index=False))
    else:
        print("Could not generate predictions for these matches.")

if __name__ == "__main__":
    main()
