import {
  CheckCircle2,
  Layers,
  Users,
  Wallet,
} from "lucide-react";

import {
  formatInrWithCompactFromPaise,
  formatPercentageFromPaise,
} from "../../utils/budgetUtils";

/**
 * Four executive KPI cards summarizing production budget, allocation,
 * remaining balance, and allocated departments.
 */
export default function BudgetSummaryCards({
  totalBudgetPaise,
  totalAllocatedPaise,
  unallocatedPaise,
  departmentCount = 0,
  activeDepartmentCount = null,
}) {
  const isBudgetConfigured =
    typeof totalBudgetPaise === "bigint" && totalBudgetPaise > 0n;

  const isOverAllocated =
    typeof unallocatedPaise === "bigint" && unallocatedPaise < 0n;

  const allocatedPercent = isBudgetConfigured
    ? formatPercentageFromPaise(totalAllocatedPaise, totalBudgetPaise, "0.00%")
    : "—";

  const unallocatedPercent =
    isBudgetConfigured && typeof unallocatedPaise === "bigint"
      ? formatPercentageFromPaise(unallocatedPaise, totalBudgetPaise, "0.00%")
      : "—";

  const unallocatedLabel = isOverAllocated
    ? `Over by ${unallocatedPercent.replace("-", "")}`
    : unallocatedPercent;

  return (
    <section
      aria-label="Budget summary metrics"
      className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 xl:grid-cols-4"
    >
      {/* Card 1: Total Budget */}
      <div className="rounded-2xl border border-border/80 bg-card p-4 shadow-xs">
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-violet-500/12 text-violet-600 dark:text-violet-400">
            <Layers size={18} />
          </div>

          <div className="min-w-0 flex-1">
            <p className="text-xs font-medium text-muted-foreground">
              Total Budget
            </p>
            <p
              className="mt-1 truncate text-base font-bold tracking-tight tabular-nums text-violet-700 dark:text-violet-300"
              title={formatInrWithCompactFromPaise(
                totalBudgetPaise,
                "Not Configured"
              )}
            >
              {formatInrWithCompactFromPaise(
                totalBudgetPaise,
                "Not Configured"
              )}
            </p>
            <p className="mt-0.5 text-[11px] text-muted-foreground">
              Production ceiling
            </p>
          </div>
        </div>
      </div>

      {/* Card 2: Allocated */}
      <div className="rounded-2xl border border-emerald-500/20 bg-emerald-500/[0.04] p-4 shadow-xs">
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-emerald-500/12 text-emerald-600 dark:text-emerald-400">
            <CheckCircle2 size={18} />
          </div>

          <div className="min-w-0 flex-1">
            <p className="text-xs font-medium text-muted-foreground">
              Allocated
            </p>
            <p
              className="mt-1 truncate text-base font-bold tracking-tight tabular-nums text-emerald-600 dark:text-emerald-400"
              title={formatInrWithCompactFromPaise(totalAllocatedPaise, "₹0")}
            >
              {formatInrWithCompactFromPaise(totalAllocatedPaise, "₹0")}
            </p>
            <p className="mt-0.5 text-[11px] font-medium tabular-nums text-foreground/75">
              {allocatedPercent}
            </p>
          </div>
        </div>
      </div>

      {/* Card 3: Unallocated */}
      <div
        className={`rounded-2xl border p-4 shadow-xs ${
          isOverAllocated
            ? "border-destructive/30 bg-destructive/[0.04]"
            : "border-blue-500/20 bg-blue-500/[0.04]"
        }`}
      >
        <div className="flex items-start gap-3">
          <div
            className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${
              isOverAllocated
                ? "bg-destructive/12 text-destructive"
                : "bg-blue-500/12 text-blue-600 dark:text-blue-400"
            }`}
          >
            <Wallet size={18} />
          </div>

          <div className="min-w-0 flex-1">
            <p className="text-xs font-medium text-muted-foreground">
              Unallocated
            </p>
            <p
              className={`mt-1 truncate text-base font-bold tracking-tight tabular-nums ${
                isOverAllocated
                  ? "text-destructive"
                  : "text-violet-700 dark:text-violet-300"
              }`}
              title={
                typeof unallocatedPaise === "bigint"
                  ? formatInrWithCompactFromPaise(unallocatedPaise, "₹0")
                  : "Not Configured"
              }
            >
              {typeof unallocatedPaise === "bigint"
                ? formatInrWithCompactFromPaise(unallocatedPaise, "₹0")
                : "Not Configured"}
            </p>
            <p
              className={`mt-0.5 text-[11px] font-medium tabular-nums ${
                isOverAllocated ? "text-destructive" : "text-foreground/75"
              }`}
            >
              {unallocatedLabel}
            </p>
          </div>
        </div>
      </div>

      {/* Card 4: Departments */}
      <div className="rounded-2xl border border-border/80 bg-card p-4 shadow-xs">
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-violet-500/12 text-violet-600 dark:text-violet-400">
            <Users size={18} />
          </div>

          <div className="min-w-0 flex-1">
            <p className="text-xs font-medium text-muted-foreground">
              Departments
            </p>
            <p className="mt-1 text-xl leading-6 font-bold tracking-tight tabular-nums text-foreground">
              {departmentCount}
            </p>
            <p className="mt-0.5 text-[11px] text-muted-foreground">
              {activeDepartmentCount !== null
                ? `${activeDepartmentCount} active available`
                : "Allocated departments"}
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
