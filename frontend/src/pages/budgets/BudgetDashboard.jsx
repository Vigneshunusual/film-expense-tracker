import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useOutletContext } from "react-router-dom";
import {
  AlertCircle,
  ChevronRight,
  Clapperboard,
  Plus,
  RefreshCw,
  SlidersHorizontal,
} from "lucide-react";

import AddCustomDepartmentModal from "../../components/budgets/AddCustomDepartmentModal";
import BudgetDepartmentList from "../../components/budgets/BudgetDepartmentList";
import BudgetDepartmentToolbar from "../../components/budgets/BudgetDepartmentToolbar";
import BudgetReadOnlyBanner from "../../components/budgets/BudgetReadOnlyBanner";
import BudgetSaveConfirmModal from "../../components/budgets/BudgetSaveConfirmModal";
import BudgetSummaryCards from "../../components/budgets/BudgetSummaryCards";
import BudgetUtilizationCard from "../../components/budgets/BudgetUtilizationCard";
import ManageDepartmentsModal from "../../components/budgets/ManageDepartmentsModal";
import ProductionToast from "../../components/productions/shared/ProductionToast";

import { useAuth } from "../../context/AuthContext";
import useBudgetDraft, {
  getDepartmentRowKey,
} from "../../hooks/budgets/useBudgetDraft";
import useBudgetOverview from "../../hooks/budgets/useBudgetOverview";

import {
  createCustomDepartment,
  getProductionBudgetOverview,
  saveProductionBudgets,
} from "../../services/budgetService";

import { extractApiErrorMessage } from "../../utils/productionUtils";

