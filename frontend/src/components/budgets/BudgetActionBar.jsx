import { RotateCcw, Save } from "lucide-react";

import {
  formatAbbreviatedInrFromPaise,
  formatInrFromPaise,
} from "../../utils/budgetUtils";

export default function BudgetActionBar({
  isReadOnly,
  isDirty,
  dirtyCount,
  hasInputErrors,
  isOverBudget,
  excessPaise,
  isBudgetConfigured,
  isSaving,
  onCancel,
  onSave,
}) {
  if (isReadOnly) {
    return null;
  }

  return (
    <div className="sticky bottom-3 z-20 rounded-2xl border border-border bg-card/95 px-4 py-3 shadow-lg backdrop-blur-sm sm:px-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="text-xs text-muted-foreground">
          {hasInputErrors ? (
            <span className="font-medium text-destructive">
              Fix highlighted input errors before saving.
            </span>
          ) : isOverBudget ? (
            <span className="font-medium text-destructive">
              Total exceeds budget by {formatInrFromPaise(excessPaise)} (
              {formatAbbreviatedInrFromPaise(excessPaise)}).
            </span>
          ) : !isBudgetConfigured && isDirty ? (
            <span className="font-medium text-amber-700 dark:text-amber-300">
              Configure total production budget before saving allocations.
            </span>
          ) : isDirty ? (
            <span>
              <strong className="text-foreground">{dirtyCount}</strong>{" "}
              {dirtyCount === 1 ? "department has" : "departments have"} unsaved
              changes.
            </span>
          ) : (
            <span>All department allocations are up to date.</span>
          )}
        </div>

        <div className="flex items-center justify-end gap-2.5">
          <button
            type="button"
            disabled={!isDirty || isSaving}
            onClick={onCancel}
            className="inline-flex h-9 items-center justify-center gap-1.5 rounded-xl border border-border bg-background px-4 text-sm font-medium transition-colors hover:bg-accent disabled:opacity-50"
          >
            <RotateCcw size={14} />
            Cancel
          </button>

          <button
            type="button"
            disabled={
              !isDirty ||
              hasInputErrors ||
              isOverBudget ||
              !isBudgetConfigured ||
              isSaving
            }
            onClick={onSave}
            className="inline-flex h-9 items-center justify-center gap-1.5 rounded-xl bg-primary px-4 text-sm font-medium text-primary-foreground transition-opacity hover:opacity-90 disabled:opacity-50"
          >
            <Save size={14} />
            {isSaving ? "Saving..." : "Save Changes"}
          </button>
        </div>
      </div>
    </div>
  );
}