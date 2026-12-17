import { useEffect, useId, useMemo, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Loader2,
  Plus,
  RefreshCw,
  Search,
  X,
} from "lucide-react";

import { listProductionDepartments } from "../../services/budgetService";
import {
  formatInrWithCompactFromPaise,
  parseAmountToPaise,
} from "../../utils/budgetUtils";
import { extractApiErrorMessage } from "../../utils/productionUtils";

function normalizeDepartmentList(data) {
  if (Array.isArray(data)) {
    return data;
  }
  if (Array.isArray(data?.departments)) {
    return data.departments;
  }
  if (Array.isArray(data?.results)) {
    return data.results;
  }
  return [];
}

/**
 * Browse/Select department modal triggered from "+ Add Department".
 * Selecting an unallocated department opens the right-side Allocation Panel
 * without creating a DepartmentBudget record until the user saves an amount.
 */
function SelectDepartmentDialog({
  productionId,
  productionName,
  overviewDepartments = [],
  canCreateCustom = false,
  onSelectDepartment,
  onOpenCreateCustom,
  onClose,
}) {
  const titleId = useId();
  const [records, setRecords] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [typeFilter, setTypeFilter] = useState("ALL");
  const [retryToken, setRetryToken] = useState(0);

  useEffect(() => {
    if (!productionId) {
      return undefined;
    }

    const controller = new AbortController();

    async function fetchLibrary() {
      try {
        setIsLoading(true);
        setLoadError("");

        const data = await listProductionDepartments(productionId, {
          signal: controller.signal,
        });

        setRecords(normalizeDepartmentList(data));
      } catch (error) {
        if (error?.name === "CanceledError" || error?.name === "AbortError") {
          return;
        }
        setLoadError(
          extractApiErrorMessage(error, "Unable to load department library.")
        );
      } finally {
        if (!controller.signal.aborted) {
          setIsLoading(false);
        }
      }
    }

    fetchLibrary();

    return () => controller.abort();
  }, [productionId, retryToken]);

  const overviewByIdentity = useMemo(() => {
    const map = new Map();
    for (const dept of overviewDepartments) {
      if (dept.is_custom && dept.custom_department_id != null) {
        map.set(`CD:${dept.custom_department_id}`, dept);
      } else if (!dept.is_custom && dept.department_template_id != null) {
        map.set(`TP:${dept.department_template_id}`, dept);
      }
    }
    return map;
  }, [overviewDepartments]);

  const availableDepartments = useMemo(() => {
    return records
      .filter((dept) => dept.is_department_active !== false)
      .map((dept) => {
        const identityKey =
          dept.is_custom && dept.custom_department_id != null
            ? `CD:${dept.custom_department_id}`
            : `TP:${dept.department_template_id}`;

        const overviewMatch = overviewByIdentity.get(identityKey);
        return overviewMatch ? { ...dept, ...overviewMatch } : dept;
      })
      .filter((dept) => {
        if (typeFilter === "BUILTIN" && dept.is_custom) {
          return false;
        }
        if (typeFilter === "CUSTOM" && !dept.is_custom) {
          return false;
        }
        const q = searchQuery.trim().toLowerCase();
        if (!q) {
          return true;
        }
        return (
          (dept.name || "").toLowerCase().includes(q) ||
          (!dept.is_custom && (dept.code || "").toLowerCase().includes(q))
        );
      });
  }, [records, overviewByIdentity, typeFilter, searchQuery]);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-[2px]"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        onClick={(event) => event.stopPropagation()}
        className="flex max-h-[85vh] w-full max-w-xl flex-col overflow-hidden rounded-2xl border border-border bg-card text-card-foreground shadow-xl"
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-4 border-b border-border px-6 py-4">
          <div>
            <h2
              id={titleId}
              className="text-base font-semibold tracking-tight"
            >
              Add Department
            </h2>
            <p className="mt-0.5 text-xs text-muted-foreground">
              {productionName
                ? `Select a department for ${productionName} to enter its budget allocation.`
                : "Select a department to enter its budget allocation."}
            </p>
          </div>

          <button
            type="button"
            aria-label="Close modal"
            onClick={onClose}
            className="flex h-8 w-8 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-accent hover:text-foreground"
          >
            <X size={18} />
          </button>
        </div>

        {/* Search & Filter bar */}
        <div className="flex flex-col gap-3 border-b border-border/70 px-6 py-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="relative flex-1">
            <Search
              size={14}
              className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-muted-foreground"
            />
            <input
              type="text"
              value={searchQuery}
              onChange={(event) => setSearchQuery(event.target.value)}
              placeholder="Search departments..."
              className="h-9 w-full rounded-xl border border-input bg-background pr-3 pl-8.5 text-xs outline-none transition-colors focus:border-violet-500 focus:ring-2 focus:ring-violet-500/20"
            />
          </div>

          <div className="inline-flex rounded-xl border border-border bg-muted/40 p-0.5 text-xs">
            {[
              { id: "ALL", label: "All" },
              { id: "BUILTIN", label: "Built-in" },
              { id: "CUSTOM", label: "Custom" },
            ].map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setTypeFilter(tab.id)}
                className={`rounded-lg px-3 py-1 font-medium transition-colors ${
                  typeFilter === tab.id
                    ? "bg-background text-violet-700 shadow-xs dark:text-violet-300"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        {/* List */}
        <div className="min-h-0 flex-1 overflow-y-auto px-6 py-3">
          {isLoading ? (
            <div className="flex items-center justify-center gap-2 py-12 text-xs text-muted-foreground">
              <Loader2 size={16} className="animate-spin text-violet-600" />
              <span>Loading available departments...</span>
            </div>
          ) : loadError ? (
            <div className="flex flex-col gap-3 rounded-xl border border-destructive/30 bg-destructive/10 px-4 py-3 text-xs text-destructive sm:flex-row sm:items-center sm:justify-between">
              <div className="flex items-center gap-2">
                <AlertCircle size={15} className="shrink-0" />
                <span>{loadError}</span>
              </div>
              <button
                type="button"
                onClick={() => setRetryToken((prev) => prev + 1)}
                className="inline-flex h-7 items-center gap-1 self-start rounded-lg border border-destructive/30 bg-background px-2.5 text-[11px] font-medium text-destructive hover:bg-destructive/10 sm:self-auto"
              >
                <RefreshCw size={12} />
                Retry
              </button>
            </div>
          ) : availableDepartments.length === 0 ? (
            <div className="py-10 text-center text-xs text-muted-foreground">
              No matching active departments available.
            </div>
          ) : (
            <div className="divide-y divide-border/60 rounded-xl border border-border/80">
              {availableDepartments.map((dept) => {
                const isAllocated =
                  dept.department_budget_id !== null &&
                  dept.department_budget_id !== undefined;
                const amountPaise =
                  parseAmountToPaise(dept.allocated_amount) ?? 0n;

                return (
                  <button
                    key={
                      dept.is_custom
                        ? `cd-${dept.custom_department_id}`
                        : `tp-${dept.department_template_id}`
                    }
                    type="button"
                    onClick={() => onSelectDepartment?.(dept)}
                    className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left transition-colors hover:bg-violet-500/[0.06]"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="truncate text-sm font-medium text-foreground">
                          {dept.name}
                        </span>

                        <span
                          className={`inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-medium ${
                            dept.is_custom
                              ? "bg-violet-500/12 text-violet-700 dark:text-violet-300"
                              : "bg-muted text-muted-foreground"
                          }`}
                        >
                          {dept.is_custom ? "Custom" : "Built-in"}
                        </span>
                      </div>

                      {!dept.is_custom && dept.description ? (
                        <p className="mt-0.5 truncate text-xs text-muted-foreground">
                          {dept.description}
                        </p>
                      ) : null}
                    </div>

                    <div className="shrink-0 text-right">
                      {isAllocated ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/12 px-2.5 py-1 text-[11px] font-medium text-emerald-700 dark:text-emerald-300">
                          <CheckCircle2 size={12} />
                          {formatInrWithCompactFromPaise(amountPaise, "₹0")}
                        </span>
                      ) : (
                        <span className="inline-flex items-center rounded-full bg-violet-600/10 px-2.5 py-1 text-[11px] font-semibold text-violet-700 dark:text-violet-300">
                          Select
                        </span>
                      )}
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex items-center justify-between gap-3 border-t border-border bg-muted/20 px-6 py-3.5">
          {canCreateCustom ? (
            <button
              type="button"
              onClick={() => {
                onClose?.();
                onOpenCreateCustom?.();
              }}
              className="inline-flex h-9 items-center justify-center gap-1.5 rounded-xl border border-violet-500/30 bg-violet-500/10 px-3.5 text-xs font-semibold text-violet-700 transition-colors hover:bg-violet-500/20 dark:text-violet-300"
            >
              <Plus size={14} />
              Create Custom Department
            </button>
          ) : (
            <span />
          )}

          <button
            type="button"
            onClick={onClose}
            className="inline-flex h-9 items-center justify-center rounded-xl border border-border bg-background px-4 text-xs font-medium text-foreground transition-colors hover:bg-accent"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}

export default function SelectDepartmentModal({ isOpen, ...props }) {
  if (!isOpen) {
    return null;
  }

  return <SelectDepartmentDialog {...props} />;
}
