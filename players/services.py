import requests
from django.utils import timezone
from .models import PlatformStats


HEADERS = {"User-Agent": "GambitChessClub/1.0 (https://rumveal.pythonanywhere.com)"}
MODES = ["bullet", "blitz", "rapid"]

def fetch_lichess(nickname):
    url=f"https://lichess.org/api/user/{nickname}"
    
    try:
        response = requests.get(url, headers=HEADERS, timeout=10)
    except requests.RequestException:
        return None
    
    if response.status_code != 200:
            return None
        
    data = response.json()
    perfs = data.get("perfs", {})

    result = {}
    for mode in MODES:
        perf = perfs.get(mode, {})
        if perf.get("games", 0) > 0:
            result[f"{mode}_rating"] = perf.get("rating")
            result[f"{mode}_prov"] = perf.get("prov", False)
        else:
            result[f"{mode}_rating"] = None
            result[f"{mode}_prov"] = False

    return result

def fetch_lichess_stats(nickname):
    result = {}
    for mode in MODES:
        url = f"https://lichess.org/api/user/{nickname}/perf/{mode}"
        
        try:
            response = requests.get(url, headers=HEADERS, timeout=10)
        except requests.RequestException:
            return None
        
        if response.status_code != 200:
            return None
        
        data = response.json()
        
        count = data.get("stat", {}).get("count", {})
        
        result[f"{mode}_wins"] = count.get("win", 0)
        result[f"{mode}_losses"] = count.get("loss", 0)
        result[f"{mode}_draws"] = count.get("draw", 0)
    
    return result

def fetch_chesscom(nickname):
    url = f"https://api.chess.com/pub/player/{nickname}/stats"
        
    try:
        response = requests.get(url, headers=HEADERS, timeout=10)
    except requests.RequestException:
        return None
    
    if response.status_code != 200:
        return None
    
    data = response.json()
    
    result = {}
    for mode in MODES:
        stats = data.get(f"chess_{mode}", {})
        record = stats.get("record", {})

        result[f"{mode}_rating"] = stats.get("last", {}).get("rating")
        result[f"{mode}_wins"] = record.get("win", 0)
        result[f"{mode}_draws"] = record.get("draw", 0)
        result[f"{mode}_losses"] = record.get("loss", 0)
    return result

def update_player_ratings(player):
    errors = []

    if player.lichess_nickname:
        data = fetch_lichess(player.lichess_nickname)
        if data is None:
            errors.append("Lichess nickname not found")
        else:
            for mode in MODES:
                setattr(player, f"lichess_{mode}_rating", data[f"{mode}_rating"])
                setattr(player, f"lichess_{mode}_prov", data[f"{mode}_prov"])
            stats = fetch_lichess_stats(player.lichess_nickname)
            if stats is not None:
                for mode in MODES:
                    PlatformStats.objects.update_or_create(
                        player=player,
                        platform="lichess",
                        mode=mode,
                        defaults={
                            "wins": stats[f"{mode}_wins"],
                            "draws": stats[f"{mode}_draws"],
                            "losses": stats[f"{mode}_losses"],
                            },
                )
    else:
        for mode in MODES:
            setattr(player, f"lichess_{mode}_rating", None)
            setattr(player, f"lichess_{mode}_prov", False)
        PlatformStats.objects.filter(player=player, platform="lichess").delete()

    if player.chesscom_nickname:
        data = fetch_chesscom(player.chesscom_nickname)
        if data is None:
            errors.append("Chess.com nickname not found")
        else:
            for mode in MODES:
                setattr(player, f"chesscom_{mode}_rating", data[f"{mode}_rating"])
            for mode in MODES:
                PlatformStats.objects.update_or_create(
                    player=player,
                    platform="chesscom",
                    mode=mode,
                    defaults={
                        "wins": data[f"{mode}_wins"],
                        "draws": data[f"{mode}_draws"],
                        "losses": data[f"{mode}_losses"],
                    },
                )
    else:
        for mode in MODES:
            setattr(player, f"chesscom_{mode}_rating", None)
        PlatformStats.objects.filter(player=player, platform="chesscom").delete()

    player.ratings_updated_at = timezone.now()
    player.save()

    return errors