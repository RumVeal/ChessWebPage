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


MODES = ['bullet', 'blitz', 'rapid']
STATS_MODES = ['all'] + MODES
SORTS = ['club', 'lichess', 'chesscom']
TABS = ['overview', 'stats', 'matches']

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
    top_players = (Player.objects.select_related('user')
                   .filter(is_member=True)
                   .order_by('-club_rapid_rating')[:5])
    return render(request, "home.html", {"top_players": top_players})

def player_list(request):
    mode = request.GET.get('mode', 'blitz')
    sort = request.GET.get('sort', 'club')
    if mode not in MODES: 
        mode = 'blitz'
    if sort not in SORTS:
        sort = 'club'
    
    if sort == 'club':
        ordering = '-club_rapid_rating'
    else:
        ordering = F(sort).desc(nulls_last=True)
        
    all_players = (Player.objects.select_related('user')
                       .filter(is_member=True)
                       .annotate(lichess=F(f"lichess_{mode}_rating"), 
                                 chesscom=F(f"chesscom_{mode}_rating"))
                       .order_by(ordering))
    return render(request, "players/player_list.html", {"all_players": all_players, "mode": mode, "MODES": MODES, "sort": sort})

def player_detail(request, pk):
    player = get_object_or_404(Player, pk=pk)
    if not player.is_member and request.user != player.user:
        raise Http404
    tab = request.GET.get('tab', 'overview')
    
    rows = []
    charts = []
    mode = request.GET.get('mode', 'all')
    if mode not in STATS_MODES: 
        mode = 'all'
    
    if tab not in TABS: 
        tab = 'overview'
    if tab == 'matches':
        matches = (Match.objects.select_related('white', 'black')
                       .filter(Q(white=player)|Q(black=player))
                       .order_by('-played_at')[:10])
        for match in matches:
            is_white = match.white == player

            if is_white:
                opponent = match.black
                change = match.white_rating_change
                before = match.white_rating_before
            else:
                opponent = match.white
                change = match.black_rating_change
                before = match.black_rating_before
            
            if before is None or change is None:
                after = None
            else:
                after = before + change

            if match.result == Match.Result.DRAW:
                outcome = "draw"
            elif (is_white and match.result == Match.Result.WHITE_WON) or \
                 (not is_white and match.result == Match.Result.BLACK_WON):
                outcome = "win"
            else:
                outcome = "loss"

            rows.append({
                "match": match,
                "opponent": opponent,
                "after": after,
                "change": change,
                "outcome": outcome,
            })
    
    elif tab == 'stats':
        qs = PlatformStats.objects.filter(player=player).order_by('-platform')
        if mode != 'all':
            qs = qs.filter(mode=mode)
        
        totals = {}
        for s in qs:
            t = totals.setdefault(s.platform, {
                "label": s.get_platform_display(),
                "wins": 0, "draws": 0, "losses": 0,
            })
            t["wins"] += s.wins
            t["draws"] += s.draws
            t["losses"] += s.losses
        
        for t in totals.values():
            total = t["wins"] + t["draws"] + t["losses"]
            if total == 0:
                continue
            win_pct = round(t["wins"] * 100 / total)
            draw_pct = round(t["draws"] * 100 / total)
            loss_pct = 100 - win_pct - draw_pct
            draw_end = win_pct + draw_pct
            
            charts.append({
                "platform": t["label"],
                "total": total,
                "wins": t["wins"],
                "losses": t["losses"],
                "draws": t["draws"],
                "win_pct": win_pct,
                "loss_pct": loss_pct,
                "draw_pct": draw_pct,
                "draw_end": draw_end,
            })
        
            
    return render(request, "players/player_detail.html", {"player": player, 
                                                          "tab": tab, "TABS": TABS, 
                                                          "rows": rows, "charts": charts, 
                                                          "mode": mode, "MODES": MODES,
                                                          "STATS_MODES": STATS_MODES})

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