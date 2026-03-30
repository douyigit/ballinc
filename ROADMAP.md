# Ballinc Project Roadmap 🚀

This roadmap outlines the past, present, and future of the Ballinc Football Prediction System.

## ✅ Accomplishments (Phase 1)
- [x] Multi-league support (EPL & TSL).
- [x] XGBoost model with rolling xG and Form features.
- [x] Interactive Telegram Bot with Inline Calendar.
- [x] Cloud deployment (Railway.app) and GitHub sync.
- [x] TSL Upcoming Matches Fix (Selenium Integration).

## 🚀 Ballinc - Football Prediction Bot Roadmap

## 🛠️ Immediate Bug Fixes (Next Session)
- [ ] **Fix Match Access:** Resolve the issue where clicking on a match does nothing (likely a callback data mapping issue in the Top N refactor).
- [ ] **La Liga Visibility:** Final fix for the missing La Liga match list (investigate SofaScore tournament ID vs dataset content).
- [ ] **Timezone Calibration:** Ensure all match times are strictly displayed in Turkey Time (UTC+3) using `pd.Timedelta(hours=3)`.

## 📦 Core Enhancements
- [ ] **Visual Match Cards:** Generate stunning prediction cards using PIL for better Telegram sharing.
- [ ] **Value Bet Analysis:** Compare AI probabilities with live market odds.
- [ ] **Automated Updates:** Weekly GitHub Actions to refresh the 25/26 dataset and re-train models.

## 🏆 Current Progress
- [x] Multi-league support (EPL, TSL, Serie A, La Liga, Bundesliga, Ligue 1).
- [x] Chronological 'Top N' match display logic.
- [x] Robust data deduplication for TSL.
- [ ] **Feature Enrichment:** Weather data, notable injuries, and referee stats.
- [ ] **Visual Output:** Send rich "Match Cards" (images) instead of plain text.
- [ ] **Value Betting:** AI odds vs. Market odds comparison (ROI maximization).

---
*Last Updated: 2026-03-30*
