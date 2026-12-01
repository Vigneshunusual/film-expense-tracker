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

    # Production profile fields
    description = models.TextField(blank=True)
    director_name = models.CharField(max_length=150, blank=True)
    producer_name = models.CharField(max_length=150, blank=True)

    total_budget = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        null=True,
        blank=True,
        help_text=(
        "Overall estimated budget for the entire production. "
        "Department allocations, actual expenses, and payments "
        "are tracked separately."),
    )

    # Legacy field retained temporarily.
    # New Cast & Crew records use ProductionPerson.
    cast_members = models.TextField(
        blank=True,
        help_text="Legacy field. Use the Cast & Crew section instead.",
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
        ]

        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} ({self.code})"


class ProductionPerson(models.Model):   

    class Category(models.TextChoices): #
        CAST = "CAST", "Cast"
        CREW = "CREW", "Crew"

    production = models.ForeignKey(    ##	Which film this person belongs to
        Production,
        on_delete=models.CASCADE,
        related_name="people",
    )

    category = models.CharField(           #CAST or CREW
        max_length=10,
        choices=Category.choices,
    )

    role = models.CharField(max_length=100)  #	Hero, Heroine, Comedian, Music Director, etc.
    name = models.CharField(max_length=150)  #	Person's name

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["category", "role", "name"]

        indexes = [
            models.Index(
                fields=["production", "category"],
                name="prod_person_category_idx",
            ),
        ]

    def __str__(self):
        return f"{self.role}: {self.name}"