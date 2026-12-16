import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useOutletContext } from "react-router-dom";
import { AlertCircle, Clapperboard, RefreshCw, Wallet } from "lucide-react";

import AddCustomDepartmentModal from "../../components/budgets/AddCustomDepartmentModal";
import BudgetDepartmentList from "../../components/budgets/BudgetDepartmentList";
import BudgetDepartmentToolbar from "../../components/budgets/BudgetDepartmentToolbar";
import BudgetReadOnlyBanner from "../../components/budgets/BudgetReadOnlyBanner";
import BudgetSaveConfirmModal from "../../components/budgets/BudgetSaveConfirmModal";
import BudgetSummaryCards from "../../components/budgets/BudgetSummaryCards";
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

function BudgetDashboardContent({ selectedProduction, userRole }) {
  const productionId = selectedProduction.id;
  const canEditByRole = userRole === "OWNER" || userRole === "MANAGER";

  const [isSaving, setIsSaving] = useState(false);
  const [saveError, setSaveError] = useState("");
  const [isSaveConfirmOpen, setIsSaveConfirmOpen] = useState(false);
  const [isManageModalOpen, setIsManageModalOpen] = useState(false);
  const [isCustomModalOpen, setIsCustomModalOpen] = useState(false);
  const [toast, setToast] = useState(null);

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

  const effectiveStatus =
    summary?.production_status || selectedProduction?.status || "";

  const isStatusReadOnly =
    Boolean(summary?.is_read_only) ||
    effectiveStatus === "COMPLETED" ||
    effectiveStatus === "ARCHIVED";

  const isReadOnly = !canEditByRole || isStatusReadOnly;
  const isAllocationEditable = !isReadOnly && isBudgetConfigured;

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
      !isBudgetConfigured ||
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
      !isBudgetConfigured ||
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

      // Keep the confirmation dialog open.
      // Preserve draft values so the user can retry.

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

  const handleCreateCustomDepartment = async (
    departmentName,
    description = ""
  ) => {
    const created = await createCustomDepartment(
      productionId,
      departmentName,
      description
    );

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
    <div className="mx-auto w-full max-w-[1440px] space-y-6 pb-8">
      {/* Production Header */}
      <div className="flex items-center justify-between gap-3 border-b border-border pb-4 sm:pb-5">
        <div className="flex min-w-0 flex-1 items-center gap-3">
          <div
            className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-primary/15 bg-primary/10 text-primary sm:h-12 sm:w-12"
            aria-hidden="true"
          >
            <Wallet size={22} strokeWidth={1.8} />
          </div>

          <div className="min-w-0">
            <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-muted-foreground sm:text-[11px]">
              Production Budget
            </p>

            <h1 className="mt-0.5 truncate text-lg font-bold leading-tight tracking-tight text-foreground sm:text-2xl">
              {summary?.production_name || selectedProduction.name}
            </h1>

            <p className="mt-1 font-mono text-[11px] tracking-wide text-muted-foreground">
              {summary?.production_code || selectedProduction.code}
            </p>
          </div>
        </div>

        <button
          type="button"
          disabled={isLoading || isSaving || isDirty}
          onClick={refreshOverview}
          title={
            isDirty
              ? "Save or cancel unsaved changes before refreshing"
              : "Refresh budget overview"
          }
          aria-label="Refresh budget overview"
          className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-border bg-background text-foreground transition-colors hover:bg-accent disabled:cursor-not-allowed disabled:opacity-50 sm:h-9 sm:w-auto sm:gap-2 sm:px-3.5"
        >
          <RefreshCw
            size={15}
            className={isLoading ? "animate-spin" : ""}
          />

          <span className="hidden text-sm font-medium sm:inline">
            Refresh
          </span>
        </button>
      </div>

      {/* Loading State */}
      {isLoading && !overview && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            {[1, 2, 3].map((idx) => (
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
        <div className="rounded-2xl border border-destructive/30 bg-card p-6">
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

              <p className="mt-1 text-sm text-muted-foreground">
                {loadError}
              </p>

              <button
                type="button"
                onClick={refreshOverview}
                className="mt-3 inline-flex h-8 items-center rounded-lg border border-border px-3 text-xs font-medium hover:bg-accent"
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
          {/* Existing three summary cards remain unchanged. */}
          <BudgetSummaryCards
            isBudgetConfigured={isBudgetConfigured}
            totalBudgetPaise={totalBudgetPaise}
            liveTotalAllocatedPaise={liveTotalAllocatedPaise}
            liveUnallocatedPaise={liveUnallocatedPaise}
            isOverBudget={isOverBudget}
          />

          <BudgetReadOnlyBanner
            productionId={productionId}
            effectiveStatus={effectiveStatus}
            userRole={userRole}
            canEditByRole={canEditByRole}
            isStatusReadOnly={isStatusReadOnly}
            isReadOnly={isReadOnly}
            isBudgetConfigured={isBudgetConfigured}
            isOverBudget={isOverBudget}
            excessPaise={excessPaise}
            saveError={saveError}
          />

          <section className="space-y-4">
            <BudgetDepartmentToolbar
              searchQuery={searchQuery}
              onSearchChange={setSearchQuery}
              filterMode={filterMode}
              onFilterChange={setFilterMode}
              totalDeptCount={totalDeptCount}
              allocatedCount={allocatedCountAll}
              unallocatedCount={unallocatedCountAll}
              isReadOnly={isReadOnly}
              isDirty={isDirty}
              dirtyCount={dirtyItems.length}
              hasInputErrors={hasInputErrors}
              isOverBudget={isOverBudget}
              excessPaise={excessPaise}
              isBudgetConfigured={isBudgetConfigured}
              isSaving={isSaving}
              onOpenManageModal={() => setIsManageModalOpen(true)}
              onOpenCustomModal={() => setIsCustomModalOpen(true)}
              onCancel={handleCancelChanges}
              onSave={handleRequestSaveChanges}
            />

            <BudgetDepartmentList
              allocatedRows={allocatedRows}
              unallocatedRows={unallocatedRows}
              inactivePreservedRows={inactivePreservedRows}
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
        productionName={summary?.production_name || selectedProduction.name}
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

      {/* Manage Departments Modal */}
      <ManageDepartmentsModal
        isOpen={isManageModalOpen}
        productionId={productionId}
        productionName={summary?.production_name || selectedProduction.name}
        onClose={() => setIsManageModalOpen(false)}
        onDepartmentMutated={handleDepartmentsMutated}
        onNotify={handleManageNotify}
      />

      {/* Custom Department Modal */}
      <AddCustomDepartmentModal
        isOpen={isCustomModalOpen}
        productionId={productionId}
        productionName={summary?.production_name || selectedProduction.name}
        existingDepartmentNames={existingDepartmentNames}
        onClose={() => setIsCustomModalOpen(false)}
        onCreate={handleCreateCustomDepartment}
      />

      <ProductionToast
        toast={toast}
        onDismiss={() => setToast(null)}
      />
    </div>
  );
}

export default function BudgetDashboard() {
  const { selectedProduction } = useOutletContext() || {};
  const { organization } = useAuth();

  const userRole = organization?.role || "";

  if (!selectedProduction) {
    return (
      <div className="mx-auto max-w-4xl py-10">
        <div className="rounded-2xl border border-border bg-card p-8 text-center shadow-xs">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-muted text-muted-foreground">
            <Clapperboard size={22} />
          </div>

          <h1 className="mt-4 text-lg font-semibold">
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
    />
  );
}