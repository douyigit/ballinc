"""
Ballinc Telegram Bot - Interactive Menu Edition 🤖⚽
Akış:
  Lig → Mod (Yaklaşan/Geçmiş) → Tarih (Takvim) → Maç → Tahmin → Sonuç
"""

import os, sys, logging, calendar
import pandas as pd
from datetime import datetime, date

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ParseMode
from telegram.ext import ApplicationBuilder, CommandHandler, CallbackQueryHandler, ContextTypes

# ─── Config ───────────────────────────────────────────────────────────────────
BOT_TOKEN = os.environ.get("BALLINC_BOT_TOKEN")
if not BOT_TOKEN:
    print("ERROR: BALLINC_BOT_TOKEN environment variable not set!")
    print("Railway Panel -> Variables -> Add: BALLINC_BOT_TOKEN = <your_token>")
    sys.exit(1)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE_DIR, 'scripts'))
from predict import load_models, get_rolling_stats, build_input
from utils import normalize_team_name
# ──────────────────────────────────────────────────────────────────────────────

logging.basicConfig(format="%(asctime)s - %(levelname)s - %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

LEAGUES = [
    ('EPL', '🏴󠁧󠁢󠁥󠁮󠁧󠁿 Premier Lig'),
    ('TSL', '🇹🇷 Süper Lig'),
    ('Serie_A', '🇮🇹 Serie A'),
    ('Bundesliga', '🇩🇪 Bundesliga'),
    ('Ligue_1', '🇫🇷 Ligue 1')
]
PRED_TYPES = [
    ('result', '🏆 Maç Sonucu'),
    ('ou',     '⚡ 2.5 Alt / Üst'),
    ('btts',   '🥅 Karşılıklı Gol'),
]
MONTH_TR = ['', 'Oca', 'Şub', 'Mar', 'Nis', 'May', 'Haz',
            'Tem', 'Ağu', 'Eyl', 'Eki', 'Kas', 'Ara']
DAYS_TR = ['Pt', 'Sa', 'Ça', 'Pe', 'Cu', 'Ct', 'Pz']

TOP_N_LIMITS = {
    'EPL': 10, 'TSL': 9, 'Serie_A': 10, 'Bundesliga': 9, 'Ligue_1': 9
}

def get_upcoming_matches(league_code):
    """Returns top N upcoming matches for a league sorted by datetime."""
    df = load_df(league_code)
    if df is None: return []
    
    # Filter for future matches only (from recently onwards to catch today's games)
    from datetime import timedelta
    # UTC to Turkey (UTC+3) buffer: catch matches from 3 hours ago just in case
    recently = datetime.now() - timedelta(hours=3)
    
    future = df[(df['datetime'] > recently) & (df['isResult'] == False)]
    future = future.sort_values('datetime').head(TOP_N_LIMITS.get(league_code, 10))
    
    res = []
    for idx, row in future.iterrows():
        res.append({'home': row['home_team'], 'away': row['away_team'], 
                    'datetime': row['datetime'], 'id': row.get('id'),
                    'home_goals': row.get('home_goals'), 'away_goals': row.get('away_goals'),
                    'round': row.get('round')})
    return res


# ─── Data Helpers ─────────────────────────────────────────────────────────────

def load_df(league_code):
    raw_dir = os.path.join(BASE_DIR, 'data', 'raw')
    if not os.path.exists(raw_dir): return None
    
    # Dynamically find all files for this league: matches_EPL_*.parquet
    pattern = f"matches_{league_code}_"
    files = [f for f in os.listdir(raw_dir) if f.startswith(pattern) and f.endswith('.parquet')]
    
    if not files:
        # Fallback to lowercase check
        pattern_lower = f"matches_{league_code.lower()}_"
        files = [f for f in os.listdir(raw_dir) if f.startswith(pattern_lower) and f.endswith('.parquet')]
        if not files: return None
        
    dfs = []
    for f in files:
        try:
            dfs.append(pd.read_parquet(os.path.join(raw_dir, f)))
        except:
            continue
            
    if not dfs: return None
    
    df = pd.concat(dfs, ignore_index=True)
    
    # ─── Cleaning & Deduplication ───
    df['datetime'] = pd.to_datetime(df['datetime'])
    # Deduplicate by ID if exists, otherwise by teams and time
    if 'id' in df.columns:
        df = df.drop_duplicates(subset=['id'])
    else:
        df = df.drop_duplicates(subset=['datetime', 'home_team', 'away_team'])
        
    df = df.sort_values('datetime')
    
    # Fallbacks for missing columns
    df['home_xG'] = pd.to_numeric(df['home_xG'], errors='coerce').fillna(1.3)
    df['away_xG'] = pd.to_numeric(df['away_xG'], errors='coerce').fillna(1.1)
    if 'round' in df.columns:
        df['round'] = pd.to_numeric(df['round'], errors='coerce').fillna(0).astype(int)
    else:
        df['round'] = 0
        
    return df


def get_match_dates_set(league_code, mode):
    """Returns a set of date strings that have matches."""
    df = load_df(league_code)
    if df is None: return set()
    now = datetime.now()
    if mode == 'upcoming':
        sub = df[(df['datetime'] > now) & (df['isResult'] == False)]
    else:
        sub = df[(df['datetime'] < now) & (df['isResult'] == True)]
    return set(sub['datetime'].dt.strftime('%Y-%m-%d').unique())


def get_matches_for_date(league_code, date_str, mode):
    df = load_df(league_code)
    if df is None: return []
    now = datetime.now()
    mask = df['datetime'].dt.strftime('%Y-%m-%d') == date_str
    if mode == 'past':
        mask = mask & (df['isResult'] == True)
    else:
        mask = mask & (df['isResult'] == False) & (df['datetime'] > now)
    rows = []
    for _, row in df[mask].sort_values('datetime').iterrows():
        rows.append({'home': row['home_team'], 'away': row['away_team'],
                     'datetime': row['datetime'],
                     'home_goals': row.get('home_goals'), 'away_goals': row.get('away_goals')})
    return rows


def get_upcoming_dates(league_code):
    df = load_df(league_code)
    if df is None: return []
    now = datetime.now()
    sub = df[(df['datetime'] > now) & (df['isResult'] == False)]
    return sorted(sub['datetime'].dt.strftime('%Y-%m-%d').unique())[:7]


# ─── Prediction Labels ────────────────────────────────────────────────────────

def result_label(p):
    h, d, a = p[0], p[1], p[2]
    sorted_p = sorted([(h,'Ev Sahibi'), (d,'Beraberlik'), (a,'Deplasman')], reverse=True)
    icons = {'Ev Sahibi': '🏠 *Ev Sahibi Kazanır*',
             'Beraberlik': '🤝 *Beraberlik İhtimali Yüksek*',
             'Deplasman': '✈️ *Deplasman Kazanır*'}
    lines = [icons[sorted_p[0][1]]]
    if sorted_p[1][0] > 0.26:
        lines.append(f"⚠️ _{sorted_p[1][1]} ihtimali de göz ardı edilmemeli_")
    return "\n".join(lines)

def ou_label(p):
    under, over = p[0], p[1]
    if over > under:
        return "⬆️ *2.5 Üst Bekleniyor*" + ("\n⚠️ _Alt ihtimali de mevcut_" if under > 0.38 else "")
    return "⬇️ *2.5 Alt Bekleniyor*" + ("\n⚠️ _Üst ihtimali de mevcut_" if over > 0.38 else "")

def btts_label(p):
    yes, no = p[1], p[0]
    if yes > no:
        return "🥅 *Karşılıklı Gol Var*" + ("\n⚠️ _KG Yok ihtimali de mevcut_" if no > 0.38 else "")
    return "🚫 *Karşılıklı Gol Yok*" + ("\n⚠️ _KG Var ihtimali de mevcut_" if yes > 0.38 else "")

def predict_match(home, away, league_code, pred_type):
    models, _, team_to_id = load_models()
    df = load_df(league_code)
    if df is None: return "❌ Veri bulunamadı."
    inp = build_input(home, away,
                      get_rolling_stats(df),
                      get_rolling_stats(df, venue_specific='home'),
                      get_rolling_stats(df, venue_specific='away'),
                      team_to_id)
    if inp is None: return "⚠️ Yeterli form verisi bulunamadı."
    if pred_type == 'result':
        p = models['result'].predict_proba([inp])[0]; return result_label(p)
    elif pred_type == 'ou':
        p = models['over25'].predict_proba([inp])[0]; return ou_label(p)
    elif pred_type == 'btts':
        p = models['btts'].predict_proba([inp])[0]; return btts_label(p)


# ─── Calendar Keyboard ────────────────────────────────────────────────────────

def kb_rounds(league_code, mode):
    """Build a grid of round numbers (e.g., 1 to 38)."""
    df = load_df(league_code)
    if df is None or 'round' not in df.columns:
        return InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Geri", callback_data=f"back|mode|{league_code}")]])
    
    rounds = sorted(df['round'].unique())
    rows = []
    current_row = []
    for r in rounds:
        if r == 0: continue
        current_row.append(InlineKeyboardButton(str(r), callback_data=f"round|{league_code}|{mode}|{r}"))
        if len(current_row) == 5:
            rows.append(current_row)
            current_row = []
    if current_row:
        rows.append(current_row)
    
    rows.append([InlineKeyboardButton("🔙 Geri", callback_data=f"back|mode|{league_code}")])
    return InlineKeyboardMarkup(rows)

def kb_matches_round(league_code, mode, round_num):
    df = load_df(league_code)
    if df is None: return InlineKeyboardMarkup([])
    mask = df['round'] == int(round_num)
    matches = df[mask].sort_values('datetime')
    
    rows = []
    for i, (_, m) in enumerate(matches.iterrows()):
        # Convert timestamp for labels
        local_time = m['datetime'] + pd.Timedelta(hours=3)
        time_str = local_time.strftime('%H:%M')
        label = f"⚽ {m['home_team']} - {m['away_team']}"
        if m['isResult']:
            label += f" ({int(m['home_goals'])}-{int(m['away_goals'])})"
        else:
            label += f" ({time_str})"
            
        rows.append([InlineKeyboardButton(label, callback_data=f"match|{league_code}|{mode}|round_{round_num}|{i}")])
    
    rows.append([InlineKeyboardButton("🔙 Geri", callback_data=f"back|rounds|{league_code}|{mode}")])
    return InlineKeyboardMarkup(rows)

def kb_matches_upcoming(league_code):
    matches = get_upcoming_matches(league_code)
    rows = []
    for i, m in enumerate(matches):
        # Apply UTC+3 for menu label
        local_time = m['datetime'] + pd.Timedelta(hours=3)
        time_str = local_time.strftime('%H:%M')
        # info includes the index for lookup
        round_info = f"top_{i}"
        
        label = f"⚽ {m['home']} - {m['away']} ({time_str})"
            
        rows.append([InlineKeyboardButton(label, callback_data=f"match|{league_code}|upcoming|{round_info}|{i}")])
    rows.append([InlineKeyboardButton("🔙 Geri", callback_data=f"back|mode|{league_code}")])
    return InlineKeyboardMarkup(rows)

def kb_calendar(league_code, mode, year, month):
    # Header: Month and Year
    month_name = MONTH_TR[month]
    header = [
        InlineKeyboardButton(f"«", callback_data=f"cal|{league_code}|{mode}|{year if month>1 else year-1}|{month-1 if month>1 else 12}"),
        InlineKeyboardButton(f"{month_name} {year}", callback_data="noop"),
        InlineKeyboardButton(f"»", callback_data=f"cal|{league_code}|{mode}|{year if month<12 else year+1}|{month+1 if month<12 else 1}"),
    ]
    
    # Days of the week header
    week_header = [InlineKeyboardButton(d, callback_data="noop") for d in DAYS_TR]
    
    # Get matches for this month to mark dots
    match_dates = get_match_dates_set(league_code, mode)
    
    rows = [header, week_header]
    
    # Generate month calendar grid
    month_calendar = calendar.monthcalendar(year, month)
    for week in month_calendar:
        row = []
        for day in week:
            if day == 0:
                row.append(InlineKeyboardButton(" ", callback_data="noop"))
            else:
                date_str = f"{year}-{month:02d}-{day:02d}"
                label = str(day)
                if date_str in match_dates:
                    label = f"•{day}•"
                row.append(InlineKeyboardButton(label, callback_data=f"date|{league_code}|{mode}|{date_str}"))
        rows.append(row)
        
    rows.append([InlineKeyboardButton("🔙 Geri", callback_data=f"back|mode|{league_code}")])
    return InlineKeyboardMarkup(rows)

def get_matches_for_round(league_code, round_number):
    """Used for past testing or manual round navigation."""
    df = load_df(league_code)
    if df is None or 'round' not in df.columns: return []
    matches = df[df['round'] == float(round_number)].sort_values('datetime')
    res = []
    for idx, row in matches.iterrows():
        res.append({'home': row['home_team'], 'away': row['away_team'], 
                    'datetime': row['datetime'],
                    'home_goals': row.get('home_goals'), 'away_goals': row.get('away_goals'),
                    'round': row.get('round')})
    return res


# ─── Other Keyboards ──────────────────────────────────────────────────────────

def kb_start():
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(label, callback_data=f"league|{code}")] for code, label in LEAGUES])

