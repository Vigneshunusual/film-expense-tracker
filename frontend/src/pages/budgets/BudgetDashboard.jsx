import { useCallback, useMemo, useState } from "react";
import {
  AlertCircle,
  ChevronRight,
  Clapperboard,
  Plus,
  RefreshCw,
  Settings2,
} from "lucide-react";
import { Link, useNavigate, useOutletContext } from "react-router-dom";

import AddCustomDepartmentModal from "../../components/budgets/AddCustomDepartmentModal";
import BudgetDepartmentList from "../../components/budgets/BudgetDepartmentList";
import BudgetReadOnlyBanner from "../../components/budgets/BudgetReadOnlyBanner";
import BudgetSummaryCards from "../../components/budgets/BudgetSummaryCards";
import BudgetUtilizationCard from "../../components/budgets/BudgetUtilizationCard";
import DepartmentAllocationPanel from "../../components/budgets/DepartmentAllocationPanel";
import ManageDepartmentsModal from "../../components/budgets/ManageDepartmentsModal";
import SelectDepartmentModal from "../../components/budgets/SelectDepartmentModal";
import ProductionToast from "../../components/productions/shared/ProductionToast";
import { useAuth } from "../../context/AuthContext";
import { getDepartmentRowKey } from "../../hooks/budgets/useBudgetDraft";
import useBudgetOverview from "../../hooks/budgets/useBudgetOverview";
import {
  createCustomDepartment,
  saveProductionBudgets,
} from "../../services/budgetService";
import { parseAmountToPaise } from "../../utils/budgetUtils";

function getIdentityKey(dept) {
  if (!dept) {
    return null;
  }
  if (dept.is_custom && dept.custom_department_id != null) {
    return `CD:${dept.custom_department_id}`;
  }
  if (!dept.is_custom && dept.department_template_id != null) {
    return `TP:${dept.department_template_id}`;
  }
  return getDepartmentRowKey(dept);
}

/**
 * Budget Module Dashboard matching Phase 4 UI/UX:
 * - Authentic organization role resolved via AuthContext
 * - Compact executive KPI strip + Utilization progress bar
 * - Primary focus on 4-column Department Allocation table + right-side Allocation panel
 */
