import { useCallback, useEffect, useId, useMemo, useState } from "react";
import {
  AlertCircle,
  Building2,
  Loader2,
  Lock,
  Pencil,
  Plus,
  RefreshCw,
  RotateCcw,
  Search,
  Trash2,
  X,
} from "lucide-react";

import ConfirmDialog from "../productions/shared/ConfirmDialog";
import {
  deactivateCustomDepartment,
  listCustomDepartments,
  listProductionDepartments,
  restoreCustomDepartment,
  updateBuiltinDepartmentDescription,
  updateCustomDepartment,
} from "../../services/budgetService";
import {
  extractApiErrorMessage,
  extractApiFieldErrors,
} from "../../utils/productionUtils";

const STATUS_RANK = {
  ACTIVE: 0,
  NOT_ADDED: 1,
  INACTIVE: 2,
};

function getDepartmentBudgetId(dept) {
  return dept?.department_budget_id ?? null;
}

function getDepartmentStatus(dept) {
  if (dept?.status) {
    return dept.status;
  }

  const budgetId = getDepartmentBudgetId(dept);

  if (dept?.is_department_active === false) {
    return "INACTIVE";
  }

  if (dept?.is_custom) {
    return dept?.is_active === false ? "INACTIVE" : "ACTIVE";
  }

  if (budgetId === null) {
    return "NOT_ADDED";
  }

  return dept?.is_active === false ? "INACTIVE" : "ACTIVE";
}

function normalizeListResponse(data, nestedKey) {
  if (Array.isArray(data)) {
    return data;
  }
  if (nestedKey && Array.isArray(data?.[nestedKey])) {
    return data[nestedKey];
  }
  if (Array.isArray(data?.results)) {
    return data.results;
  }
  return [];
}

/**
 * Nested modal for editing a Built-in department's production-specific description.
 */
