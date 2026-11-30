from django.core.management.base import BaseCommand
from django.db.models import Q, F
from players.models import Player
from players.services import update_player_ratings
import time

class Command(BaseCommand):
    help = ""
    
    def handle(self, *args, **options):
        players = Player.objects.filter(is_member=True).exclude(lichess_nickname="", chesscom_nickname="")
        
        for player in players:
            errors = update_player_ratings(player)
            
            if not errors:
                self.stdout.write(f"{player}: OK")
            else:
                for error in erros:
                    self.stdout.write(f"{player}: {error}")
            
            time.sleep(1)