import pandas as pd
import numpy as np
import pickle
import os
import json
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def load_models():
    """Load all three trained models and metadata."""
    model_dir = os.path.join(BASE_DIR, 'models')
    acc_path = os.path.join(model_dir, 'accuracy.json')
    map_path = os.path.join(model_dir, 'team_mapping.json')

    if not os.path.exists(acc_path):
        raise FileNotFoundError("Model data not found. Run train_model.py first.")

    with open(acc_path, 'r') as f: accuracies = json.load(f)
    with open(map_path, 'r') as f: team_to_id = json.load(f)

    models = {}
    for mod in ['result', 'over25', 'btts']:
        path = os.path.join(model_dir, f'football_model_{mod}.pkl')
        if os.path.exists(path):
            with open(path, 'rb') as f:
                models[mod] = pickle.load(f)
    return models, accuracies, team_to_id


def get_rolling_stats(df, window=5, venue_specific=None):
    """Calculates latest rolling stats for all teams."""
    if 'isResult' in df.columns:
        df = df[df['isResult'] == True].copy()
    else:
        df = df[df['home_goals'].notna()].copy()

    home_perf = df[['datetime', 'home_team', 'home_goals', 'away_goals', 'home_xG', 'away_xG']].copy()
    home_perf.columns = ['datetime', 'team', 'goals_for', 'goals_against', 'xG_for', 'xG_against']
    home_perf['was_home'] = 1

    away_perf = df[['datetime', 'away_team', 'away_goals', 'home_goals', 'away_xG', 'home_xG']].copy()
    away_perf.columns = ['datetime', 'team', 'goals_for', 'goals_against', 'xG_for', 'xG_against']
    away_perf['was_home'] = 0

    team_perf = pd.concat([home_perf, away_perf], ignore_index=True)
    team_perf['datetime'] = pd.to_datetime(team_perf['datetime'])
    team_perf = team_perf.sort_values(['team', 'datetime'])

    def get_points(row):
        if row['goals_for'] > row['goals_against']: return 3
        if row['goals_for'] == row['goals_against']: return 1
        return 0
    team_perf['points'] = team_perf.apply(get_points, axis=1)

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


def build_input(h, a, stat_gen, stat_home, stat_away, team_to_id):
    """Build the feature vector for a given matchup."""
    s_h_g = stat_gen.get(h); s_h_h = stat_home.get(h)
    s_a_g = stat_gen.get(a); s_a_a = stat_away.get(a)
    h_id = team_to_id.get(h); a_id = team_to_id.get(a)
    if not all([s_h_g, s_h_h, s_a_g, s_a_a, h_id is not None, a_id is not None]):
        return None
    return [
        h_id, a_id,
        s_h_g['rolling_goals_for_5'], s_h_g['rolling_goals_against_5'], s_h_g['rolling_xG_for_5'], s_h_g['rolling_xG_against_5'], s_h_g['rolling_points_5'],
        s_h_h['rolling_goals_for_5'], s_h_h['rolling_goals_against_5'], s_h_h['rolling_xG_for_5'], s_h_h['rolling_xG_against_5'], s_h_h['rolling_points_5'],
        s_a_g['rolling_goals_for_5'], s_a_g['rolling_goals_against_5'], s_a_g['rolling_xG_for_5'], s_a_g['rolling_xG_against_5'], s_a_g['rolling_points_5'],
        s_a_a['rolling_goals_for_5'], s_a_a['rolling_goals_against_5'], s_a_a['rolling_xG_for_5'], s_a_a['rolling_xG_against_5'], s_a_a['rolling_points_5']
    ]


def get_predictions(league_code='EPL', max_matches=10):
    """
    Returns a list of prediction dicts for upcoming matches.
    league_code: 'EPL' or 'TSL'
    """
    models, accuracies, team_to_id = load_models()

    raw_file = os.path.join(BASE_DIR, 'data', 'raw', f'matches_{league_code}_2025_2026.parquet')
    if not os.path.exists(raw_file):
        return None, accuracies, f"Data file not found: {raw_file}"

    df = pd.read_parquet(raw_file)
    df['datetime'] = pd.to_datetime(df['datetime'])
    df['home_xG'] = pd.to_numeric(df['home_xG'], errors='coerce').fillna(1.3)
    df['away_xG'] = pd.to_numeric(df['away_xG'], errors='coerce').fillna(1.1)

    stat_gen = get_rolling_stats(df)
    stat_home = get_rolling_stats(df, venue_specific='home')
    stat_away = get_rolling_stats(df, venue_specific='away')

    now = datetime.now()
    upcoming = df[(df['datetime'] > now) & (df['isResult'] == False)].sort_values('datetime').head(max_matches)

    results = []
    for _, row in upcoming.iterrows():
        h, a = row['home_team'], row['away_team']
        inp = build_input(h, a, stat_gen, stat_home, stat_away, team_to_id)
        if inp is None:
            continue
        res_p = models['result'].predict_proba([inp])[0]
        ou_p  = models['over25'].predict_proba([inp])[0]
        bt_p  = models['btts'].predict_proba([inp])[0]
        results.append({
            'date': row['datetime'].strftime('%d/%m %H:%M'),
            'home': h, 'away': a,
            'res': (int(res_p[0]*100), int(res_p[1]*100), int(res_p[2]*100)),
            'ou':  (int(ou_p[0]*100), int(ou_p[1]*100)),
            'btts':(int(bt_p[1]*100), int(bt_p[0]*100))
        })
    return results, accuracies, None


def format_predictions_text(results, accuracies, league_code):
    """Format prediction results as a plain-text CLI table."""
    if not results:
        return f"No upcoming {league_code} matches found."
    rows = []
    for r in results:
        rows.append({
            'Date': r['date'],
            'Match': f"{r['home']} - {r['away']}",
            'Result (1-X-2)': f"{r['res'][0]}-{r['res'][1]}-{r['res'][2]}%",
            '2.5 O/U': f"U%{r['ou'][0]} / O%{r['ou'][1]}",
            'BTTS': f"Yes%{r['btts'][0]} / No%{r['btts'][1]}"
        })
    return pd.DataFrame(rows).to_string(index=False)


def main():
    models, accuracies, team_to_id = load_models()
    print(f"--- Models Loaded (Accuracies: R: {accuracies.get('result',0)*100:.1f}%, "
          f"O/U: {accuracies.get('over_2.5',0)*100:.1f}%, "
          f"BTTS: {accuracies.get('btts',0)*100:.1f}%) ---")

    raw_data_dir = os.path.join(BASE_DIR, 'data', 'raw')
    for fname in sorted(f for f in os.listdir(raw_data_dir) if '2025_2026' in f):
        league_code = fname.split('_')[1]
        results, accuracies, err = get_predictions(league_code=league_code)
        print(f"\n--- {league_code} PREDICTIONS ---")
        if err or not results:
            print(err or "No upcoming matches found.")
            continue
        print(format_predictions_text(results, accuracies, league_code))


if __name__ == "__main__":
    main()
