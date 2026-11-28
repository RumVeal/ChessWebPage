from django.contrib import admin
from .models import Player, PlatformStats

# Register your models here.
@admin.register(Player)
class PlayerAdmin(admin.ModelAdmin):
    list_display = ('name', 'user', 'club_rapid_rating', 'is_member')
    list_editable = ('is_member',)
    list_filter = ('is_member',)
    
@admin.register(PlatformStats)
class PlatformStatsAdmin(admin.ModelAdmin):
    list_display = ('player', 'platform', 'mode', 'wins', 'draws', 'losses')
    list_filter = ('platform', 'mode')