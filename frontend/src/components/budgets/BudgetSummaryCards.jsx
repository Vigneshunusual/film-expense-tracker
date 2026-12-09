import {
  formatAbbreviatedInrFromPaise,
  formatInrFromPaise,
} from "../../utils/budgetUtils";

export default function BudgetSummaryCards({
  isBudgetConfigured,
  totalBudgetPaise,
  liveTotalAllocatedPaise,
  liveUnallocatedPaise,
  isOverBudget,
}) {
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
      {/* Card 1: Total Production Budget */}
      <div className="rounded-2xl border border-border bg-card p-5 shadow-2xs">
        <p className="text-xs font-medium text-muted-foreground">Total Budget</p>
        <p className="mt-2 text-2xl font-bold tracking-tight tabular-nums">
          {isBudgetConfigured
            ? formatAbbreviatedInrFromPaise(totalBudgetPaise)
            : "Not Configured"}
        </p>
        <p className="mt-1 text-xs text-muted-foreground tabular-nums">
          {isBudgetConfigured
            ? formatInrFromPaise(totalBudgetPaise)
            : "Set total Production budget first"}
        </p>
      </div>

      {/* Card 2: Total Allocated */}
      <div className="rounded-2xl border border-border bg-card p-5 shadow-2xs">
        <p className="text-xs font-medium text-muted-foreground">Total Allocated</p>
        <p
          className={`mt-2 text-2xl font-bold tracking-tight tabular-nums ${
            isOverBudget
              ? "text-destructive"
              : liveTotalAllocatedPaise > 0n
              ? "text-emerald-600 dark:text-emerald-400"
              : "text-foreground"
          }`}
        >
          {formatAbbreviatedInrFromPaise(liveTotalAllocatedPaise)}
        </p>
        <p className="mt-1 text-xs text-muted-foreground tabular-nums">
          {formatInrFromPaise(liveTotalAllocatedPaise)}
        </p>
      </div>

      {/* Card 3: Unallocated */}
      <div
        className={`rounded-2xl border bg-card p-5 shadow-2xs ${
          isOverBudget ? "border-destructive/50" : "border-border"
        }`}
      >
        <p className="text-xs font-medium text-muted-foreground">Unallocated</p>
        <p
          className={`mt-2 text-2xl font-bold tracking-tight tabular-nums ${
            isOverBudget
              ? "text-destructive"
              : !isBudgetConfigured
              ? "text-amber-600 dark:text-amber-400"
              : "text-foreground"
          }`}
        >
          {isBudgetConfigured
            ? formatAbbreviatedInrFromPaise(liveUnallocatedPaise)
            : "Not Configured"}
        </p>
        <p className="mt-1 text-xs text-muted-foreground tabular-nums">
          {isBudgetConfigured
            ? formatInrFromPaise(liveUnallocatedPaise)
            : "Awaiting production budget"}
        </p>
      </div>
    </div>
  );
}