def kb_mode(league_code):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📅 Yaklaşan Maçlar", callback_data=f"mode|{league_code}|upcoming")],
        [InlineKeyboardButton("🔍 Geçmiş Test", callback_data=f"mode|{league_code}|past")],
        [InlineKeyboardButton("🔙 Geri", callback_data="back|start")],
    ])


def kb_matches(league_code, mode, date_str):
    matches = get_matches_for_date(league_code, date_str, mode)
    rows = []
    for i, m in enumerate(matches):
        label = f"⚽ {m['home']} - {m['away']}"
        if mode == 'past' and m['home_goals'] is not None:
            label += f"  ({int(m['home_goals'])}-{int(m['away_goals'])})"
        rows.append([InlineKeyboardButton(label, callback_data=f"match|{league_code}|{mode}|date_{date_str}|{i}")])
    rows.append([InlineKeyboardButton("🔙 Geri", callback_data=f"back|dates|{league_code}|{mode}")])
    return InlineKeyboardMarkup(rows)

def kb_pred_types(league_code, mode, round_info, idx):
    rows = [[InlineKeyboardButton(label, callback_data=f"pred|{league_code}|{mode}|{round_info}|{idx}|{code}")]
            for code, label in PRED_TYPES]
    rows.append([InlineKeyboardButton("🔙 Geri", callback_data=f"back|matches|{league_code}|{mode}|{round_info}")])
    return InlineKeyboardMarkup(rows)

