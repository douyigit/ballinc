import pandas as pd
import xgboost as xgb
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, log_loss
import pickle
import os
import json

# Get project root directory relative to this script
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def train_model(X_train, y_train, X_test, y_test, objective='multi:softprob'):
    model = xgb.XGBClassifier(
        n_estimators=250,
        learning_rate=0.03,
        max_depth=7,
        subsample=0.8,
        colsample_bytree=0.8,
        random_state=42,
        use_label_encoder=False,
        eval_metric='mlogloss' if objective == 'multi:softprob' else 'logloss'
    )
    model.fit(X_train, y_train)
    y_pred = model.predict(X_test)
    acc = accuracy_score(y_test, y_pred)
    return model, acc

def main():
    # 1. Load processed data
    processed_file = os.path.join(BASE_DIR, 'data', 'processed', 'matches_processed.parquet')
    df = pd.read_parquet(processed_file).sort_values('datetime')
    
    # 2. Features
    features = [
        'home_team_id', 'away_team_id',
        'home_rolling_goals_for_5', 'home_rolling_goals_against_5', 'home_rolling_xG_for_5', 'home_rolling_xG_against_5', 'home_rolling_points_5',
        'home_at_home_rolling_goals_for_5', 'home_at_home_rolling_goals_against_5', 'home_at_home_rolling_xG_for_5', 'home_at_home_rolling_xG_against_5', 'home_at_home_rolling_points_5',
        'away_rolling_goals_for_5', 'away_rolling_goals_against_5', 'away_rolling_xG_for_5', 'away_rolling_xG_against_5', 'away_rolling_points_5',
        'away_at_away_rolling_goals_for_5', 'away_at_away_rolling_goals_against_5', 'away_at_away_rolling_xG_for_5', 'away_at_away_rolling_xG_against_5', 'away_at_away_rolling_points_5'
    ]
    
    split_idx = int(len(df) * 0.8)
    X = df[features]
    
    # 3. Targets
    targets = {
        'result': ('football_model_result.pkl', 'multi:softprob'),
        'over_2.5': ('football_model_over25.pkl', 'binary:logistic'),
        'btts': ('football_model_btts.pkl', 'binary:logistic')
    }
    
    model_dir = os.path.join(BASE_DIR, 'models')
    os.makedirs(model_dir, exist_ok=True)
    accuracies = {}
    
    for target_name, (filename, obj) in targets.items():
        print(f"Training model for {target_name}...")
        y = df[target_name]
        
        X_train, X_test = X.iloc[:split_idx], X.iloc[split_idx:]
        y_train, y_test = y.iloc[:split_idx], y.iloc[split_idx:]
        
        model, acc = train_model(X_train, y_train, X_test, y_test, objective=obj)
        accuracies[target_name] = round(acc, 4)
        
        with open(os.path.join(model_dir, filename), 'wb') as f:
            pickle.dump(model, f)
        print(f"Model {target_name} saved. Accuracy: {acc:.4f}")
        
    # Save overall accuracy mapping
    with open(os.path.join(model_dir, 'accuracy.json'), 'w') as f:
        json.dump(accuracies, f)
    
    print(f"All models saved to {model_dir}")

if __name__ == "__main__":
    main()
