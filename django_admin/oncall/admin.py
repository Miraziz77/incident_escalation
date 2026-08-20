from django.contrib import admin
from .models import Team, Engineer, OnCallShift


class EngineerInline(admin.TabularInline):
    model = Engineer
    extra = 0


@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = ("name", "created_at")
    inlines = [EngineerInline]


@admin.register(Engineer)
class EngineerAdmin(admin.ModelAdmin):
    list_display = ("name", "email", "team", "escalation_order")
    list_filter = ("team",)


@admin.register(OnCallShift)
class OnCallShiftAdmin(admin.ModelAdmin):
    list_display = ("team", "engineer", "starts_at", "ends_at")
    list_filter = ("team",)