function EditBuiltinDescriptionModal({
  department,
  productionId,
  onClose,
  onSaved,
}) {
  const titleId = useId();
  const textareaId = useId();
  const [description, setDescription] = useState(
    department?.description || ""
  );
  const [error, setError] = useState("");
  const [isSaving, setIsSaving] = useState(false);

  if (!department) {
    return null;
  }

  const handleSubmit = async (event) => {
    event.preventDefault();

    try {
      setIsSaving(true);
      setError("");

      await updateBuiltinDepartmentDescription(
        productionId,
        department.department_template_id,
        description.trim()
      );

      await onSaved?.();
    } catch (err) {
      const fieldErrors = extractApiFieldErrors(err);
      setError(
        fieldErrors.description ||
          extractApiErrorMessage(err, "Unable to update description.")
      );
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-[60] flex items-center justify-center bg-black/55 p-4 backdrop-blur-[2px]"
      onClick={() => {
        if (!isSaving) {
          onClose();
        }
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        onClick={(event) => event.stopPropagation()}
        className="w-full max-w-md rounded-2xl border border-border bg-card p-6 text-card-foreground shadow-xl"
      >
        <div className="flex items-start justify-between gap-4">
          <h3
            id={titleId}
            className="text-base font-semibold tracking-tight text-foreground"
          >
            Edit Department Description
          </h3>

          <button
            type="button"
            aria-label="Close modal"
            disabled={isSaving}
            onClick={onClose}
            className="flex h-8 w-8 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-accent hover:text-foreground disabled:opacity-50"
          >
            <X size={17} />
          </button>
        </div>

        <div className="mt-4 flex items-center gap-3 rounded-xl border border-border/70 bg-muted/25 px-3.5 py-2.5">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-violet-500/12 text-violet-600 dark:text-violet-400">
            <Building2 size={17} />
          </div>

          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <p className="truncate text-sm font-semibold text-foreground">
                {department.name}
              </p>
              <span className="inline-flex items-center rounded-full bg-muted px-2 py-0.5 text-[10px] font-medium text-muted-foreground">
                Built-in
              </span>
            </div>
            {department.code && (
              <p className="font-mono text-[11px] text-muted-foreground">
                {department.code}
              </p>
            )}
          </div>
        </div>

        <form onSubmit={handleSubmit} className="mt-4 space-y-4">
          <div>
            <label
              htmlFor={textareaId}
              className="block text-xs font-semibold text-foreground"
            >
              Description
            </label>

            <textarea
              id={textareaId}
              rows={3}
              maxLength={500}
              disabled={isSaving}
              value={description}
              onChange={(event) => {
                setDescription(event.target.value);
                if (error) {
                  setError("");
                }
              }}
              placeholder="Enter production-specific description (leave empty to use global default)..."
              className="mt-1.5 w-full resize-none rounded-xl border border-input bg-background px-3 py-2 text-sm outline-none transition-colors focus:border-violet-500 focus:ring-2 focus:ring-violet-500/20 disabled:opacity-60"
            />

            <p className="mt-1 text-[11px] text-muted-foreground">
              Applies to this production only. Does not create or change budget
              allocations.
            </p>

            {error && (
              <p className="mt-1.5 text-xs font-medium text-destructive">
                {error}
              </p>
            )}
          </div>

          <div className="flex items-center justify-end gap-2.5 pt-1">
            <button
              type="button"
              disabled={isSaving}
              onClick={onClose}
              className="inline-flex h-9 items-center justify-center rounded-xl border border-border bg-background px-4 text-xs font-medium text-foreground transition-colors hover:bg-accent disabled:opacity-50"
            >
              Cancel
            </button>

            <button
              type="submit"
              disabled={isSaving}
              className="inline-flex h-9 items-center justify-center gap-1.5 rounded-xl bg-violet-600 px-4 text-xs font-medium text-white shadow-xs transition-colors hover:bg-violet-700 disabled:opacity-50"
            >
              {isSaving ? (
                <>
                  <Loader2 size={14} className="animate-spin" />
                  Updating...
                </>
              ) : (
                "Update"
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

/**
 * Nested modal for renaming a Custom department (Department Name only).
 */
function EditCustomNameModal({
  department,
  productionId,
  onClose,
  onSaved,
}) {
  const titleId = useId();
  const inputId = useId();
  const [name, setName] = useState(department?.name || "");
  const [error, setError] = useState("");
  const [isSaving, setIsSaving] = useState(false);

  if (!department) {
    return null;
  }

  const handleSubmit = async (event) => {
    event.preventDefault();

    const trimmed = name.trim();
    if (!trimmed) {
      setError("Department name is required.");
      return;
    }

    if (trimmed.length > 150) {
      setError("Department name cannot exceed 150 characters.");
      return;
    }

    try {
      setIsSaving(true);
      setError("");

      await updateCustomDepartment(
        productionId,
        department.custom_department_id,
        { name: trimmed }
      );

      await onSaved?.();
    } catch (err) {
      const fieldErrors = extractApiFieldErrors(err);
      setError(
        fieldErrors.name ||
          extractApiErrorMessage(err, "Unable to update custom department.")
      );
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-[60] flex items-center justify-center bg-black/55 p-4 backdrop-blur-[2px]"
      onClick={() => {
        if (!isSaving) {
          onClose();
        }
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        onClick={(event) => event.stopPropagation()}
        className="w-full max-w-md rounded-2xl border border-border bg-card p-6 text-card-foreground shadow-xl"
      >
        <div className="flex items-start justify-between gap-4">
          <h3
            id={titleId}
            className="text-base font-semibold tracking-tight text-foreground"
          >
            Edit Custom Department
          </h3>

          <button
            type="button"
            aria-label="Close modal"
            disabled={isSaving}
            onClick={onClose}
            className="flex h-8 w-8 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-accent hover:text-foreground disabled:opacity-50"
          >
            <X size={17} />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-4 space-y-4">
          <div>
            <label
              htmlFor={inputId}
              className="block text-xs font-semibold text-foreground"
            >
              Department Name <span className="text-destructive">*</span>
            </label>

            <input
              id={inputId}
              type="text"
              maxLength={150}
              disabled={isSaving}
              value={name}
              onChange={(event) => {
                setName(event.target.value);
                if (error) {
                  setError("");
                }
              }}
              placeholder="e.g. Drone Unit"
              className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3 text-sm outline-none transition-colors focus:border-violet-500 focus:ring-2 focus:ring-violet-500/20 disabled:opacity-60"
            />

            {error && (
              <p className="mt-1.5 text-xs font-medium text-destructive">
                {error}
              </p>
            )}
          </div>

          <div className="flex items-center justify-end gap-2.5 pt-1">
            <button
              type="button"
              disabled={isSaving}
              onClick={onClose}
              className="inline-flex h-9 items-center justify-center rounded-xl border border-border bg-background px-4 text-xs font-medium text-foreground transition-colors hover:bg-accent disabled:opacity-50"
            >
              Cancel
            </button>

            <button
              type="submit"
              disabled={isSaving}
              className="inline-flex h-9 items-center justify-center gap-1.5 rounded-xl bg-violet-600 px-4 text-xs font-medium text-white shadow-xs transition-colors hover:bg-violet-700 disabled:opacity-50"
            >
              {isSaving ? (
                <>
                  <Loader2 size={14} className="animate-spin" />
                  Saving...
                </>
              ) : (
                "Save Changes"
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

/**
 * Two-tab Manage Departments modal:
 * 1) Built-in Departments (complete library with Added / Not Added / Inactive states + description editing)
 * 2) Custom Departments (create/rename/deactivate/restore production custom departments)
 */
function ManageDepartmentsDialog({
  productionId,
  productionName,
  isReadOnly = false,
  readOnlyReason = "",
  refreshKey = 0,
  onOpenCreateCustom,
  onClose,
  onChanged,
  onSuccess,
}) {
  const titleId = useId();
  const [activeTab, setActiveTab] = useState("BUILTIN");
  const [builtinSearch, setBuiltinSearch] = useState("");
  const [customSearch, setCustomSearch] = useState("");
  const [customStatusFilter, setCustomStatusFilter] = useState("ALL");

  const [libraryDepartments, setLibraryDepartments] = useState([]);
  const [customDepartments, setCustomDepartments] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [builtinLoadError, setBuiltinLoadError] = useState("");
  const [customLoadError, setCustomLoadError] = useState("");
  const [actionError, setActionError] = useState("");
  const [isMutating, setIsMutating] = useState(false);
  const [retryToken, setRetryToken] = useState(0);

  const [editingBuiltin, setEditingBuiltin] = useState(null);
  const [editingCustom, setEditingCustom] = useState(null);
  const [confirmDeactivateDept, setConfirmDeactivateDept] = useState(null);
  const [blockedDeleteInfo, setBlockedDeleteInfo] = useState(null);

  const fetchAllDepartments = useCallback(
    async (signal) => {
      if (!productionId) {
        return;
      }

      setIsLoading(true);
      setBuiltinLoadError("");
      setCustomLoadError("");

      const [libraryResult, customResult] = await Promise.allSettled([
        listProductionDepartments(productionId, { signal }),
        listCustomDepartments(productionId, {
          includeInactive: true,
          signal,
        }),
      ]);

      if (signal?.aborted) {
        return;
      }

      if (libraryResult.status === "fulfilled") {
        setLibraryDepartments(
          normalizeListResponse(libraryResult.value, "departments")
        );
      } else {
        const err = libraryResult.reason;
        if (err?.name !== "CanceledError" && err?.name !== "AbortError") {
          setBuiltinLoadError(
            extractApiErrorMessage(err, "Unable to load built-in departments.")
          );
        }
      }

      if (customResult.status === "fulfilled") {
        setCustomDepartments(
          normalizeListResponse(customResult.value, "custom_departments")
        );
      } else {
        const err = customResult.reason;
        if (err?.name !== "CanceledError" && err?.name !== "AbortError") {
          setCustomLoadError(
            extractApiErrorMessage(err, "Unable to load custom departments.")
          );
        }
      }

      if (!signal?.aborted) {
        setIsLoading(false);
      }
    },
    [productionId]
  );

  useEffect(() => {
    const controller = new AbortController();

    async function loadInitial() {
      await fetchAllDepartments(controller.signal);
    }

    loadInitial();
    return () => controller.abort();
  }, [fetchAllDepartments, refreshKey, retryToken]);

  const builtinDepartments = useMemo(() => {
    return libraryDepartments
      .filter((dept) => !dept.is_custom)
      .sort((a, b) => {
        const rankA = STATUS_RANK[getDepartmentStatus(a)] ?? 99;
        const rankB = STATUS_RANK[getDepartmentStatus(b)] ?? 99;
        if (rankA !== rankB) {
          return rankA - rankB;
        }
        const sortDiff = (a.sort_order ?? 999) - (b.sort_order ?? 999);
        if (sortDiff !== 0) {
          return sortDiff;
        }
        return (a.name || "").localeCompare(b.name || "");
      });
  }, [libraryDepartments]);

  const filteredBuiltin = useMemo(() => {
    const q = builtinSearch.trim().toLowerCase();
    return builtinDepartments.filter((dept) => {
      if (!q) {
        return true;
      }
      return (
        (dept.name || "").toLowerCase().includes(q) ||
        (dept.code || "").toLowerCase().includes(q)
      );
    });
  }, [builtinDepartments, builtinSearch]);

  const filteredCustom = useMemo(() => {
    const q = customSearch.trim().toLowerCase();
    const sorted = [...customDepartments].sort((a, b) => {
      if (a.is_active !== b.is_active) {
        return a.is_active ? -1 : 1;
      }
      return (a.name || "").localeCompare(b.name || "");
    });

    return sorted.filter((dept) => {
      if (customStatusFilter === "ACTIVE" && !dept.is_active) {
        return false;
      }
      if (customStatusFilter === "INACTIVE" && dept.is_active) {
        return false;
      }
      if (!q) {
        return true;
      }
      return (dept.name || "").toLowerCase().includes(q);
    });
  }, [customDepartments, customSearch, customStatusFilter]);

  const isBusy = isLoading || isMutating;

  const handleDeactivateConfirmed = async () => {
    if (!confirmDeactivateDept || isReadOnly || isMutating) {
      return;
    }

    const target = confirmDeactivateDept;

    try {
      setIsMutating(true);
      setActionError("");

      await deactivateCustomDepartment(
        productionId,
        target.custom_department_id
      );

      setConfirmDeactivateDept(null);
      await fetchAllDepartments();
      await onChanged?.();
      onSuccess?.(`"${target.name}" has been deactivated.`);
    } catch (error) {
      const code = error?.response?.data?.code;
      setConfirmDeactivateDept(null);

      if (code === "CANNOT_DELETE_ALLOCATED_DEPARTMENT") {
        setBlockedDeleteInfo({
          name: target.name,
          allocatedAmount: error?.response?.data?.allocated_amount,
          detail: extractApiErrorMessage(
            error,
            "Departments with non-zero allocated budgets cannot be deactivated."
          ),
        });
      } else {
        setActionError(
          extractApiErrorMessage(error, "Unable to deactivate department.")
        );
      }
    } finally {
      setIsMutating(false);
    }
  };

  const handleRestoreCustom = async (dept) => {
    if (!dept || isReadOnly || isMutating) {
      return;
    }

    try {
      setIsMutating(true);
      setActionError("");

      await restoreCustomDepartment(productionId, dept.custom_department_id);
      await fetchAllDepartments();
      await onChanged?.();
      onSuccess?.(`"${dept.name}" has been restored.`);
    } catch (error) {
      setActionError(
        extractApiErrorMessage(error, "Unable to restore custom department.")
      );
    } finally {
      setIsMutating(false);
    }
  };

  const activeTabError =
    activeTab === "BUILTIN" ? builtinLoadError : customLoadError;

  return (
    <>
      <div
        className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-[2px]"
        onClick={() => {
          if (
            !isMutating &&
            !editingBuiltin &&
            !editingCustom &&
            !confirmDeactivateDept
          ) {
            onClose();
          }
        }}
      >
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby={titleId}
          onClick={(event) => event.stopPropagation()}
          className="flex max-h-[86vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-border bg-card text-card-foreground shadow-xl"
        >
          {/* Modal Header */}
          <div className="flex items-start justify-between gap-4 border-b border-border px-6 py-4">
            <div>
              <h2
                id={titleId}
                className="text-base font-semibold tracking-tight text-foreground"
              >
                Manage Departments
              </h2>
              <p className="mt-0.5 text-xs text-muted-foreground">
                {productionName
                  ? `Built-in descriptions and custom departments for ${productionName}.`
                  : "Manage built-in descriptions and custom departments."}
              </p>
            </div>

            <button
              type="button"
              aria-label="Close modal"
              disabled={isMutating}
              onClick={onClose}
              className="flex h-8 w-8 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-accent hover:text-foreground disabled:opacity-50"
            >
              <X size={18} />
            </button>
          </div>

          {/* Tabs */}
          <div className="flex items-center justify-between border-b border-border px-6">
            <div className="flex items-center gap-6">
              <button
                type="button"
                onClick={() => {
                  setActiveTab("BUILTIN");
                  setActionError("");
                }}
                className={`relative py-3 text-sm font-semibold transition-colors ${
                  activeTab === "BUILTIN"
                    ? "text-violet-700 dark:text-violet-300"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                Built-in Departments
                <span className="ml-2 rounded-full bg-muted px-2 py-0.5 text-[11px] font-medium tabular-nums text-muted-foreground">
                  {builtinDepartments.length}
                </span>
                {activeTab === "BUILTIN" && (
                  <span className="absolute right-0 -bottom-px left-0 h-0.5 rounded-full bg-violet-600" />
                )}
              </button>

              <button
                type="button"
                onClick={() => {
                  setActiveTab("CUSTOM");
                  setActionError("");
                }}
                className={`relative py-3 text-sm font-semibold transition-colors ${
                  activeTab === "CUSTOM"
                    ? "text-violet-700 dark:text-violet-300"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                Custom Departments
                <span className="ml-2 rounded-full bg-muted px-2 py-0.5 text-[11px] font-medium tabular-nums text-muted-foreground">
                  {customDepartments.length}
                </span>
                {activeTab === "CUSTOM" && (
                  <span className="absolute right-0 -bottom-px left-0 h-0.5 rounded-full bg-violet-600" />
                )}
              </button>
            </div>
          </div>

          {/* Body */}
          <div className="min-h-0 flex-1 overflow-y-auto px-6 py-4">
            {isReadOnly && (
              <div className="mb-4 flex items-center gap-2 rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-800 dark:text-amber-300">
                <Lock size={14} className="shrink-0" />
                <span>
                  {readOnlyReason ||
                    "Departments are read-only in your current role or production status."}
                </span>
              </div>
            )}

            {actionError && (
              <div className="mb-4 flex items-center gap-2 rounded-xl border border-destructive/30 bg-destructive/10 px-4 py-2.5 text-xs text-destructive">
                <AlertCircle size={15} className="shrink-0" />
                <span>{actionError}</span>
              </div>
            )}

            {isLoading ? (
              <div className="flex items-center justify-center gap-2 py-12 text-sm text-muted-foreground">
                <Loader2 size={18} className="animate-spin text-violet-600" />
                <span>Loading departments...</span>
              </div>
            ) : activeTabError ? (
              <div className="flex flex-col gap-3 rounded-xl border border-destructive/30 bg-destructive/10 px-4 py-4 text-xs text-destructive sm:flex-row sm:items-center sm:justify-between">
                <div className="flex items-center gap-2">
                  <AlertCircle size={16} className="shrink-0" />
                  <span>{activeTabError}</span>
                </div>
                <button
                  type="button"
                  onClick={() => setRetryToken((prev) => prev + 1)}
                  className="inline-flex h-8 items-center gap-1.5 self-start rounded-lg border border-destructive/30 bg-background px-3 text-xs font-medium text-destructive hover:bg-destructive/10 sm:self-auto"
                >
                  <RefreshCw size={13} />
                  Retry
                </button>
              </div>
            ) : activeTab === "BUILTIN" ? (
              <div className="space-y-3">
                {/* Search */}
                <div className="relative">
                  <Search
                    size={14}
                    className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-muted-foreground"
                  />
                  <input
                    type="text"
                    value={builtinSearch}
                    onChange={(event) => setBuiltinSearch(event.target.value)}
                    placeholder="Search built-in departments..."
                    className="h-9 w-full rounded-xl border border-input bg-background pr-3 pl-8.5 text-xs outline-none transition-colors focus:border-violet-500 focus:ring-2 focus:ring-violet-500/20"
                  />
                </div>

                {/* Built-in table (NO description or budget state columns; click Edit to edit description) */}
                <div className="overflow-x-auto rounded-xl border border-border/80">
                  <table className="w-full border-collapse text-left">
                    <thead>
                      <tr className="border-b border-border/70 bg-muted/35 text-[11px] font-semibold tracking-wider text-muted-foreground uppercase">
                        <th className="w-10 py-2.5 pr-2 pl-4">#</th>
                        <th className="py-2.5 pr-3">Department</th>
                        <th className="w-24 py-2.5 pr-4 text-right">Actions</th>
                      </tr>
                    </thead>

                    <tbody className="divide-y divide-border/60 text-xs">
                      {filteredBuiltin.length === 0 ? (
                        <tr>
                          <td
                            colSpan={3}
                            className="py-8 text-center text-muted-foreground"
                          >
                            {builtinDepartments.length === 0
                              ? "No built-in departments available."
                              : "No built-in departments match your search."}
                          </td>
                        </tr>
                      ) : (
                        filteredBuiltin.map((dept, index) => (
                          <tr
                            key={`builtin-${dept.department_template_id}`}
                            className="hover:bg-muted/25"
                          >
                            <td className="py-2.5 pr-2 pl-4 font-medium tabular-nums text-muted-foreground">
                              {index + 1}
                            </td>

                            <td className="py-2.5 pr-3">
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="font-semibold text-foreground">
                                  {dept.name}
                                </span>
                                {dept.is_department_active === false && (
                                  <span className="inline-flex items-center rounded-full bg-amber-500/12 px-2 py-0.5 text-[10px] font-semibold text-amber-700 dark:text-amber-300">
                                    Inactive
                                  </span>
                                )}
                              </div>
                              {dept.code && (
                                <div className="mt-0.5 font-mono text-[10px] text-muted-foreground">
                                  {dept.code}
                                </div>
                              )}
                            </td>

                            <td className="py-2.5 pr-4 text-right">
                              <button
                                type="button"
                                disabled={isBusy || isReadOnly}
                                onClick={() => setEditingBuiltin(dept)}
                                title="Edit description"
                                aria-label={`Edit ${dept.name} description`}
                                className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-transparent text-muted-foreground transition-colors hover:border-border hover:bg-accent hover:text-foreground disabled:cursor-not-allowed disabled:opacity-40"
                              >
                                <Pencil size={14} />
                              </button>
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            ) : (
              <div className="space-y-3">
                {/* Search + Filter + Create Custom Department */}
                <div className="flex flex-col gap-2.5 sm:flex-row sm:items-center sm:justify-between">
                  <div className="relative flex-1">
                    <Search
                      size={14}
                      className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-muted-foreground"
                    />
                    <input
                      type="text"
                      value={customSearch}
                      onChange={(event) => setCustomSearch(event.target.value)}
                      placeholder="Search custom departments..."
                      className="h-9 w-full rounded-xl border border-input bg-background pr-3 pl-8.5 text-xs outline-none transition-colors focus:border-violet-500 focus:ring-2 focus:ring-violet-500/20"
                    />
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <div className="inline-flex rounded-xl border border-border bg-muted/40 p-0.5 text-[11px]">
                      {[
                        { id: "ALL", label: "All" },
                        { id: "ACTIVE", label: "Active" },
                        { id: "INACTIVE", label: "Inactive" },
                      ].map((opt) => (
                        <button
                          key={opt.id}
                          type="button"
                          onClick={() => setCustomStatusFilter(opt.id)}
                          className={`rounded-lg px-2.5 py-1 font-medium transition-colors ${
                            customStatusFilter === opt.id
                              ? "bg-background text-violet-700 shadow-xs dark:text-violet-300"
                              : "text-muted-foreground hover:text-foreground"
                          }`}
                        >
                          {opt.label}
                        </button>
                      ))}
                    </div>

                    {onOpenCreateCustom && (
                      <button
                        type="button"
                        disabled={isBusy || isReadOnly}
                        onClick={() => {
                          onOpenCreateCustom();
                        }}
                        className="inline-flex h-9 items-center justify-center gap-1.5 rounded-xl bg-violet-600 px-3.5 text-xs font-medium text-white shadow-xs transition-colors hover:bg-violet-700 disabled:cursor-not-allowed disabled:opacity-50"
                      >
                        <Plus size={14} />
                        Custom Department
                      </button>
                    )}
                  </div>
                </div>

                {/* Custom Departments table (strictly NO code/description columns) */}
                <div className="overflow-x-auto rounded-xl border border-border/80">
                  <table className="w-full border-collapse text-left">
                    <thead>
                      <tr className="border-b border-border/70 bg-muted/35 text-[11px] font-semibold tracking-wider text-muted-foreground uppercase">
                        <th className="w-10 py-2.5 pr-2 pl-4">#</th>
                        <th className="py-2.5 pr-3">Department Name</th>
                        <th className="w-28 py-2.5 pr-3">Status</th>
                        <th className="w-32 py-2.5 pr-4 text-right">Actions</th>
                      </tr>
                    </thead>

                    <tbody className="divide-y divide-border/60 text-xs">
                      {filteredCustom.length === 0 ? (
                        <tr>
                          <td
                            colSpan={4}
                            className="py-8 text-center text-muted-foreground"
                          >
                            {customDepartments.length === 0 ? (
                              <div className="flex flex-col items-center gap-2">
                                <span>
                                  No custom departments created for this
                                  production yet.
                                </span>
                                {onOpenCreateCustom && !isReadOnly && (
                                  <button
                                    type="button"
                                    onClick={() => onOpenCreateCustom()}
                                    className="inline-flex h-8 items-center gap-1 rounded-lg bg-violet-600 px-3 text-[11px] font-medium text-white hover:bg-violet-700"
                                  >
                                    <Plus size={13} />
                                    Create Custom Department
                                  </button>
                                )}
                              </div>
                            ) : (
                              "No custom departments match your search or filter."
                            )}
                          </td>
                        </tr>
                      ) : (
                        filteredCustom.map((dept, index) => (
                          <tr
                            key={`custom-${dept.custom_department_id}`}
                            className="hover:bg-muted/25"
                          >
                            <td className="py-2.5 pr-2 pl-4 font-medium tabular-nums text-muted-foreground">
                              {index + 1}
                            </td>

                            <td className="py-2.5 pr-3 font-semibold text-foreground">
                              {dept.name}
                            </td>

                            <td className="py-2.5 pr-3">
                              <span
                                className={`inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                                  dept.is_active
                                    ? "bg-emerald-500/12 text-emerald-700 dark:text-emerald-300"
                                    : "bg-muted text-muted-foreground"
                                }`}
                              >
                                {dept.is_active ? "Active" : "Inactive"}
                              </span>
                            </td>

                            <td className="py-2.5 pr-4 text-right">
                              <div className="inline-flex items-center justify-end gap-1">
                                {dept.is_active ? (
                                  <>
                                    <button
                                      type="button"
                                      disabled={isBusy || isReadOnly}
                                      onClick={() => setEditingCustom(dept)}
                                      title="Edit department name"
                                      aria-label={`Edit ${dept.name}`}
                                      className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-transparent text-muted-foreground transition-colors hover:border-border hover:bg-accent hover:text-foreground disabled:cursor-not-allowed disabled:opacity-40"
                                    >
                                      <Pencil size={14} />
                                    </button>

                                    <button
                                      type="button"
                                      disabled={isBusy || isReadOnly}
                                      onClick={() =>
                                        setConfirmDeactivateDept(dept)
                                      }
                                      title="Deactivate department"
                                      aria-label={`Deactivate ${dept.name}`}
                                      className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-transparent text-muted-foreground transition-colors hover:border-destructive/30 hover:bg-destructive/10 hover:text-destructive disabled:cursor-not-allowed disabled:opacity-40"
                                    >
                                      <Trash2 size={14} />
                                    </button>
                                  </>
                                ) : (
                                  <button
                                    type="button"
                                    disabled={isBusy || isReadOnly}
                                    onClick={() => handleRestoreCustom(dept)}
                                    title="Restore department"
                                    className="inline-flex h-8 items-center gap-1 rounded-lg border border-border bg-background px-2.5 text-[11px] font-medium text-foreground transition-colors hover:bg-accent disabled:cursor-not-allowed disabled:opacity-40"
                                  >
                                    <RotateCcw size={12} />
                                    Restore
                                  </button>
                                )}
                              </div>
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>

          {/* Footer */}
          <div className="flex items-center justify-between border-t border-border bg-muted/20 px-6 py-3.5 text-xs text-muted-foreground">
            <span>
              {activeTab === "BUILTIN"
                ? "Global built-in library templates cannot be deleted."
                : "Custom departments are shared across Budget and Schedule for this production."}
            </span>

            <button
              type="button"
              onClick={onClose}
              disabled={isMutating}
              className="inline-flex h-9 items-center justify-center rounded-xl border border-border bg-background px-4 text-xs font-medium text-foreground transition-colors hover:bg-accent disabled:opacity-50"
            >
              Close
            </button>
          </div>
        </div>
      </div>

      {/* Nested Edit Built-in Description Modal */}
      {editingBuiltin && (
        <EditBuiltinDescriptionModal
          department={editingBuiltin}
          productionId={productionId}
          onClose={() => setEditingBuiltin(null)}
          onSaved={async () => {
            const deptName = editingBuiltin.name;
            setEditingBuiltin(null);
            await fetchAllDepartments();
            await onChanged?.();
            onSuccess?.(`Description updated for "${deptName}".`);
          }}
        />
      )}

      {/* Nested Edit Custom Department Name Modal */}
      {editingCustom && (
        <EditCustomNameModal
          department={editingCustom}
          productionId={productionId}
          onClose={() => setEditingCustom(null)}
          onSaved={async () => {
            setEditingCustom(null);
            await fetchAllDepartments();
            await onChanged?.();
            onSuccess?.("Custom department name updated.");
          }}
        />
      )}

      {/* Deactivate Confirmation */}
      <ConfirmDialog
        isOpen={Boolean(confirmDeactivateDept)}
        variant="danger"
        title="Deactivate Department"
        message={
          confirmDeactivateDept
            ? `Are you sure you want to deactivate this department? (${confirmDeactivateDept.name})`
            : "Are you sure you want to deactivate this department?"
        }
        confirmLabel="Deactivate"
        isConfirming={isMutating}
        onCancel={() => {
          if (!isMutating) {
            setConfirmDeactivateDept(null);
          }
        }}
        onConfirm={handleDeactivateConfirmed}
      />

      {/* Non-zero Allocation Deactivation Safeguard Dialog */}
      <ConfirmDialog
        isOpen={Boolean(blockedDeleteInfo)}
        variant="warning"
        title="Cannot delete department"
        message={
          blockedDeleteInfo
            ? `${blockedDeleteInfo.name} currently has an active allocation${
                blockedDeleteInfo.allocatedAmount
                  ? ` of ₹${blockedDeleteInfo.allocatedAmount}`
                  : ""
              }. Set its budget allocation to ₹0.00 and save before deactivating.`
            : ""
        }
        confirmLabel="Understood"
        hideCancel
        onConfirm={() => setBlockedDeleteInfo(null)}
        onCancel={() => setBlockedDeleteInfo(null)}
      />
    </>
  );
}

export default function ManageDepartmentsModal({ isOpen, ...props }) {
  if (!isOpen) {
    return null;
  }

  return <ManageDepartmentsDialog {...props} />;
}
