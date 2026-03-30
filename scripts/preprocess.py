import pandas as pd
import numpy as np
import os

# Get project root directory relative to this script
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def create_rolling_features(df, window=5, venue_specific=None):
    """
    Calculates rolling averages for each team.
    venue_specific: 'home', 'away' or None
    """
    # 1. Create a long-form dataframe where each row is a team-match performance
    h_df = df.copy()
    a_df = df.copy()
    
    # Home team perspective
    home_perf = h_df[['datetime', 'home_team', 'home_goals', 'away_goals', 'home_xG', 'away_xG']].copy()
    home_perf.columns = ['datetime', 'team', 'goals_for', 'goals_against', 'xG_for', 'xG_against']
    home_perf['was_home'] = 1
    
    # Away team perspective
    away_perf = a_df[['datetime', 'away_team', 'away_goals', 'home_goals', 'away_xG', 'home_xG']].copy()
    away_perf.columns = ['datetime', 'team', 'goals_for', 'goals_against', 'xG_for', 'xG_against']
    away_perf['was_home'] = 0
    
    # Combine
    team_perf = pd.concat([home_perf, away_perf], ignore_index=True)
    
    # Filter by venue if requested BEFORE sorting and rolling
    if venue_specific == 'home':
        team_perf = team_perf[team_perf['was_home'] == 1]
    elif venue_specific == 'away':
        team_perf = team_perf[team_perf['was_home'] == 0]
    
    # Sort by team and date
    team_perf['datetime'] = pd.to_datetime(team_perf['datetime'])
    team_perf = team_perf.sort_values(['team', 'datetime'])
    
    # Calculate Points
    def get_points(row):
        if row['goals_for'] > row['goals_against']: return 3
        if row['goals_for'] == row['goals_against']: return 1
        return 0
    
    team_perf['points'] = team_perf.apply(get_points, axis=1)
    
    # Group by team and calculate rolling averages
    # We MUST shift(1) to avoid data leakage (don't include current match in averages)
    rolling_cols = ['goals_for', 'goals_against', 'xG_for', 'xG_against', 'points']
    
    for col in rolling_cols:
        team_perf[f'rolling_{col}_{window}'] = team_perf.groupby('team')[col].transform(
            lambda x: x.shift(1).rolling(window=window, min_periods=window).mean()
        )
    
    return team_perf

