from django.contrib import admin
from .models import Match
from .services import apply_elo

# Register your models here.
@admin.register(Match)
class MatchAdmin(admin.ModelAdmin):
    list_display = ('white', 'black', 'result', 'time_control', 'played_at',)
    list_filter = ('time_control', 'source',)
    
    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        
        if not change:
            apply_elo(obj)