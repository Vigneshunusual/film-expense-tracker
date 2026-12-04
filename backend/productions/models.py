
from django.db import models
from django.db.models import F, Q

from accounts.models import Organization


class Production(models.Model):

    class Status(models.TextChoices):
        PLANNED = "PLANNED", "Planned"
        ACTIVE = "ACTIVE", "Active"
        COMPLETED = "COMPLETED", "Completed"
        ARCHIVED = "ARCHIVED", "Archived"

    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="productions",
    )

    name = models.CharField(max_length=255)
    code = models.CharField(max_length=50)

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PLANNED,
    )

    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)

    description = models.TextField(blank=True)

    director_name = models.CharField(
        max_length=150,
        blank=True,
    )

    producer_name = models.CharField(
        max_length=150,
        blank=True,
    )

    cast = models.TextField(
        blank=True,
        help_text="Cast names separated by commas.",
    )

    crew = models.TextField(
        blank=True,
        help_text="Crew names separated by commas.",
    )

    total_budget = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        null=True,
        blank=True,
        help_text=(
            "Overall estimated budget for the entire production. "
            "Department allocations, actual expenses, and payments "
            "are tracked separately."
        ),
    )

    poster = models.ImageField(
        upload_to="productions/posters/",
        null=True,
        blank=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "code"],
                name="unique_production_code_per_organization",
            ),
            
            models.CheckConstraint(
                condition=(
                    Q(end_date__isnull=True)
                    | Q(end_date__gte=F("start_date"))
                ),
                name="production_end_date_after_start_date",
            ),
            # Enforce non-negative budgets at the database level so direct ORM
            # or Django Admin writes cannot save a negative total_budget.
            # NULL remains allowed because total_budget is optional.
            models.CheckConstraint(
                condition=(
                    Q(total_budget__isnull=True)
                    | Q(total_budget__gte=0)
                ),
                name="production_total_budget_non_negative",
            ),
        ]

        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} ({self.code})"