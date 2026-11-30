from django.contrib import admin

from .models import Production, ProductionPerson


@admin.register(Production)
class ProductionAdmin(admin.ModelAdmin):

    list_display = (
        "name",
        "code",
        "organization",
        "director_name",
        "producer_name",
        "total_budget",
        "status",
        "start_date",
        "end_date",
    )

    list_filter = (
        "status",
        "organization",
    )

    search_fields = (
        "name",
        "code",
        "director_name",
        "producer_name",
        "organization__name",
    )

    readonly_fields = (
        "created_at",
        "updated_at",
    )


@admin.register(ProductionPerson)
class ProductionPersonAdmin(admin.ModelAdmin):

    list_display = (
        "name",
        "category",
        "role",
        "production",
        "created_at",
    )

    list_filter = (
        "category",
        "production",
    )

    search_fields = (
        "name",
        "role",
        "production__name",
    )

    readonly_fields = (
        "created_at",
        "updated_at",
    )