def main():
    raw_data_dir = os.path.join(BASE_DIR, 'data', 'raw')
    # 1. Load all raw data files
    files = [f for f in os.listdir(raw_data_dir) if f.endswith('.parquet')]
    dfs = []
    for f in files:
        df = pd.read_parquet(os.path.join(raw_data_dir, f))
        # Robust extraction: remove 'matches_' and everything after '_20'
        # Example: matches_Serie_A_2025_2026.parquet -> Serie_A
        league = f.replace('matches_', '').split('_20')[0]
        
        # Skip generic files that don't have a league name (e.g., matches_2025_2026.parquet)
        if not league or league == f:
            print(f"Skipping generic or malformed file: {f}")
            continue
            
        df['league'] = league
        dfs.append(df)
    
    full_raw_df = pd.concat(dfs, ignore_index=True)
    
    # Fill NaN xG values with a baseline before processing
    # (TSL currently has no xG in our SofaScore scrape)
    full_raw_df['home_xG'] = pd.to_numeric(full_raw_df['home_xG'], errors='coerce').fillna(1.3)
    full_raw_df['away_xG'] = pd.to_numeric(full_raw_df['away_xG'], errors='coerce').fillna(1.1)
    
    # 2. Filter for played matches only
    # In Understat data, isResult usually identifies played matches
    if 'isResult' in full_raw_df.columns:
        full_df = full_raw_df[full_raw_df['isResult'] == True].copy()
    else:
        # Fallback: matches with goals
        full_df = full_raw_df[full_raw_df['home_goals'].notna()].copy()
    
    full_df['datetime'] = pd.to_datetime(full_df['datetime'])
    full_df = full_df.sort_values('datetime')
    
    # 3. Create Rolling Features
    # 3a. General Form (Last 5 matches regardless of venue)
    team_performance = create_rolling_features(full_df)
    
    # 3b. Home Form for Home Teams (Last 5 HOME matches)
    home_only_performance = create_rolling_features(full_df, venue_specific='home')
    
    # 3c. Away Form for Away Teams (Last 5 AWAY matches)
    away_only_performance = create_rolling_features(full_df, venue_specific='away')
    
    # 4. Merge rolling features
    merge_cols = ['rolling_goals_for_5', 'rolling_goals_against_5', 'rolling_xG_for_5', 'rolling_xG_against_5', 'rolling_points_5']
    
    # Home General
    full_df = full_df.merge(team_performance[['datetime', 'team'] + merge_cols],
                            left_on=['datetime', 'home_team'], right_on=['datetime', 'team'], how='left').drop(columns=['team']).rename(columns={c: f'home_{c}' for c in merge_cols})
    
    # Home Venue-Specific
    full_df = full_df.merge(home_only_performance[['datetime', 'team'] + merge_cols],
                            left_on=['datetime', 'home_team'], right_on=['datetime', 'team'], how='left').drop(columns=['team']).rename(columns={c: f'home_at_home_{c}' for c in merge_cols})
                            
    # Away General
    full_df = full_df.merge(team_performance[['datetime', 'team'] + merge_cols],
                            left_on=['datetime', 'away_team'], right_on=['datetime', 'team'], how='left').drop(columns=['team']).rename(columns={c: f'away_{c}' for c in merge_cols})
                            
    # Away Venue-Specific
    full_df = full_df.merge(away_only_performance[['datetime', 'team'] + merge_cols],
                            left_on=['datetime', 'away_team'], right_on=['datetime', 'team'], how='left').drop(columns=['team']).rename(columns={c: f'away_at_away_{c}' for c in merge_cols})
    
    # 4.5 Team Encoding (Identity)
    # We'll use simple Label Encoding. For consistency across scripts, we'll save the mapping.
    all_teams = sorted(list(set(full_df['home_team'].unique()) | set(full_df['away_team'].unique())))
    team_to_id = {team: i for i, team in enumerate(all_teams)}
    
    import json
    map_dir = os.path.join(BASE_DIR, 'models')
    os.makedirs(map_dir, exist_ok=True)
    with open(os.path.join(map_dir, 'team_mapping.json'), 'w') as f:
        json.dump(team_to_id, f)
        
    full_df['home_team_id'] = full_df['home_team'].map(team_to_id)
    full_df['away_team_id'] = full_df['away_team'].map(team_to_id)
    
    # 4.7 Fill NaNs in venue-specific features with general form as fallback
    for c in merge_cols:
        full_df[f'home_at_home_{c}'] = full_df[f'home_at_home_{c}'].fillna(full_df[f'home_{c}'])
        full_df[f'away_at_away_{c}'] = full_df[f'away_at_away_{c}'].fillna(full_df[f'away_{c}'])
    
    # 5. Define Targets
    def get_result(row):
        if row['home_goals'] > row['away_goals']: return 0 # Home Win
        if row['home_goals'] == row['away_goals']: return 1 # Draw
        return 2 # Away Win
    
    full_df['result'] = full_df.apply(get_result, axis=1)
    
    # Over/Under 2.5 (1: Over, 0: Under)
    full_df['over_2.5'] = ((full_df['home_goals'] + full_df['away_goals']) > 2.5).astype(int)
    
    # BTTS (1: Yes, 0: No)
    full_df['btts'] = ((full_df['home_goals'] > 0) & (full_df['away_goals'] > 0)).astype(int)
    
    # 6. Final Clean
    # Drop rows where we don't have enough rolling data (first 5 matches)
    full_df = full_df.dropna(subset=['home_rolling_goals_for_5', 'away_rolling_goals_for_5'])
    
    # Ensure IDs are int
    full_df['home_team_id'] = full_df['home_team_id'].astype(np.int64)
    full_df['away_team_id'] = full_df['away_team_id'].astype(np.int64)
    
    # Features to keep (including new targets and league metadata)
    features_to_keep = [
        'datetime', 'league', 'result', 'over_2.5', 'btts', 'home_team_id', 'away_team_id',
        'home_rolling_goals_for_5', 'home_rolling_goals_against_5', 'home_rolling_xG_for_5', 'home_rolling_xG_against_5', 'home_rolling_points_5',
        'home_at_home_rolling_goals_for_5', 'home_at_home_rolling_goals_against_5', 'home_at_home_rolling_xG_for_5', 'home_at_home_rolling_xG_against_5', 'home_at_home_rolling_points_5',
        'away_rolling_goals_for_5', 'away_rolling_goals_against_5', 'away_rolling_xG_for_5', 'away_rolling_xG_against_5', 'away_rolling_points_5',
        'away_at_away_rolling_goals_for_5', 'away_at_away_rolling_goals_against_5', 'away_at_away_rolling_xG_for_5', 'away_at_away_rolling_xG_against_5', 'away_at_away_rolling_points_5'
    ]
    full_df = full_df[features_to_keep].copy()
    
    # Save processed data
    processed_file = os.path.join(BASE_DIR, 'data', 'processed', 'matches_processed.parquet')
    os.makedirs(os.path.dirname(processed_file), exist_ok=True)
    full_df.to_parquet(processed_file, index=False)
    print(f"Processed data saved to {processed_file} ({len(full_df)} rows)")

if __name__ == "__main__":
    main()
