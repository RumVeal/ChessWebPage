from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db.models import F, Q
from django.contrib import messages
from django.http import Http404
from .models import Player, PlatformStats
from datetime import date
from .forms import PlayerProfileForm, PlayerNameForm
from .services import update_player_ratings
from matches.models import Match
from matches.services import fetch_lichess_games, fetch_chesscom_games


MODES = ['bullet', 'blitz', 'rapid']
SOURCES = [('club', 'Club'), ('lichess', 'Lichess'), ('chesscom', 'Chess.com')]
SOURCE_KEYS = [key for key, label in SOURCES]
SORTS = ['club', 'lichess', 'chesscom']
TABS = ['overview', 'stats', 'matches']
MATCH_MODES = ['all'] + MODES

# Create your views here.
def signup(request):
    if request.method == "POST":
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            Player.objects.create(user=user, name=user.username, enter_date=date.today())
            login(request, user)
            return redirect('home')
    else:
        form = UserCreationForm()
    return render(request, "registration/signup.html", {"form": form})

def home(request):
    top_lists = []
    for m in MODES:
        players = (Player.objects.filter(is_member=True)
                   .select_related('user')
                   .annotate(rating=F(f"club_{m}_rating"))
                   .order_by(f"-club_{m}_rating")[:5])
        top_lists.append({"mode": m, "players": players})
    return render(request, "home.html", {"top_lists": top_lists})

def player_list(request):
    mode = request.GET.get('mode', 'blitz')
    sort = request.GET.get('sort', 'club')
    if mode not in MODES: 
        mode = 'blitz'
    if sort not in SORTS:
        sort = 'club'
        
    ordering = F(sort).desc(nulls_last=True)
        
    all_players = (Player.objects.select_related('user')
                       .filter(is_member=True)
                       .annotate(lichess=F(f"lichess_{mode}_rating"), 
                                 chesscom=F(f"chesscom_{mode}_rating"),
                                 club=F(f"club_{mode}_rating"),)
                       .order_by(ordering))
    return render(request, "players/player_list.html", {"all_players": all_players, 
                                                        "mode": mode, "MODES": MODES, 
                                                        "sort": sort})

def match_outcome(match, player):
    """Результат партии с точки зрения игрока: 'win', 'draw' или 'loss'."""
    if match.result == Match.Result.DRAW:
        return "draw"
    is_white = match.white_id == player.pk
    if (is_white and match.result == Match.Result.WHITE_WON) or \
       (not is_white and match.result == Match.Result.BLACK_WON):
        return "win"
    return "loss"


def make_chart(wins, draws, losses):
    total = wins + draws + losses
    if total == 0:
        return None
    win_pct = round(wins * 100 / total)
    draw_pct = round(draws * 100 / total)
    return {
        "total": total,
        "wins": wins,
        "draws": draws,
        "losses": losses,
        "win_pct": win_pct,
        "draw_pct": draw_pct,
        "loss_pct": 100 - win_pct - draw_pct,
        "draw_end": win_pct + draw_pct,
    }