function BudgetDashboardContent({ selectedProduction, userRole, authLoading }) {
  const productionId = selectedProduction.id;
  const canViewByRole =
    userRole === "OWNER" ||
    userRole === "MANAGER" ||
    userRole === "ACCOUNTANT";
  const canEditByRole = userRole === "OWNER" || userRole === "MANAGER";

  const [isSaving, setIsSaving] = useState(false);
  const [saveError, setSaveError] = useState("");
  const [isSaveConfirmOpen, setIsSaveConfirmOpen] = useState(false);
  const [isManageModalOpen, setIsManageModalOpen] = useState(false);
  const [isCustomModalOpen, setIsCustomModalOpen] = useState(false);
  const [toast, setToast] = useState(null);
  const [viewMode, setViewMode] = useState("table");
  const [sortMode, setSortMode] = useState("highest");

  const onOverviewLoadedRef = useRef(null);
  const isMountedRef = useRef(true);
  const isSavingRef = useRef(false);
  const manageSyncControllerRef = useRef(null);

  useEffect(() => {
    isMountedRef.current = true;

    return () => {
      isMountedRef.current = false;
      manageSyncControllerRef.current?.abort();
    };
  }, []);

  const handleOverviewLoaded = useCallback((data) => {
    setSaveError("");
    onOverviewLoadedRef.current?.(data);
  }, []);

  const {
    overview,
    setOverview,
    isLoading,
    loadError,
    refreshOverview,
    appendCustomDepartment,
  } = useBudgetOverview(productionId, {
    onOverviewLoaded: handleOverviewLoaded,
  });

  const {
    applyOverviewState,
    registerCustomDepartmentDraft,
    syncDepartmentDraft,
    resetDraft,
    searchQuery,
    setSearchQuery,
    filterMode,
    setFilterMode,
    totalDeptCount,
    allocatedCountAll,
    unallocatedCountAll,
    allocatedRows,
    unallocatedRows,
    inactivePreservedRows,
    isBudgetConfigured,
    totalBudgetPaise,
    liveTotalAllocatedPaise,
    liveUnallocatedPaise,
    isOverBudget,
    excessPaise,
    dirtyItems,
    isDirty,
    hasInputErrors,
    registerInputRef,
    handleAmountChange,
    handleAmountBlur,
  } = useBudgetDraft(overview);

  useEffect(() => {
    onOverviewLoadedRef.current = applyOverviewState;
  }, [applyOverviewState]);

  const summary = overview?.summary || null;

  const departments = Array.isArray(overview?.departments)
    ? overview.departments
    : [];

  const productionName =
    summary?.production_name || selectedProduction.name || "Selected Production";
  const effectiveStatus =
    summary?.production_status || selectedProduction?.status || "";

  const isStatusReadOnly =
    Boolean(summary?.is_read_only) ||
    effectiveStatus === "COMPLETED" ||
    effectiveStatus === "ARCHIVED";

  const isReadOnly = authLoading
    ? true
    : !canEditByRole || isStatusReadOnly;
  const effectiveIsBudgetConfigured =
    isBudgetConfigured && totalBudgetPaise !== null;
  const isAllocationEditable = !isReadOnly && effectiveIsBudgetConfigured;

  // Active vs Total departments across overview (includes inactive custom/built-in depts from summary)
  const overviewTotalDeptCount =
    typeof summary?.total_department_count === "number"
      ? summary.total_department_count
      : departments.length;
  const overviewActiveDeptCount =
    typeof summary?.active_department_count === "number"
      ? summary.active_department_count
      : totalDeptCount;

  const existingDepartmentNames = departments.map((dept) => dept.name);

  const handleRowAmountChange = useCallback(
    (rowKey, currentEffectivePaise, event) => {
      if (saveError) {
        setSaveError("");
      }

      handleAmountChange(rowKey, currentEffectivePaise, event);
    },
    [saveError, handleAmountChange]
  );

  // Sync only the mutated department when deleted/restored and refresh overview
  // metadata without invoking applyOverviewState(), keeping unrelated drafts intact.
  const handleDepartmentsMutated = useCallback(
    async ({ action, department } = {}) => {
      manageSyncControllerRef.current?.abort();
      const controller = new AbortController();
      manageSyncControllerRef.current = controller;

      try {
        const latestOverview = await getProductionBudgetOverview(productionId, {
          signal: controller.signal,
        });

        if (!isMountedRef.current || controller.signal.aborted) {
          return;
        }

        if (
          latestOverview?.summary?.production_id !== undefined &&
          Number(latestOverview.summary.production_id) !== Number(productionId)
        ) {
          return;
        }

        if ((action === "delete" || action === "restore") && department) {
          const targetKey = getDepartmentRowKey(department);
          const latestRows = Array.isArray(latestOverview?.departments)
            ? latestOverview.departments
            : [];
          const matchedRow = targetKey
            ? latestRows.find(
                (item) => getDepartmentRowKey(item) === targetKey
              )
            : null;
          syncDepartmentDraft(
            matchedRow ?? { ...department, allocated_amount: null }
          );
        }

        setOverview(latestOverview);
      } catch (err) {
        if (
          err?.name === "CanceledError" ||
          err?.code === "ERR_CANCELED" ||
          controller.signal.aborted
        ) {
          return;
        }
        // Keep current overview and unsaved drafts intact if background sync fails.
      }
    },
    [productionId, setOverview, syncDepartmentDraft]
  );

  const handleManageNotify = useCallback((notification) => {
    setToast({
      id: Date.now(),
      type: notification?.type || "info",
      title: notification?.title || "Updated",
      message: notification?.message || "",
    });
  }, []);

  // Discard all unsaved changes and restore the last saved values.
  const handleCancelChanges = () => {
    if (isSavingRef.current) {
      return;
    }

    setIsSaveConfirmOpen(false);
    resetDraft();
    setSaveError("");

    setToast({
      id: Date.now(),
      type: "info",
      title: "Changes discarded",
      message: "Restored department allocations to the last saved values.",
    });
  };

  // Open confirmation dialog without calling the API.
  const handleRequestSaveChanges = () => {
    if (
      dirtyItems.length === 0 ||
      hasInputErrors ||
      isOverBudget ||
      !effectiveIsBudgetConfigured ||
      isSaving ||
      isSavingRef.current
    ) {
      return;
    }

    setIsSaveConfirmOpen(true);
  };

  // Confirm and submit the bulk budget update.
  const handleConfirmSaveChanges = async () => {
    if (
      isSavingRef.current ||
      dirtyItems.length === 0 ||
      hasInputErrors ||
      isOverBudget ||
      !effectiveIsBudgetConfigured ||
      isSaving
    ) {
      return;
    }

    // Synchronous lock prevents rapid duplicate submissions.
    isSavingRef.current = true;

    try {
      setIsSaving(true);
      setSaveError("");

      const updatedOverview = await saveProductionBudgets(
        productionId,
        dirtyItems
      );

      if (!isMountedRef.current) {
        return;
      }

      setOverview(updatedOverview);
      applyOverviewState(updatedOverview);

      // Clear search and reset filters to show all departments after saving.
      setSearchQuery("");
      setFilterMode("all");
      setIsSaveConfirmOpen(false);

      setToast({
        id: Date.now(),
        type: "success",
        title: "Budget saved",
        message: "Department allocations updated successfully.",
      });
    } catch (err) {
      if (!isMountedRef.current) {
        return;
      }

      const message = extractApiErrorMessage(
        err,
        "Unable to save budget allocations."
      );

      setSaveError(message);

      setToast({
        id: Date.now(),
        type: "error",
        title: "Save failed",
        message,
      });
    } finally {
      isSavingRef.current = false;

      if (isMountedRef.current) {
        setIsSaving(false);
      }
    }
  };

  const handleCreateCustomDepartment = async (payload) => {
    const created = await createCustomDepartment(productionId, payload);

    if (!isMountedRef.current) {
      return;
    }

    const newRow = appendCustomDepartment(created);
    registerCustomDepartmentDraft(newRow);

    setToast({
      id: Date.now(),
      type: "success",
      title: "Custom department added",
      message: `${created.name} added to ${
        selectedProduction?.name || "this production"
      }.`,
    });
  };

  return (
    <div className="mx-auto w-full max-w-[1440px] space-y-5 pb-8">
      {/* Header with Breadcrumb & Primary Actions */}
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
              className="max-w-[220px] truncate transition-colors hover:text-foreground"
            >
              {productionName}
            </Link>
            <ChevronRight size={13} className="shrink-0" />
            <span className="text-foreground">Budget</span>
          </nav>

          <div className="mt-1 flex flex-wrap items-center gap-2.5">
            <h1 className="truncate text-2xl font-bold tracking-tight text-foreground">
              Budget – {productionName}
            </h1>
            {(summary?.production_code || selectedProduction?.code) && (
              <span className="rounded-md border border-border bg-card px-2 py-0.5 font-mono text-[11px] font-medium text-muted-foreground">
                {summary?.production_code || selectedProduction.code}
              </span>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {(canViewByRole || authLoading) && (
            <button
              type="button"
              disabled={isSaving || authLoading}
              onClick={() => setIsManageModalOpen(true)}
              className="inline-flex h-10 items-center justify-center gap-2 rounded-xl border border-border bg-card px-4 text-sm font-medium text-foreground shadow-xs transition-colors hover:bg-accent disabled:opacity-50"
            >
              <SlidersHorizontal size={15} className="text-muted-foreground" />
              Manage Departments
            </button>
          )}

          {!isReadOnly && (
            <button
              type="button"
              disabled={isSaving}
              onClick={() => setIsCustomModalOpen(true)}
              className="inline-flex h-10 items-center justify-center gap-1.5 rounded-xl border border-border bg-card px-4 text-sm font-medium text-foreground shadow-xs transition-colors hover:bg-accent disabled:opacity-50"
            >
              <Plus size={16} />
              Custom Department
            </button>
          )}

          <button
            type="button"
            disabled={isLoading || isSaving || isDirty}
            onClick={() => refreshOverview()}
            title={
              isDirty
                ? "Save or cancel unsaved changes before refreshing"
                : "Refresh budget overview"
            }
            aria-label="Refresh budget overview"
            className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-border bg-card text-foreground shadow-xs transition-colors hover:bg-accent disabled:cursor-not-allowed disabled:opacity-50"
          >
            <RefreshCw
              size={15}
              className={isLoading ? "animate-spin" : ""}
            />
          </button>
        </div>
      </header>

      {/* Loading State */}
      {isLoading && !overview && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {[1, 2, 3, 4].map((idx) => (
              <div
                key={idx}
                className="h-24 animate-pulse rounded-2xl border border-border bg-card p-5"
              />
            ))}
          </div>

          <div className="h-64 animate-pulse rounded-2xl border border-border bg-card" />
        </div>
      )}

      {/* Load / Refresh Error State */}
      {!isLoading && loadError && (
        <div className="rounded-2xl border border-destructive/30 bg-card p-6 shadow-xs">
          <div className="flex items-start gap-3">
            <AlertCircle
              size={20}
              className="mt-0.5 shrink-0 text-destructive"
            />

            <div>
              <h2 className="text-sm font-semibold text-destructive">
                {overview
                  ? "Unable to refresh budget overview"
                  : "Failed to load budget overview"}
              </h2>

              <p className="mt-1 text-sm text-muted-foreground">{loadError}</p>

              <button
                type="button"
                onClick={() => refreshOverview()}
                className="mt-3 inline-flex h-8 items-center rounded-lg border border-border bg-background px-3 text-xs font-medium text-foreground hover:bg-accent"
              >
                Try Again
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Main Dashboard */}
      {overview && (
        <>
          {/* 4 Summary Cards */}
          <BudgetSummaryCards
            isBudgetConfigured={effectiveIsBudgetConfigured}
            totalBudgetPaise={totalBudgetPaise}
            liveTotalAllocatedPaise={liveTotalAllocatedPaise}
            liveUnallocatedPaise={liveUnallocatedPaise}
            isOverBudget={isOverBudget}
            totalDeptCount={overviewTotalDeptCount}
            activeDeptCount={overviewActiveDeptCount}
            allocatedDeptCount={allocatedCountAll}
            unallocatedDeptCount={unallocatedCountAll}
          />

          {/* Budget Utilization Section (Donut + Budget Summary) */}
          <BudgetUtilizationCard
            isBudgetConfigured={effectiveIsBudgetConfigured}
            totalBudgetPaise={totalBudgetPaise}
            liveTotalAllocatedPaise={liveTotalAllocatedPaise}
            liveUnallocatedPaise={liveUnallocatedPaise}
            isOverBudget={isOverBudget}
            activeDeptCount={overviewActiveDeptCount}
            totalDeptCount={overviewTotalDeptCount}
          />

          {!authLoading && (
            <BudgetReadOnlyBanner
              productionId={productionId}
              effectiveStatus={effectiveStatus}
              userRole={userRole}
              canEditByRole={canEditByRole}
              isStatusReadOnly={isStatusReadOnly}
              isReadOnly={isReadOnly}
              isBudgetConfigured={effectiveIsBudgetConfigured}
              isOverBudget={isOverBudget}
              excessPaise={excessPaise}
              saveError={saveError}
            />
          )}

          <section className="rounded-2xl border border-border bg-card shadow-xs">
            <BudgetDepartmentToolbar
              searchQuery={searchQuery}
              onSearchChange={setSearchQuery}
              filterMode={filterMode}
              onFilterChange={setFilterMode}
              sortMode={sortMode}
              onSortChange={setSortMode}
              viewMode={viewMode}
              onViewModeChange={setViewMode}
              totalDeptCount={totalDeptCount}
              allocatedCount={allocatedCountAll}
              unallocatedCount={unallocatedCountAll}
              isReadOnly={isReadOnly}
              isDirty={isDirty}
              dirtyCount={dirtyItems.length}
              hasInputErrors={hasInputErrors}
              isOverBudget={isOverBudget}
              excessPaise={excessPaise}
              isBudgetConfigured={effectiveIsBudgetConfigured}
              isSaving={isSaving}
              onCancel={handleCancelChanges}
              onSave={handleRequestSaveChanges}
            />

            <BudgetDepartmentList
              allocatedRows={allocatedRows}
              unallocatedRows={unallocatedRows}
              inactivePreservedRows={inactivePreservedRows}
              liveTotalAllocatedPaise={liveTotalAllocatedPaise}
              sortMode={sortMode}
              viewMode={viewMode}
              searchQuery={searchQuery}
              filterMode={filterMode}
              isAllocationEditable={isAllocationEditable}
              isSaving={isSaving}
              registerInputRef={registerInputRef}
              onAmountChange={handleRowAmountChange}
              onAmountBlur={handleAmountBlur}
            />
          </section>
        </>
      )}

      {/* Save Confirmation Modal */}
      <BudgetSaveConfirmModal
        isOpen={isSaveConfirmOpen}
        modifiedCount={dirtyItems.length}
        projectedTotalPaise={liveTotalAllocatedPaise}
        isSaving={isSaving}
        onConfirm={handleConfirmSaveChanges}
        onCancel={() => {
          if (!isSavingRef.current) {
            setIsSaveConfirmOpen(false);
          }
        }}
      />

      {/* Manage Departments Modal (Preserved Simple Dropdown Workflow) */}
      <ManageDepartmentsModal
        isOpen={isManageModalOpen}
        productionId={productionId}
        productionName={productionName}
        isReadOnly={isReadOnly}
        onClose={() => setIsManageModalOpen(false)}
        onDepartmentMutated={handleDepartmentsMutated}
        onNotify={handleManageNotify}
      />

      {/* Custom Department Modal */}
      <AddCustomDepartmentModal
        isOpen={isCustomModalOpen}
        productionId={productionId}
        productionName={productionName}
        existingDepartmentNames={existingDepartmentNames}
        isBudgetConfigured={effectiveIsBudgetConfigured}
        availableBudgetPaise={liveUnallocatedPaise}
        onClose={() => setIsCustomModalOpen(false)}
        onCreate={handleCreateCustomDepartment}
      />

      <ProductionToast toast={toast} onDismiss={() => setToast(null)} />
    </div>
  );
}

export default function BudgetDashboard() {
  const { selectedProduction } = useOutletContext() || {};
  const { organization, loading: authLoading } = useAuth();

  const userRole = organization?.role || "";

  if (!selectedProduction) {
    return (
      <div className="mx-auto max-w-4xl py-10">
        <div className="rounded-2xl border border-border bg-card p-8 text-center text-card-foreground shadow-xs">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-muted text-muted-foreground">
            <Clapperboard size={22} />
          </div>

          <h1 className="mt-4 text-lg font-semibold text-foreground">
            No Production Selected
          </h1>

          <p className="mt-1.5 text-sm text-muted-foreground">
            Select or create a production in Productions first to manage
            department budgets.
          </p>

          <Link
            to="/productions"
            className="mt-5 inline-flex h-9 items-center justify-center rounded-xl bg-primary px-4 text-sm font-medium text-primary-foreground transition-opacity hover:opacity-90"
          >
            Go to Productions
          </Link>
        </div>
      </div>
    );
  }

  return (
    <BudgetDashboardContent
      key={selectedProduction.id}
      selectedProduction={selectedProduction}
      userRole={userRole}
      authLoading={authLoading}
    />
  );
}