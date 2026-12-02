from .models import Match

K = 32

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