def player_detail(request, pk):
    player = get_object_or_404(Player, pk=pk)
    if not player.is_member and request.user != player.user:
        raise Http404

    tab = request.GET.get('tab', 'overview')
    if tab not in TABS:
        tab = 'overview'

    source = request.GET.get('source', 'club')
    if source not in SOURCE_KEYS:
        source = 'club'

    mode = request.GET.get('mode', 'all')
    if mode not in MATCH_MODES:
        mode = 'all'

    rows = []
    cards = []
    has_account = True
    all_matches_url = None

    if tab == 'matches':
        # Все три источника дают строки одного вида:
        # date, opponent, opponent_pk, outcome, rating, change, url, time_control
        if source == 'club':
            matches = (Match.objects.select_related('white__user', 'black__user')
                           .filter(Q(white=player) | Q(black=player)))
            if mode != 'all':
                matches = matches.filter(time_control=mode)
            matches = matches.order_by('-played_at')[:10]

            for match in matches:
                is_white = match.white_id == player.pk

                if is_white:
                    opponent = match.black
                    change = match.white_rating_change
                    before = match.white_rating_before
                    opponent_rating = match.black_rating_before
                else:
                    opponent = match.white
                    change = match.black_rating_change
                    before = match.black_rating_before
                    opponent_rating = match.white_rating_before

                if before is None or change is None:
                    after = None
                else:
                    after = before + change

                rows.append({
                    "date": match.played_at,
                    "opponent": opponent.user.username if opponent.user else opponent.name,
                    "opponent_pk": opponent.pk,
                    "opponent_rating": opponent_rating,
                    "outcome": match_outcome(match, player),
                    "rating": after,
                    "change": change,
                    "url": match.url,
                    "time_control": match.time_control,
                })

        elif source == 'lichess':
            nick = player.lichess_nickname
            has_account = bool(nick)
            if nick:
                rows = fetch_lichess_games(nick, mode)
                all_matches_url = f"https://lichess.org/@/{nick}/all"

        elif source == 'chesscom':
            nick = player.chesscom_nickname
            has_account = bool(nick)
            if nick:
                rows = fetch_chesscom_games(nick, mode)
                all_matches_url = f"https://www.chess.com/games/archive/{nick}"

    elif tab == 'stats':
        # W/D/L по каждому режиму для выбранного источника
        counts = {m: {"wins": 0, "draws": 0, "losses": 0} for m in MODES}
        ratings = {m: None for m in MODES}
        provs = {m: False for m in MODES}

        if source == 'club':
            club_matches = Match.objects.filter(Q(white=player) | Q(black=player))
            for match in club_matches:
                outcome = match_outcome(match, player)
                key = {"win": "wins", "draw": "draws", "loss": "losses"}[outcome]
                counts[match.time_control][key] += 1
            if player.is_member:
                for m in MODES:
                    ratings[m] = getattr(player, f"club_{m}_rating")
        else:
            has_account = bool(getattr(player, f"{source}_nickname"))
            for s in PlatformStats.objects.filter(player=player, platform=source):
                counts[s.mode] = {"wins": s.wins, "draws": s.draws, "losses": s.losses}
            for m in MODES:
                ratings[m] = getattr(player, f"{source}_{m}_rating")
                if source == 'lichess':
                    provs[m] = getattr(player, f"lichess_{m}_prov")

        # Строки таблицы: All (первой), потом bullet, blitz, rapid
        for m in MODES:
            c = counts[m]
            cards.append({
                "mode": m,
                "label": m.capitalize(),
                "rating": ratings[m],
                "prov": provs[m],
                "chart": make_chart(c["wins"], c["draws"], c["losses"]),
            })
        cards.insert(0, {
            "mode": "all",
            "label": "All",
            "rating": None,
            "prov": False,
            "chart": make_chart(
                sum(c["wins"] for c in counts.values()),
                sum(c["draws"] for c in counts.values()),
                sum(c["losses"] for c in counts.values()),
            ),
        })

    return render(request, "players/player_detail.html", {
        "player": player,
        "tab": tab, "TABS": TABS,
        "source": source, "SOURCES": SOURCES,
        "rows": rows,
        "cards": cards,
        "has_account": has_account,
        "mode": mode, "MATCH_MODES": MATCH_MODES,
        "all_matches_url": all_matches_url,
    })

@login_required
def profile_edit(request):
    player = get_object_or_404(Player, user=request.user)
    if player.is_member:
        FormClass = PlayerProfileForm
    else:
        FormClass = PlayerNameForm
    if request.method == "POST":
        form = FormClass(request.POST, instance=player)
        if form.is_valid():
            form.save()
            errors = []
            if player.is_member:
                errors = update_player_ratings(player)
            if not errors:
                messages.success(request, "Profile updated")
            for error in errors:
                messages.warning(request, error)
            return redirect('player_detail', pk=player.pk)
    else:
        form = FormClass(instance=player)
    return render(request, "players/profile_edit.html", {"form": form})