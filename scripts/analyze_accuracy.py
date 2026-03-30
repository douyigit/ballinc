import pandas as pd
import xgboost as xgb
import pickle
import os
from sklearn.metrics import accuracy_score

# Get project root directory relative to this script
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def main():
    processed_file = os.path.join(BASE_DIR, 'data', 'processed', 'matches_processed.parquet')
    df = pd.read_parquet(processed_file).sort_values('datetime')
    
    # Model target maps
    targets = {
        'result': 'football_model_result.pkl',
        'over_2.5': 'football_model_over25.pkl',
        'btts': 'football_model_btts.pkl'
    }
    
    features = [
        'home_team_id', 'away_team_id',
        'home_rolling_goals_for_5', 'home_rolling_goals_against_5', 'home_rolling_xG_for_5', 'home_rolling_xG_against_5', 'home_rolling_point_5',
        'home_at_home_rolling_goals_for_5', 'home_at_home_rolling_goals_against_5', 'home_at_home_rolling_xG_for_5', 'home_at_home_rolling_xG_against_5', 'home_at_home_rolling_points_5',
        'away_rolling_goals_for_5', 'away_rolling_goals_against_5', 'away_rolling_xG_for_5', 'away_rolling_xG_against_5', 'away_rolling_points_5',
        'away_at_away_rolling_goals_for_5', 'away_at_away_rolling_goals_against_5', 'away_at_away_rolling_xG_for_5', 'away_at_away_rolling_xG_against_5', 'away_at_away_rolling_points_5'
    ]
    
    # Fix potentially missing features names (home_rolling_point_5 vs home_rolling_points_5)
    cols = df.columns.tolist()
    final_features = [f if f in cols else f.replace('point_5', 'points_5') for f in features]
    X = df[final_features]
    
    split_idx = int(len(df) * 0.8)
    test_df = df.iloc[split_idx:].copy()
    X_test = X.iloc[split_idx:]
    
    print("--- MODEL ACCURACY REPORT (PER LEAGUE) ---")
    
    for target, model_name in targets.items():
        print(f"\nTarget: {target.upper()}")
        model_path = os.path.join(BASE_DIR, 'models', model_name)
        if not os.path.exists(model_path):
            print(f"Model {model_name} not found!")
            continue
            
        with open(model_path, 'rb') as f:
            model = pickle.load(f)
            
        test_df[f'pred_{target}'] = model.predict(X_test)
        
        for league in test_df['league'].unique():
            lb_df = test_df[test_df['league'] == league]
            if len(lb_df) == 0: continue
            
            acc = accuracy_score(lb_df[target], lb_df[f'pred_{target}'])
            print(f" League: {league:<12} | Accuracy: {acc:.4f} | Samples: {len(lb_df)}")

if __name__ == "__main__":
    main()