def kb_after_result(league_code, mode, round_info, idx):
    rows = []
    if mode == 'upcoming':
        rows.append([InlineKeyboardButton("🔙 Diğer Tahmin", callback_data=f"match|{league_code}|{mode}|{round_info}|{idx}")])
    rows.append([InlineKeyboardButton("📋 Maç Listesi", callback_data=f"back|matches|{league_code}|{mode}|{round_info}")])
    rows.append([InlineKeyboardButton("🏠 Başa Dön", callback_data="back|start")])
    return InlineKeyboardMarkup(rows)


# ─── Handlers ─────────────────────────────────────────────────────────────────

async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg = update.message or update.callback_query.message
    await msg.reply_text("⚽ *Ballinc Tahmin Botu*\n\nHangi lig?",
                         reply_markup=kb_start(), parse_mode=ParseMode.MARKDOWN)


async def handle_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    try:
        data = query.data
        if not data: return
        parts = data.split("|")
        action = parts[0]

        if action == "noop":
            return

        elif action == "league":
            lc = parts[1]
            label = dict(LEAGUES).get(lc, lc)
            await query.edit_message_text(f"{label}\n\nNe yapmak istiyorsun?",
                                          reply_markup=kb_mode(lc), parse_mode=ParseMode.MARKDOWN)

        elif action == "mode":
            lc, mode = parts[1], parts[2]
            label = dict(LEAGUES).get(lc, lc)
            if mode == 'upcoming':
                count = TOP_N_LIMITS.get(lc, 10)
                await query.edit_message_text(
                    f"{label} — *Sıradaki {count} Maç*\n\nMaç seç:",
                    reply_markup=kb_matches_upcoming(lc),
                    parse_mode=ParseMode.MARKDOWN)
            else:
                # Past Test: Restore Calendar
                now = datetime.now()
                await query.edit_message_text(
                    f"{label} — _Geçmiş Test_\n\n📅 Tarih seç:\n_(•gün• = maç olan günler)_",
                    reply_markup=kb_calendar(lc, mode, now.year, now.month),
                    parse_mode=ParseMode.MARKDOWN)

        elif action == "round":
            lc, mode, rn = parts[1], parts[2], parts[3]
            label = dict(LEAGUES).get(lc, lc)
            await query.edit_message_text(
                f"{label} — *Hafta {rn} Maçları*\n\nMaç seç:",
                reply_markup=kb_matches_round(lc, mode, rn),
                parse_mode=ParseMode.MARKDOWN)

        elif action == "cal":
            lc, mode, year, month = parts[1], parts[2], int(parts[3]), int(parts[4])
            label = dict(LEAGUES).get(lc, lc)
            await query.edit_message_text(
                f"{label} — _Geçmiş Test_\n\n📅 Tarih seç:\n_(•gün• = maç olan günler)_",
                reply_markup=kb_calendar(lc, mode, year, month),
                parse_mode=ParseMode.MARKDOWN)

        elif action == "date":
            lc, mode, date_str = parts[1], parts[2], parts[3]
            nice = datetime.strptime(date_str, '%Y-%m-%d').strftime('%d %B %Y')
            matches = get_matches_for_date(lc, date_str, mode)
            if not matches:
                await query.answer("Bu tarihte maç bulunamadı.", show_alert=True)
                return
            await query.edit_message_text(f"⚽ *{nice}* — Maç seç:",
                                          reply_markup=kb_matches(lc, mode, date_str),
                                          parse_mode=ParseMode.MARKDOWN)

        elif action == "match":
            lc, mode, round_info, idx = parts[1], parts[2], parts[3], int(parts[4])
            if mode == 'upcoming':
                matches = get_upcoming_matches(lc)
            elif round_info.startswith('round_'):
                rn = round_info.replace('round_', '')
                matches = get_matches_for_round(lc, rn)
            else:
                date_str = round_info.replace('date_', '')
                matches = get_matches_for_date(lc, date_str, mode)
                
            m = matches[idx]
            extra = ""
            if mode == 'past' and m['home_goals'] is not None:
                extra = f"\n📊 Gerçek Skor: *{int(m['home_goals'])} - {int(m['away_goals'])}*"

            if mode == 'past':
                # Auto-show all predictions at once
                await query.edit_message_text(
                    f"⏳ *{m['home']} - {m['away']}* analiz ediliyor...",
                    parse_mode=ParseMode.MARKDOWN)
                r_text = predict_match(m['home'], m['away'], lc, 'result')
                o_text = predict_match(m['home'], m['away'], lc, 'ou')
                b_text = predict_match(m['home'], m['away'], lc, 'btts')
                real = ""
                if m['home_goals'] is not None:
                    hg, ag = int(m['home_goals']), int(m['away_goals'])
                    actual = "Ev Sahibi Kazandı" if hg > ag else ("Deplasman Kazandı" if hg < ag else "Beraberlik")
                    real = f"\n\n📊 *Gerçek Skor:* {hg} - {ag} _{actual}_"
                full_text = (
                    f"🏟️ *{m['home']} - {m['away']}*"
                    f"{real}\n\n"
                    f"🏆 *Maç Sonucu*\n{r_text}\n\n"
                    f"⚡ *2.5 Alt/Üst*\n{o_text}\n\n"
                    f"🥅 *Karşılıklı Gol*\n{b_text}"
                )
                await query.edit_message_text(
                    full_text,
                    reply_markup=kb_after_result(lc, mode, round_info, idx),
                    parse_mode=ParseMode.MARKDOWN)
            else:
                # Upcoming: ask prediction type
                # UTC to Turkey (UTC+3) logic
                local_time = m['datetime'] + pd.Timedelta(hours=3)
                time_str = local_time.strftime('%H:%M')
                await query.edit_message_text(
                    f"🏟️ *{m['home']} - {m['away']}*\n🕒 Saat: {time_str}\n\nAnaliz türü seç:",
                    reply_markup=kb_pred_types(lc, mode, round_info, idx),
                    parse_mode=ParseMode.MARKDOWN)

        elif action == "pred":
            lc, mode, round_info, idx, pred_type = parts[1], parts[2], parts[3], int(parts[4]), parts[5]
            if mode == 'upcoming':
                matches = get_upcoming_matches(lc)
            elif round_info.startswith('round_'):
                rn = round_info.replace('round_', '')
                matches = get_matches_for_round(lc, rn)
            else:
                matches = get_matches_for_date(lc, round_info.replace('date_', ''), mode)
                
            m = matches[idx]
            pred_label = dict(PRED_TYPES).get(pred_type, pred_type)
            await query.edit_message_text(f"⏳ *{m['home']} - {m['away']}* analiz ediliyor...",
                                          parse_mode=ParseMode.MARKDOWN)
            result_text = predict_match(m['home'], m['away'], lc, pred_type)
            real_score = ""
            if mode == 'past' and m['home_goals'] is not None:
                r, a = int(m['home_goals']), int(m['away_goals'])
                actual = "Ev Sahibi Kazandı" if r > a else ("Deplasman Kazandı" if r < a else "Beraberlik")
                real_score = f"\n\n📊 *Gerçek Skor:* {r} - {a} _{actual}_"
            await query.edit_message_text(
                f"🏟️ *{m['home']} - {m['away']}*\n🔍 _{pred_label}_{real_score}\n\n{result_text}",
                reply_markup=kb_after_result(lc, mode, round_info, idx),
                parse_mode=ParseMode.MARKDOWN)

        elif action == "back":
            dest = parts[1]
            if dest == "start":
                await query.edit_message_text("⚽ *Ballinc Tahmin Botu*\n\nHangi lig?",
                                              reply_markup=kb_start(), parse_mode=ParseMode.MARKDOWN)
            elif dest == "mode":
                lc = parts[2]
                label = dict(LEAGUES).get(lc, lc)
                await query.edit_message_text(f"{label}\n\nNe yapmak istiyorsun?",
                                              reply_markup=kb_mode(lc), parse_mode=ParseMode.MARKDOWN)
                date_str = info.replace('date_', '')
                await query.edit_message_text(f"⚽ *{date_str}* — Maç seç:",
                                              reply_markup=kb_matches(lc, mode, date_str),
                                              parse_mode=ParseMode.MARKDOWN)
                                              
    except Exception as e:
        import traceback
        traceback.print_exc()
        await query.answer(f"⚠️ Hata: {str(e)}", show_alert=True)


# ─── Main ─────────────────────────────────────────────────────────────────────
def main():
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CallbackQueryHandler(handle_callback))
    print("🤖 Ballinc Bot başlatılıyor...")
    app.run_polling()

if __name__ == "__main__":
    main()
