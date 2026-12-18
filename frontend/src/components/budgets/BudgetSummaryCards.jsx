import { Layers, Users, Wallet } from "lucide-react";

import {
  formatInrFromPaise,
  formatPercentageFromPaise,
} from "../../utils/budgetUtils";

/**
 * Adaptive light/dark theme four summary KPI cards with balanced SaaS colors:
 * 1. Total Budget (indigo)
 * 2. Allocated (emerald)
 * 3. Available (blue / destructive when over budget)
 * 4. Departments (violet + live allocated dot progress)
 */
export default function BudgetSummaryCards({
  isBudgetConfigured = false,
  totalBudgetPaise = null,
  liveTotalAllocatedPaise = 0n,
  liveUnallocatedPaise = null,
  isOverBudget = false,
  totalDeptCount = 0,
  activeDeptCount = 0,
  allocatedDeptCount = 0,
  unallocatedDeptCount = null,
}) {
  const hasPositiveBudget =
    isBudgetConfigured &&
    typeof totalBudgetPaise === "bigint" &&
    totalBudgetPaise > 0n;

  const allocatedPercent = hasPositiveBudget
    ? formatPercentageFromPaise(liveTotalAllocatedPaise, totalBudgetPaise, "0.00%")
    : isBudgetConfigured
      ? "0.00%"
      : "—";

  const availablePercent =
    hasPositiveBudget && typeof liveUnallocatedPaise === "bigint"
      ? formatPercentageFromPaise(liveUnallocatedPaise, totalBudgetPaise, "0.00%")
      : isBudgetConfigured
        ? "0.00%"
        : "—";

  const effectiveActiveCount =
    activeDeptCount > 0 ? activeDeptCount : totalDeptCount;
  const effectiveAllocatedDeptCount = Math.max(
    0,
    Math.min(allocatedDeptCount, effectiveActiveCount)
  );
  const effectiveUnallocatedDeptCount =
    typeof unallocatedDeptCount === "number"
      ? Math.max(0, unallocatedDeptCount)
      : Math.max(0, effectiveActiveCount - effectiveAllocatedDeptCount);

  const deptSharePercent =
    effectiveActiveCount > 0
      ? `${((effectiveAllocatedDeptCount / effectiveActiveCount) * 100).toFixed(1)}%`
      : "0.0%";

  const dotSlots = Math.min(effectiveActiveCount, 22);
  const rawFilledDots =
    effectiveActiveCount > 0
      ? Math.round((effectiveAllocatedDeptCount / effectiveActiveCount) * dotSlots)
      : 0;
  const filledDots =
    effectiveAllocatedDeptCount > 0 && rawFilledDots === 0
      ? 1
      : Math.min(dotSlots, rawFilledDots);

  return (
    <section
      aria-label="Budget summary cards"
      className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4"
    >
      {/* 1. Total Budget */}
      <div className="flex h-full items-center gap-3.5 rounded-2xl border border-indigo-500/25 bg-indigo-500/[0.06] px-5 py-4 text-card-foreground shadow-xs">
        <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-indigo-500/15 text-indigo-600 dark:text-indigo-400">
          <Layers size={20} />
        </div>

        <div className="min-w-0 flex-1">
          <p className="text-xs font-medium text-muted-foreground">
            Total Budget
          </p>
          <p
            className="mt-1 truncate text-lg font-bold tracking-tight tabular-nums text-indigo-700 dark:text-indigo-300"
            title={
              isBudgetConfigured
                ? formatInrFromPaise(totalBudgetPaise, "Not Configured")
                : "Not Configured"
            }
          >
            {isBudgetConfigured
              ? formatInrFromPaise(totalBudgetPaise, "Not Configured")
              : "Not Configured"}
          </p>
        </div>
      </div>

      {/* 2. Allocated */}
      <div className="flex h-full items-center gap-3.5 rounded-2xl border border-emerald-500/25 bg-emerald-500/[0.06] px-5 py-4 shadow-xs">
        <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-emerald-500/15 text-emerald-700 dark:text-emerald-400">
          <Layers size={20} />
        </div>

        <div className="min-w-0 flex-1">
          <p className="text-xs font-medium text-muted-foreground">
            Allocated
          </p>
          <p
            className="mt-1 truncate text-lg font-bold tracking-tight tabular-nums text-emerald-700 dark:text-emerald-400"
            title={formatInrFromPaise(liveTotalAllocatedPaise, "₹0")}
          >
            {formatInrFromPaise(liveTotalAllocatedPaise, "₹0")}
          </p>
          <p className="mt-0.5 text-xs font-medium tabular-nums text-muted-foreground">
            {allocatedPercent}
          </p>
        </div>
      </div>

      {/* 3. Available */}
      <div
        className={`flex h-full items-center gap-3.5 rounded-2xl border px-5 py-4 shadow-xs ${
          isOverBudget
            ? "border-destructive/35 bg-destructive/[0.06]"
            : "border-blue-500/25 bg-blue-500/[0.06]"
        }`}
      >
        <div
          className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl ${
            isOverBudget
              ? "bg-destructive/15 text-destructive"
              : "bg-blue-500/15 text-blue-600 dark:text-blue-400"
          }`}
        >
          <Wallet size={20} />
        </div>

        <div className="min-w-0 flex-1">
          <p className="text-xs font-medium text-muted-foreground">
            Available
          </p>
          <p
            className={`mt-1 truncate text-lg font-bold tracking-tight tabular-nums ${
              isOverBudget
                ? "text-destructive"
                : "text-blue-600 dark:text-blue-400"
            }`}
            title={
              isBudgetConfigured && typeof liveUnallocatedPaise === "bigint"
                ? formatInrFromPaise(liveUnallocatedPaise, "₹0")
                : "Not Configured"
            }
          >
            {isBudgetConfigured && typeof liveUnallocatedPaise === "bigint"
              ? formatInrFromPaise(liveUnallocatedPaise, "₹0")
              : "Not Configured"}
          </p>
          <p
            className={`mt-0.5 text-xs font-medium tabular-nums ${
              isOverBudget ? "text-destructive" : "text-muted-foreground"
            }`}
          >
            {isOverBudget
              ? `Over by ${availablePercent.replace("-", "")}`
              : availablePercent}
          </p>
        </div>
      </div>

      {/* 4. Departments */}
      <div className="flex h-full items-center gap-3.5 rounded-2xl border border-violet-500/25 bg-violet-500/[0.06] px-5 py-4 text-card-foreground shadow-xs">
        <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-violet-500/15 text-violet-600 dark:text-violet-400">
          <Users size={20} />
        </div>

        <div className="min-w-0 flex-1">
          <div className="flex items-center justify-between gap-2">
            <p className="text-xs font-medium text-muted-foreground">
              Departments
            </p>
            <span className="inline-flex items-center rounded-full border border-violet-500/25 bg-violet-500/10 px-2 py-0.5 text-[11px] font-semibold tabular-nums text-violet-700 dark:text-violet-300">
              {deptSharePercent}
            </span>
          </div>

          <p className="mt-1 flex items-baseline gap-1 text-lg font-bold tracking-tight tabular-nums text-violet-700 dark:text-violet-300">
            <span>{effectiveAllocatedDeptCount}</span>
            <span className="text-sm font-medium text-muted-foreground">
              / {effectiveActiveCount}
            </span>
          </p>

          {dotSlots > 0 && (
            <div
              aria-hidden="true"
              className="mt-1.5 flex items-center gap-0.5"
            >
              {Array.from({ length: dotSlots }, (_, idx) => (
                <span
                  key={idx}
                  className={`h-1.5 flex-1 max-w-[10px] rounded-full ${
                    idx < filledDots
                      ? "bg-emerald-500"
                      : "bg-muted-foreground/25 dark:bg-white/15"
                  }`}
                />
              ))}
            </div>
          )}

          <p className="mt-1 text-[11px] font-medium tabular-nums text-muted-foreground">
            {effectiveUnallocatedDeptCount} unallocated · {effectiveActiveCount}{" "}
            active
          </p>
        </div>
      </div>
    </section>
  );
}