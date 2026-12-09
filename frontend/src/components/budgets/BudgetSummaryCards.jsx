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
  const hasConfiguredBudget =
    Boolean(isBudgetConfigured) && totalBudgetPaise !== null;
  const allocatedPaise = liveTotalAllocatedPaise ?? 0n;
  const hasUnallocated =
    hasConfiguredBudget && liveUnallocatedPaise !== null;
  const isNegativeUnallocated =
    hasUnallocated && (isOverBudget || liveUnallocatedPaise < 0n);

  return (
    <section
      aria-label="Budget summary"
      className="grid grid-cols-1 gap-4 md:grid-cols-3"
    >
      {/* Card 1: Total Production Budget */}
      <div className="rounded-[14px] border border-border bg-card px-5 py-4 shadow-xs">
        <p className="text-[13px] font-normal text-muted-foreground">
          Total Production Budget
        </p>
        {hasConfiguredBudget ? (
          <>
            <p className="mt-2 text-2xl font-semibold tracking-tight tabular-nums text-emerald-600 dark:text-emerald-400">
              {formatInrFromPaise(totalBudgetPaise, "Not Configured", {
                includeSymbol: false,
              })}
            </p>
            <p className="mt-1 text-xs font-normal tabular-nums text-muted-foreground">
              ({formatAbbreviatedInrFromPaise(totalBudgetPaise)})
            </p>
          </>
        ) : (
          <>
            <p className="mt-2 text-xl font-medium text-muted-foreground">
              Not Configured
            </p>
            <p className="mt-1 text-xs font-normal text-muted-foreground">
              Set total budget in Production settings
            </p>
          </>
        )}
      </div>

      {/* Card 2: Total Allocated */}
      <div className="rounded-[14px] border border-border bg-card px-5 py-4 shadow-xs">
        <p className="text-[13px] font-normal text-muted-foreground">
          Total Allocated
        </p>
        <p className="mt-2 text-2xl font-semibold tracking-tight tabular-nums text-blue-600 dark:text-blue-400">
          {formatInrFromPaise(allocatedPaise, "Not Configured", {
            includeSymbol: false,
          })}
        </p>
        <p className="mt-1 text-xs font-normal tabular-nums text-muted-foreground">
          ({formatAbbreviatedInrFromPaise(allocatedPaise)})
        </p>
      </div>

      {/* Card 3: Unallocated */}
      <div
        className={`rounded-[14px] border bg-card px-5 py-4 shadow-xs ${
          isNegativeUnallocated
            ? "border-destructive/40"
            : "border-border"
        }`}
      >
        <p className="text-[13px] font-normal text-muted-foreground">
          Unallocated
        </p>
        {hasUnallocated ? (
          <>
            <p
              className={`mt-2 text-2xl font-semibold tracking-tight tabular-nums ${
                isNegativeUnallocated
                  ? "text-destructive"
                  : "text-amber-600 dark:text-amber-400"
              }`}
            >
              {formatInrFromPaise(liveUnallocatedPaise, "Not Configured", {
                includeSymbol: false,
              })}
            </p>
            <p
              className={`mt-1 text-xs font-normal tabular-nums ${
                isNegativeUnallocated
                  ? "text-destructive"
                  : "text-muted-foreground"
              }`}
            >
              ({formatAbbreviatedInrFromPaise(liveUnallocatedPaise)})
              {isNegativeUnallocated ? " — Over budget" : ""}
            </p>
          </>
        ) : (
          <>
            <p className="mt-2 text-xl font-medium text-muted-foreground">
              Not Configured
            </p>
            <p className="mt-1 text-xs font-normal text-muted-foreground">
              Requires a configured production budget
            </p>
          </>
        )}
      </div>
    </section>
  );
}