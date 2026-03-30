import unicodedata

# Mapping: SofaScore Name -> Understat Name
TEAM_MAPPING = {
    # England
    "Manchester Utd": "Manchester United",
    "Tottenham": "Tottenham",
    "Leicester": "Leicester",
    "Nott'm Forest": "Nottingham Forest",
    "Wolves": "Wolverhampton Wanderers",
    
    # Spain
    "Real Betis": "Real Betis",
    "Atlético Madrid": "Atletico Madrid",
    "Athletic Club": "Athletic Club",
    "Real Sociedad": "Real Sociedad",
    
    # Italy
    "AC Milan": "Milan",
    "Internazionale": "Inter",
    "Hellas Verona": "Verona",
    
    # Germany
    "Bayern München": "Bayern Munich",
    "RB Leipzig": "RB Leipzig",
    "Bayer 04 Leverkusen": "Bayer Leverkusen",
    "Borussia M'gladbach": "Borussia M.Gladbach",
    "Mainz 05": "Mainz 05",
    
    # France
    "Paris Saint-Germain": "Paris Saint Germain",
    "Olympique Lyonnais": "Lyon",
    "Olympique de Marseille": "Marseille",
    "Stade Rennais": "Rennes",
    "OGC Nice": "Nice",
}

def normalize_team_name(name):
    """
    Normalizes team names for consistent storage and merging.
    1. Check fixed mapping.
    2. Lowercase and strip accents.
    """
    if not name: return name
    
    # 1. Check mapping
    if name in TEAM_MAPPING:
        return TEAM_MAPPING[name]
    
    # 2. General normalization
    # Remove accents (e.g. München -> Munchen)
    n = ''.join(c for c in unicodedata.normalize('NFD', name) if unicodedata.category(c) != 'Mn')
    
    # Simple common replacements
    n = n.replace("FC", "").replace("CF", "").strip()
    
    return n
