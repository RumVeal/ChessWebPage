import json
import requests
from datetime import datetime, timezone
from .models import Match

K = 32
HEADERS = {"User-Agent": "GambitChessClub/1.0 (https://rumveal.pythonanywhere.com)"}
MODES = ["bullet", "blitz", "rapid"]
# Сколько последних месяцев chess.com максимум просматривать.
# Каждый месяц = отдельный запрос, поэтому не больше года.
CHESSCOM_MAX_MONTHS = 12

def apply_elo(match):
    field = f"club_{match.time_control}_rating"
    
    if match.white_rating_change is not None:
        return
    
    white = match.white
    black = match.black
    
    ra = getattr(white, field)
    rb = getattr(black, field)
        
    if match.result == Match.Result.WHITE_WON:
        sa = 1
    elif match.result == Match.Result.DRAW:
        sa = 0.5
    else: 
        sa = 0
    
    ea = 1 / (1 + 10 ** ((rb - ra) / 400))
    change = round(K * (sa - ea))
    
    setattr(white, field, ra + change)
    setattr(black, field, rb - change)
    
    match.white_rating_before = ra
    match.black_rating_before = rb
    match.white_rating_change = change
    match.black_rating_change = -change
    match.save()    
    white.save()
    black.save()
    
def fetch_lichess_games(nickname, mode, max_games=10):
    if mode == "all":
        perf_type = "bullet,blitz,rapid"
    else:
        perf_type = mode
    
    url = f"https://lichess.org/api/games/user/{nickname}"
    params = {"max": max_games, "perfType": perf_type, "moves": "false"}
    headers = {**HEADERS, "Accept": "application/x-ndjson"}
    
    try:
        response = requests.get(url, params=params, headers=headers, timeout=10)
    except requests.RequestException:
        return []

    if response.status_code != 200:
        return []

    games = []
    for line in response.text.strip().split("\n"):
        if not line:
            continue
        data = json.loads(line)
        
        white = data["players"]["white"]
        black = data["players"]["black"]
        
        is_white = white.get("user", {}).get("id") == nickname.lower()
        me = white if is_white else black
        opp = black if is_white else white
        
        winner = data.get("winner")
        my_color = "white" if is_white else "black"
        if winner is None:
            outcome = "draw"
        elif winner == my_color:
            outcome = "win"
        else:
            outcome = "loss"
            
        rating = me.get("rating")
        change = me.get("ratingDiff")
        if rating is not None and change is not None:
            rating = rating + change
            
        games.append({
            "date": datetime.fromtimestamp(data["createdAt"] / 1000, tz=timezone.utc),
            "opponent": opp.get("user", {}).get("name", "Computer"),
            "opponent_rating": opp.get("rating"),
            "outcome": outcome,
            "rating": rating,
            "change": change,
            "url":f"https://lichess.org/{data['id']}",
            "time_control": data["speed"],
        })
    
    return games

def fetch_chesscom_games(nickname, mode, max_games=10):
    try:
        response = requests.get(
            f"https://api.chess.com/pub/player/{nickname}/games/archives",
            headers=HEADERS, timeout=10,
        )
    except requests.RequestException:
        return []
    if response.status_code != 200:
        return []

    archives = response.json().get("archives", [])

    games = []
    # 2. месяцы от нового к старому, пока не наберём партий (но не больше года)
    for month_url in reversed(archives[-CHESSCOM_MAX_MONTHS:]):
        try:
            month = requests.get(month_url, headers=HEADERS, timeout=10)
        except requests.RequestException:
            continue
        if month.status_code != 200:
            continue

        # 3. партии месяца, от новых к старым
        for game in reversed(month.json().get("games", [])):
            if game.get("rules") != "chess":
                continue

            tc = game.get("time_class")
            if tc not in MODES:
                continue
            if mode != "all" and mode != tc:
                continue

            is_white = game["white"]["username"].lower() == nickname.lower()
            me = game["white"] if is_white else game["black"]
            opp = game["black"] if is_white else game["white"]

            if me.get("result") == "win":
                outcome = "win"
            elif opp.get("result") == "win":
                outcome = "loss"
            else:
                outcome = "draw"

            games.append({
                "date": datetime.fromtimestamp(game["end_time"], tz=timezone.utc),
                "opponent": opp.get("username"),
                "opponent_rating": opp.get("rating"),
                "outcome": outcome,
                "rating": me.get("rating"),
                "change": None,
                "url": game.get("url"),
                "time_control": tc,
                "rated": bool(game.get("rated")),
            })

        # Месяц дочитан до конца. Если партий уже больше, чем нужно,
        # дальше не качаем: лишние нужны только чтобы посчитать изменение
        # рейтинга у самых старых партий в списке.
        if len(games) > max_games:
            break

    # chess.com не отдаёт изменение рейтинга, поэтому считаем сами:
    # рейтинг после этой партии минус рейтинг после предыдущей (более старой)
    # рейтинговой партии того же режима.
    for i, g in enumerate(games):
        if not g["rated"] or g["rating"] is None:
            continue
        for older in games[i + 1:]:
            if older["time_control"] == g["time_control"] and older["rated"] and older["rating"] is not None:
                g["change"] = g["rating"] - older["rating"]
                break

    return games[:max_games]