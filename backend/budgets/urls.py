from django.urls import path

from .views import (
    DepartmentBudgetDetailView,
    DepartmentBudgetListCreateView,
    DepartmentBudgetRestoreView,
    ProductionBudgetOverviewView,
    SubcategoryBudgetCreateView,
    SubcategoryBudgetDetailView,
    SubcategoryBudgetRestoreView,
)

urlpatterns = [
    path(
        "",
        ProductionBudgetOverviewView.as_view(),
        name="production-budget-overview",
    ),
    path(
        "departments/",
        DepartmentBudgetListCreateView.as_view(),
        name="department-budget-list-create",
    ),
    path(
        "<int:department_id>/",
        DepartmentBudgetDetailView.as_view(),
        name="department-budget-detail",
    ),
    path(
        "<int:department_id>/restore/",
        DepartmentBudgetRestoreView.as_view(),
        name="department-budget-restore",
    ),
    path(
        "<int:department_id>/subcategories/",
        SubcategoryBudgetCreateView.as_view(),
        name="subcategory-budget-create",
    ),
    path(
        "<int:department_id>/subcategories/<int:subcategory_id>/",
        SubcategoryBudgetDetailView.as_view(),
        name="subcategory-budget-detail",
    ),
    path(
        "<int:department_id>/subcategories/<int:subcategory_id>/restore/",
        SubcategoryBudgetRestoreView.as_view(),
        name="subcategory-budget-restore",
    ),
]