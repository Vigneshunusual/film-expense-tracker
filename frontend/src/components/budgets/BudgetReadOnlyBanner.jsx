import { Link } from "react-router-dom";
import { AlertCircle, AlertTriangle, Lock } from "lucide-react";

import {
  formatAbbreviatedInrFromPaise,
  formatInrFromPaise,
} from "../../utils/budgetUtils";

function getReadOnlyMessage(effectiveStatus, userRole) {
  if (effectiveStatus === "COMPLETED") {
    return "This production is Completed. Budgets are locked in read-only mode.";
  }
  if (effectiveStatus === "ARCHIVED") {
    return "This production is Archived. Restore the production to edit its budget.";
  }
  if (userRole === "ACCOUNTANT") {
    return "Accountant access is read-only. Only Organization Owners and Managers can edit department allocations.";
  }
  if (userRole === "MEMBER") {
    return "Member access does not permit modifying production budgets. Only Owners and Managers can edit allocations.";
  }
  return "This budget is currently read-only.";
}

export default function BudgetReadOnlyBanner({
  productionId,
  effectiveStatus,
  userRole,
  canEditByRole,
  isStatusReadOnly,
  isReadOnly,
  isBudgetConfigured,
  isOverBudget,
  excessPaise,
  saveError,
}) {
  if (!isReadOnly && isBudgetConfigured && !isOverBudget && !saveError) {
    return null;
  }

  return (
    <div className="space-y-3">
      {isReadOnly && (
        <div className="flex items-start gap-3 rounded-xl border border-border bg-muted/50 px-4 py-3 text-sm">
          <Lock
            size={17}
            className="mt-0.5 shrink-0 text-muted-foreground"
          />
          <p className="text-muted-foreground">
            {getReadOnlyMessage(effectiveStatus, userRole)}
          </p>
        </div>
      )}

      {!isBudgetConfigured && (
        <div className="flex flex-col justify-between gap-3 rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-sm text-amber-900 dark:text-amber-200 sm:flex-row sm:items-center">
          <div className="flex items-start gap-2.5">
            <AlertTriangle size={18} className="mt-0.5 shrink-0" />
            <p>
              Production budget has not been configured. Please set the total
              production budget before allocating department budgets.
            </p>
          </div>

          {canEditByRole && !isStatusReadOnly && (
            <Link
              to={`/productions/${productionId}`}
              className="shrink-0 text-xs font-semibold underline underline-offset-2 hover:opacity-80"
            >
              Configure in Production Details
            </Link>
          )}
        </div>
      )}

      {isOverBudget && (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-xl border border-destructive/35 bg-destructive/10 px-4 py-3 text-sm text-destructive"
        >
          <AlertCircle size={18} className="mt-0.5 shrink-0" />
          <p className="font-medium">
            Department allocations exceed the total production budget by{" "}
            {formatInrFromPaise(excessPaise)} (
            {formatAbbreviatedInrFromPaise(excessPaise)}). Please adjust the
            allocations before saving.
          </p>
        </div>
      )}

      {saveError && (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-xl border border-destructive/35 bg-destructive/10 px-4 py-3 text-sm text-destructive"
        >
          <AlertCircle size={18} className="mt-0.5 shrink-0" />
          <p>{saveError}</p>
        </div>
      )}
    </div>
  );
}