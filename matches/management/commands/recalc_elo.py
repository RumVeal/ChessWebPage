from django.core.management.base import BaseCommand
from players.models import Player
from matches.models import Match
from matches.services import apply_elo


class Command(BaseCommand):
    help = "Reset club ratings to 500 and recalculate Elo for all matches"
    def handle(self, *args, **options):
        Player.objects.update(club_rapid_rating=500,
                              club_blitz_rating=500,
                              club_bullet_rating=500)
        
        Match.objects.update(white_rating_before=None,
                             white_rating_change=None,
                             black_rating_before=None,
                             black_rating_change=None)
        
        matches = Match.objects.order_by('played_at')
        for match in matches:
            apply_elo(match)
            
        self.stdout.write(f"Recalculated {matches.count()} matches")