export default function BudgetDashboard() {
  const navigate = useNavigate();
  const outletContext = useOutletContext() || {};
  const { selectedProduction } = outletContext;
  const { organization, loading: authLoading } = useAuth();

  const productionId = selectedProduction?.id ?? null;
  const userRole = organization?.role || "";
  const canViewByRole =
    userRole === "OWNER" ||
    userRole === "MANAGER" ||
    userRole === "ACCOUNTANT";
  const canEditByRole = userRole === "OWNER" || userRole === "MANAGER";

  const {
    overview,
    setOverview,
    isLoading,
    loadError,
    refreshOverview,
    appendCustomDepartment,
  } = useBudgetOverview(productionId);

  const [searchState, setSearchState] = useState({ productionId, value: "" });
  const [filterState, setFilterState] = useState({
    productionId,
    value: "ALL",
  });
  const [selectedDeptState, setSelectedDeptState] = useState(null);

  const searchQuery =
    searchState.productionId === productionId ? searchState.value : "";
  const setSearchQuery = useCallback(
    (value) => setSearchState({ productionId, value }),
    [productionId]
  );

  const allocationFilter =
    filterState.productionId === productionId ? filterState.value : "ALL";
  const setAllocationFilter = useCallback(
    (value) => setFilterState({ productionId, value }),
    [productionId]
  );

  const selectedDepartment =
    selectedDeptState?.productionId === productionId
      ? selectedDeptState.department
      : null;
  const setSelectedDepartment = useCallback(
    (department) =>
      setSelectedDeptState(
        department ? { productionId, department } : null
      ),
    [productionId]
  );

  const [isSelectModalOpen, setIsSelectModalOpen] = useState(false);
  const [isManageModalOpen, setIsManageModalOpen] = useState(false);
  const [isAddCustomModalOpen, setIsAddCustomModalOpen] = useState(false);
  const [selectCreatedAfterCustom, setSelectCreatedAfterCustom] =
    useState(false);
  const [manageRefreshKey, setManageRefreshKey] = useState(0);
  const [toast, setToast] = useState(null);

  // Ignore overview belonging to a previously selected production while loading
  const activeOverview =
    overview &&
    (overview.summary?.production_id == null ||
      Number(overview.summary.production_id) === Number(productionId))
      ? overview
      : null;

  const isEffectiveLoading =
    isLoading || (Boolean(productionId) && activeOverview === null && !loadError);

  const summary = activeOverview?.summary || null;
  const departments = useMemo(
    () =>
      Array.isArray(activeOverview?.departments)
        ? activeOverview.departments
        : [],
    [activeOverview]
  );

  const productionName =
    summary?.production_name || selectedProduction?.name || "Selected Production";
  const productionStatus =
    summary?.production_status || selectedProduction?.status || "PLANNED";

  const isProductionReadOnly = Boolean(
    summary?.is_read_only ||
      selectedProduction?.is_read_only ||
      productionStatus === "COMPLETED" ||
      productionStatus === "ARCHIVED"
  );

  const isReadOnly = authLoading
    ? true
    : !canEditByRole || isProductionReadOnly;

  const readOnlyReason = isProductionReadOnly
    ? `Production is ${productionStatus.toLowerCase()}. Budget edits are locked.`
    : authLoading
      ? ""
      : userRole === "ACCOUNTANT"
        ? "Signed in as Accountant (view-only). Only Owners and Managers can modify budget allocations."
        : !canEditByRole
          ? `Signed in as ${userRole || "Member"}. Only Owners and Managers can modify budget allocations.`
          : "";

  const totalBudgetPaise = useMemo(
    () =>
      summary?.total_budget != null
        ? parseAmountToPaise(summary.total_budget)
        : null,
    [summary]
  );

  // Keep total_budget and configuration status aligned strictly with backend summary
  const isBudgetConfigured = useMemo(() => {
    if (!summary) {
      return false;
    }
    const hasParsedBudget = typeof totalBudgetPaise === "bigint";
    if (!hasParsedBudget) {
      return false;
    }
    if (typeof summary.is_budget_configured === "boolean") {
      return summary.is_budget_configured || totalBudgetPaise >= 0n;
    }
    return true;
  }, [summary, totalBudgetPaise]);

  const totalAllocatedPaise = useMemo(
    () => parseAmountToPaise(summary?.total_allocated) ?? 0n,
    [summary]
  );

  const unallocatedPaise = useMemo(() => {
    if (typeof totalBudgetPaise !== "bigint") {
      return null;
    }
    return totalBudgetPaise - totalAllocatedPaise;
  }, [totalBudgetPaise, totalAllocatedPaise]);

  const sortedDepartments = useMemo(() => {
    return [...departments].sort((a, b) => {
      const aInactive =
        a.is_department_active === false || a.is_active === false;
      const bInactive =
        b.is_department_active === false || b.is_active === false;
      if (aInactive !== bInactive) {
        return aInactive ? 1 : -1;
      }
      const sortDiff = (a.sort_order ?? 999) - (b.sort_order ?? 999);
      if (sortDiff !== 0) {
        return sortDiff;
      }
      return (a.name || "").localeCompare(b.name || "");
    });
  }, [departments]);

  const filteredDepartments = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();

    return sortedDepartments.filter((dept) => {
      const amountPaise = parseAmountToPaise(dept.allocated_amount) ?? 0n;
      const hasBudget =
        dept.department_budget_id !== null &&
        dept.department_budget_id !== undefined &&
        amountPaise > 0n;

      if (allocationFilter === "ALLOCATED" && !hasBudget) {
        return false;
      }
      if (allocationFilter === "UNALLOCATED" && hasBudget) {
        return false;
      }
      if (query && !(dept.name || "").toLowerCase().includes(query)) {
        return false;
      }
      return true;
    });
  }, [sortedDepartments, allocationFilter, searchQuery]);

  // Keep selectedDepartment synchronized when overview reloads
  const activeSelectedDepartment = useMemo(() => {
    if (!selectedDepartment) {
      return null;
    }

    const selectedIdentity = getIdentityKey(selectedDepartment);
    const updatedMatch = departments.find(
      (dept) => getIdentityKey(dept) === selectedIdentity
    );

    return updatedMatch || selectedDepartment;
  }, [selectedDepartment, departments]);

  const selectedRowKey = useMemo(
    () =>
      activeSelectedDepartment
        ? getDepartmentRowKey(activeSelectedDepartment)
        : null,
    [activeSelectedDepartment]
  );

  const showToast = useCallback((type, title, message) => {
    setToast({ type, title, message });
  }, []);

  const handleSaveSingleAllocation = async (payloadItem, dept) => {
    const updatedOverview = await saveProductionBudgets(productionId, [
      payloadItem,
    ]);

    if (updatedOverview?.summary) {
      setOverview(updatedOverview);
    }

    const nextOverview =
      updatedOverview?.summary
        ? updatedOverview
        : await refreshOverview({ silent: true });

    const nextDepartments = Array.isArray(nextOverview?.departments)
      ? nextOverview.departments
      : [];

    const targetIdentity = getIdentityKey(dept);
    const refreshedMatch = nextDepartments.find(
      (item) => getIdentityKey(item) === targetIdentity
    );

    if (refreshedMatch) {
      setSelectedDepartment(refreshedMatch);
    }

    showToast(
      "success",
      "Allocation saved",
      `Budget updated for ${dept.name}.`
    );
  };

  const handleCreateCustomDepartment = async (trimmedName) => {
    const created = await createCustomDepartment(productionId, trimmedName);
    appendCustomDepartment(created);
    setManageRefreshKey((prev) => prev + 1);

    if (selectCreatedAfterCustom) {
      setSelectedDepartment(created);
      setSelectCreatedAfterCustom(false);
    }

    showToast(
      "success",
      "Custom department created",
      `${created?.name || trimmedName} is now available in Budget and Schedule.`
    );

    await refreshOverview({ silent: true });
  };

  // No production selected via global Project Switcher
  if (!productionId) {
    return (
      <div className="mx-auto max-w-4xl py-12 text-center">
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-violet-500/12 text-violet-600 dark:text-violet-400">
          <Clapperboard size={24} />
        </div>
        <h1 className="mt-4 text-lg font-semibold text-foreground">
          Select a production to view its budget
        </h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Use the global Project Switcher in the top bar or choose a production
          from Productions.
        </p>
        <button
          type="button"
          onClick={() => navigate("/productions")}
          className="mt-5 inline-flex h-9 items-center justify-center rounded-xl bg-violet-600 px-4 text-sm font-medium text-white transition-colors hover:bg-violet-700"
        >
          Go to Productions
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-4 pb-10">
      <ProductionToast
        toast={toast}
        onDismiss={() => setToast(null)}
        duration={2600}
      />

      {/* Header & Breadcrumb */}
      <header className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div className="min-w-0">
          <nav
            aria-label="Breadcrumb"
            className="flex flex-wrap items-center gap-1.5 text-xs font-medium text-muted-foreground"
          >
            <Link
              to="/productions"
              className="transition-colors hover:text-foreground"
            >
              Productions
            </Link>
            <ChevronRight size={13} className="shrink-0" />
            <Link
              to={`/productions/${productionId}`}
              className="max-w-[200px] truncate transition-colors hover:text-foreground"
            >
              {productionName}
            </Link>
            <ChevronRight size={13} className="shrink-0" />
            <span className="text-foreground">Budget</span>
          </nav>

          <h1 className="mt-1 truncate text-2xl font-bold tracking-tight text-foreground">
            Budget – {productionName}
          </h1>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            disabled={!canViewByRole && !authLoading}
            onClick={() => setIsManageModalOpen(true)}
            className="inline-flex h-9 items-center justify-center gap-2 rounded-xl border border-border bg-card px-3.5 text-xs font-semibold text-foreground shadow-xs transition-colors hover:bg-accent disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Settings2 size={15} className="text-muted-foreground" />
            Manage Departments
          </button>

          <button
            type="button"
            disabled={isReadOnly || !isBudgetConfigured || isEffectiveLoading}
            onClick={() => setIsSelectModalOpen(true)}
            className="inline-flex h-9 items-center justify-center gap-1.5 rounded-xl bg-violet-600 px-4 text-xs font-semibold text-white shadow-xs transition-colors hover:bg-violet-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Plus size={15} />
            Add Department
          </button>
        </div>
      </header>

      {/* Read-only notice (shown once auth role resolves) */}
      {!authLoading && isReadOnly && readOnlyReason && (
        <BudgetReadOnlyBanner
          reason={readOnlyReason}
          isProductionReadOnly={isProductionReadOnly}
          productionStatus={productionStatus}
        />
      )}

      {/* Error State */}
      {loadError && !isEffectiveLoading && (
        <div className="flex flex-col gap-3 rounded-2xl border border-destructive/30 bg-destructive/10 px-5 py-4 text-sm text-destructive sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-2.5">
            <AlertCircle size={17} className="shrink-0" />
            <span>{loadError}</span>
          </div>

          <button
            type="button"
            onClick={() => refreshOverview()}
            className="inline-flex h-8 items-center justify-center gap-1.5 self-start rounded-xl border border-destructive/30 bg-background px-3 text-xs font-medium text-destructive transition-colors hover:bg-destructive/10 sm:self-auto"
          >
            <RefreshCw size={13} />
            Retry
          </button>
        </div>
      )}

      {/* Unconfigured Total Budget Banner */}
      {!isEffectiveLoading && summary && !isBudgetConfigured && (
        <div className="flex flex-col gap-3 rounded-2xl border border-violet-500/25 bg-violet-500/[0.06] px-5 py-3.5 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-sm font-semibold text-foreground">
              Total Production Budget not configured
            </h2>
            <p className="mt-0.5 text-xs text-muted-foreground">
              Configure the total production budget in Production details before
              allocating funds across departments.
            </p>
          </div>

          {canEditByRole && !isProductionReadOnly && (
            <button
              type="button"
              onClick={() => navigate(`/productions/${productionId}`)}
              className="inline-flex h-9 shrink-0 items-center justify-center rounded-xl bg-violet-600 px-4 text-xs font-semibold text-white transition-colors hover:bg-violet-700"
            >
              Configure Production Budget
            </button>
          )}
        </div>
      )}

      {/* Main Split Workspace (Compact summary above primary Department Allocation table + right-side Allocation Panel) */}
      <div className="flex flex-col gap-4 xl:flex-row xl:items-start">
        <div className="min-w-0 flex-1 space-y-4">
          <BudgetSummaryCards
            totalBudgetPaise={totalBudgetPaise}
            totalAllocatedPaise={totalAllocatedPaise}
            unallocatedPaise={unallocatedPaise}
            departmentCount={summary?.department_count ?? 0}
          />

          <BudgetUtilizationCard
            totalBudgetPaise={totalBudgetPaise}
            totalAllocatedPaise={totalAllocatedPaise}
            unallocatedPaise={unallocatedPaise}
          />

          <BudgetDepartmentList
            rows={filteredDepartments}
            totalDepartmentCount={sortedDepartments.length}
            isLoading={isEffectiveLoading}
            searchQuery={searchQuery}
            onSearchChange={setSearchQuery}
            allocationFilter={allocationFilter}
            onFilterChange={setAllocationFilter}
            selectedRowKey={selectedRowKey}
            onSelectRow={(dept) => setSelectedDepartment(dept)}
            onOpenAddDepartment={() => setIsSelectModalOpen(true)}
            canEdit={!isReadOnly && isBudgetConfigured}
          />
        </div>

        {/* Right-Side Department Allocation Panel */}
        <DepartmentAllocationPanel
          department={activeSelectedDepartment}
          summaryTotalBudgetPaise={totalBudgetPaise}
          summaryTotalAllocatedPaise={totalAllocatedPaise}
          canEdit={canEditByRole && isBudgetConfigured}
          isReadOnly={isReadOnly}
          readOnlyReason={readOnlyReason}
          onClose={() => setSelectedDepartment(null)}
          onSave={handleSaveSingleAllocation}
        />
      </div>

      {/* Add Department Picker Modal */}
      <SelectDepartmentModal
        isOpen={isSelectModalOpen}
        productionId={productionId}
        productionName={productionName}
        overviewDepartments={departments}
        canCreateCustom={!isReadOnly}
        onClose={() => setIsSelectModalOpen(false)}
        onSelectDepartment={(dept) => {
          setIsSelectModalOpen(false);
          setSelectedDepartment(dept);
        }}
        onOpenCreateCustom={() => {
          setSelectCreatedAfterCustom(true);
          setIsAddCustomModalOpen(true);
        }}
      />

      {/* Manage Departments Modal (2 Tabs: Built-in + Custom) */}
      <ManageDepartmentsModal
        isOpen={isManageModalOpen}
        productionId={productionId}
        productionName={productionName}
        isReadOnly={isReadOnly}
        readOnlyReason={readOnlyReason}
        refreshKey={manageRefreshKey}
        onOpenCreateCustom={() => {
          setSelectCreatedAfterCustom(false);
          setIsAddCustomModalOpen(true);
        }}
        onClose={() => setIsManageModalOpen(false)}
        onChanged={async () => {
          await refreshOverview({ silent: true });
        }}
        onSuccess={(message) => showToast("success", "Updated", message)}
      />

      {/* Add Custom Department Modal (Name only) */}
      <AddCustomDepartmentModal
        isOpen={isAddCustomModalOpen}
        productionId={productionId}
        productionName={productionName}
        existingDepartmentNames={departments.map((d) => d.name).filter(Boolean)}
        onClose={() => {
          setIsAddCustomModalOpen(false);
          setSelectCreatedAfterCustom(false);
        }}
        onCreate={handleCreateCustomDepartment}
      />
    </div>
  );
}
