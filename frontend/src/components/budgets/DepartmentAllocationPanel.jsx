import { useId, useMemo, useState } from "react";
import {
  AlertCircle,
  Building2,
  Check,
  CheckCircle2,
  Clock,
  Loader2,
  Lock,
  X,
} from "lucide-react";

import {
  decimalToEditableString,
  formatCompactUnitFromPaise,
  formatInrWithCompactFromPaise,
  paiseToDecimalString,
  parseAllocationInput,
  parseAmountToPaise,
} from "../../utils/budgetUtils";
import { extractApiErrorMessage } from "../../utils/productionUtils";

function DepartmentAllocationForm({
  department,
  summaryTotalBudgetPaise = null,
  summaryTotalAllocatedPaise = 0n,
  canEdit = false,
  isReadOnly = false,
  readOnlyReason = "",
  onClose,
  onSave,
}) {
  const inputId = useId();
  const [rawInput, setRawInput] = useState(() => {
    const existingVal = decimalToEditableString(department.allocated_amount);
    return existingVal === "0" && !department.department_budget_id
      ? ""
      : existingVal;
  });
  const [submitError, setSubmitError] = useState("");
  const [isSaving, setIsSaving] = useState(false);

  const initialPaise = useMemo(
    () => parseAmountToPaise(department.allocated_amount) ?? 0n,
    [department.allocated_amount]
  );

  const parsed = parseAllocationInput(rawInput);
  const isParsedValid =
    !parsed.error &&
    !parsed.isIncompleteShorthand &&
    typeof parsed.paise === "bigint";

  const hasExistingAllocationRecord =
    department.department_budget_id !== null &&
    department.department_budget_id !== undefined;

  const effectiveDraftPaise =
    isParsedValid && parsed.paise !== null ? parsed.paise : initialPaise;

  const projectedTotalAllocatedPaise =
    summaryTotalAllocatedPaise - initialPaise + effectiveDraftPaise;

  const hasBudgetCeiling =
    typeof summaryTotalBudgetPaise === "bigint" && summaryTotalBudgetPaise >= 0n;

  const projectedUnallocatedPaise = hasBudgetCeiling
    ? summaryTotalBudgetPaise - projectedTotalAllocatedPaise
    : null;

  const isOverBudget =
    typeof projectedUnallocatedPaise === "bigint" &&
    projectedUnallocatedPaise < 0n;

  const isZeroForNewAllocation =
    !hasExistingAllocationRecord &&
    isParsedValid &&
    parsed.paise !== null &&
    parsed.paise === 0n;

  const isInactiveIdentity = department.is_department_active === false;
  const panelEditable = canEdit && !isReadOnly && !isInactiveIdentity;

  const validationError = !panelEditable
    ? ""
    : !isParsedValid
      ? parsed.error
      : isZeroForNewAllocation
        ? "New allocation must be greater than ₹0."
        : isOverBudget
          ? "Allocated amount exceeds remaining production budget."
          : "";

  const isDirty =
    isParsedValid &&
    parsed.paise !== null &&
    (parsed.paise !== initialPaise || !hasExistingAllocationRecord);

  const canSubmit =
    panelEditable &&
    !isSaving &&
    isParsedValid &&
    parsed.paise !== null &&
    !validationError &&
    isDirty;

  const compactBadge =
    isParsedValid && parsed.paise !== null
      ? formatCompactUnitFromPaise(parsed.paise)
      : "";

  const equivalentDisplay =
    isParsedValid && parsed.paise !== null
      ? formatInrWithCompactFromPaise(parsed.paise, "₹0")
      : null;

  const handleSubmit = async (event) => {
    event.preventDefault();

    if (!canSubmit || parsed.paise === null) {
      return;
    }

    const decimalAmount = paiseToDecimalString(parsed.paise);
    const payloadItem = hasExistingAllocationRecord
      ? { id: department.department_budget_id, allocated_amount: decimalAmount }
      : department.is_custom && department.custom_department_id != null
        ? {
            custom_department_id: department.custom_department_id,
            allocated_amount: decimalAmount,
          }
        : {
            department_template_id: department.department_template_id,
            allocated_amount: decimalAmount,
          };

    try {
      setIsSaving(true);
      setSubmitError("");
      await onSave?.(payloadItem, department);
    } catch (error) {
      setSubmitError(
        extractApiErrorMessage(error, "Failed to save department allocation.")
      );
    } finally {
      setIsSaving(false);
    }
  };

  const handleResetOrClose = () => {
    if (isDirty && panelEditable && hasExistingAllocationRecord) {
      const existingVal = decimalToEditableString(department.allocated_amount);
      setRawInput(existingVal);
      setSubmitError("");
      return;
    }
    onClose?.();
  };

  const panelContent = (
    <div className="flex h-full flex-col rounded-2xl border border-border/80 bg-card text-card-foreground shadow-sm">
      {/* Header */}
      <div className="flex items-start justify-between gap-3 border-b border-border/80 px-5 py-3.5">
        <div className="min-w-0">
          <h2 className="truncate text-sm font-semibold tracking-tight text-foreground">
            Department Allocation – {department.name}
          </h2>

          {/* Explicit Save State indicator */}
          <div className="mt-1 flex items-center gap-2">
            {hasExistingAllocationRecord ? (
              isDirty ? (
                <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/12 px-2 py-0.5 text-[10px] font-semibold text-amber-700 dark:text-amber-300">
                  <Clock size={11} />
                  Unsaved changes
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/12 px-2 py-0.5 text-[10px] font-semibold text-emerald-700 dark:text-emerald-300">
                  <CheckCircle2 size={11} />
                  Saved · {formatInrWithCompactFromPaise(initialPaise, "₹0")}
                </span>
              )
            ) : (
              <span className="inline-flex items-center rounded-full bg-violet-500/12 px-2 py-0.5 text-[10px] font-semibold text-violet-700 dark:text-violet-300">
                New allocation draft (unsaved)
              </span>
            )}
          </div>
        </div>

        <button
          type="button"
          onClick={onClose}
          disabled={isSaving}
          aria-label="Close department allocation panel"
          className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-accent hover:text-foreground disabled:opacity-50"
        >
          <X size={16} />
        </button>
      </div>

      {/* Department summary identity */}
      <div className="border-b border-border/70 px-5 py-3.5">
        <div className="flex items-start gap-3">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-violet-500/12 text-violet-600 dark:text-violet-400">
            <Building2 size={17} />
          </div>

          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <p className="truncate text-sm font-semibold text-foreground">
                {department.name}
              </p>

              <span
                className={`inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-medium ${
                  department.is_custom
                    ? "bg-violet-500/12 text-violet-700 dark:text-violet-300"
                    : "bg-muted text-muted-foreground"
                }`}
              >
                {department.is_custom ? "Custom" : "Built-in"}
              </span>
            </div>

            {/* Built-in descriptions only; never invent descriptions for custom departments */}
            {!department.is_custom && department.description ? (
              <p className="mt-1 text-xs leading-relaxed text-muted-foreground">
                {department.description}
              </p>
            ) : null}
          </div>
        </div>
      </div>

      {/* Form */}
      <form
        onSubmit={handleSubmit}
        className="flex flex-1 flex-col justify-between p-5"
      >
        <div className="space-y-4">
          {!panelEditable && (
            <div className="flex items-start gap-2 rounded-xl border border-amber-500/30 bg-amber-500/10 px-3 py-2.5 text-xs text-amber-800 dark:text-amber-300">
              <Lock size={14} className="mt-0.5 shrink-0" />
              <span>
                {isInactiveIdentity
                  ? "This department is inactive and its historical allocation is read-only."
                  : readOnlyReason ||
                    "You have view-only access to department allocations."}
              </span>
            </div>
          )}

          {/* Amount Input */}
          <div>
            <label
              htmlFor={inputId}
              className="block text-xs font-semibold text-foreground"
            >
              Allocated Amount <span className="text-destructive">*</span>
            </label>

            <div className="relative mt-1.5">
              <span className="pointer-events-none absolute top-1/2 left-3.5 -translate-y-1/2 text-sm font-semibold text-foreground">
                ₹
              </span>

              <input
                id={inputId}
                type="text"
                inputMode="decimal"
                disabled={!panelEditable || isSaving}
                placeholder="e.g. 100000 or 10L"
                value={rawInput}
                onChange={(event) => {
                  setRawInput(event.target.value);
                  if (submitError) {
                    setSubmitError("");
                  }
                }}
                className={`h-11 w-full rounded-xl border bg-background pr-16 pl-8 text-sm font-semibold tabular-nums outline-none transition-colors disabled:bg-muted/50 disabled:text-muted-foreground ${
                  validationError || submitError
                    ? "border-destructive focus:border-destructive focus:ring-2 focus:ring-destructive/20"
                    : "border-input focus:border-violet-500 focus:ring-2 focus:ring-violet-500/20"
                }`}
              />

              {compactBadge && (
                <span className="pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 rounded-md bg-violet-500/12 px-2 py-0.5 text-[11px] font-semibold text-violet-700 dark:text-violet-300">
                  {compactBadge}
                </span>
              )}
            </div>

            {equivalentDisplay ? (
              <p className="mt-1.5 text-xs font-medium text-violet-700 dark:text-violet-300">
                Equivalent: {equivalentDisplay}
              </p>
            ) : (
              <p className="mt-1.5 text-[11px] text-muted-foreground">
                Enter amount (e.g., 10000 = 10K, 1000000 = 10L)
              </p>
            )}

            {(validationError || submitError) && (
              <div className="mt-2 flex items-start gap-1.5 text-xs font-medium text-destructive">
                <AlertCircle size={13} className="mt-0.5 shrink-0" />
                <span>{submitError || validationError}</span>
              </div>
            )}
          </div>

          {/* Remaining Budget Highlight + Financial Impact Strip */}
          <div
            className={`rounded-xl border px-3.5 py-2.5 ${
              isOverBudget
                ? "border-destructive/30 bg-destructive/10"
                : "border-emerald-500/25 bg-emerald-500/[0.06]"
            }`}
          >
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] font-medium text-muted-foreground">
                Remaining Budget After Save
              </span>
              <span
                className={`text-sm font-bold tabular-nums ${
                  isOverBudget
                    ? "text-destructive"
                    : "text-emerald-700 dark:text-emerald-400"
                }`}
              >
                {typeof projectedUnallocatedPaise === "bigint"
                  ? formatInrWithCompactFromPaise(
                      projectedUnallocatedPaise,
                      "₹0"
                    )
                  : "Not Set"}
              </span>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2">
            <div className="rounded-xl border border-border/70 bg-muted/30 p-2.5">
              <p className="text-[10px] font-medium text-muted-foreground">
                Production Budget
              </p>
              <p className="mt-1 truncate text-xs font-bold tabular-nums text-violet-700 dark:text-violet-300">
                {formatInrWithCompactFromPaise(
                  summaryTotalBudgetPaise,
                  "Not Set"
                )}
              </p>
            </div>

            <div className="rounded-xl border border-border/70 bg-muted/30 p-2.5">
              <p className="text-[10px] font-medium text-muted-foreground">
                Projected Allocated
              </p>
              <p className="mt-1 truncate text-xs font-bold tabular-nums text-foreground">
                {formatInrWithCompactFromPaise(
                  projectedTotalAllocatedPaise,
                  "₹0"
                )}
              </p>
            </div>
          </div>
        </div>

        {/* Footer buttons */}
        <div className="mt-5 flex items-center justify-end gap-2.5 border-t border-border/70 pt-4">
          <button
            type="button"
            disabled={isSaving}
            onClick={handleResetOrClose}
            className="inline-flex h-9 items-center justify-center rounded-xl border border-border bg-background px-4 text-xs font-medium text-foreground transition-colors hover:bg-accent disabled:opacity-50"
          >
            {isDirty && hasExistingAllocationRecord ? "Reset" : "Cancel"}
          </button>

          {panelEditable && (
            <button
              type="submit"
              disabled={!canSubmit}
              className="inline-flex h-9 items-center justify-center gap-1.5 rounded-xl bg-violet-600 px-4 text-xs font-medium text-white shadow-xs transition-colors hover:bg-violet-700 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {isSaving ? (
                <>
                  <Loader2 size={14} className="animate-spin" />
                  Saving...
                </>
              ) : (
                <>
                  <Check size={14} />
                  Save Allocation
                </>
              )}
            </button>
          )}
        </div>
      </form>
    </div>
  );

  return (
    <>
      {/* Desktop sticky side panel */}
      <aside
        aria-label="Department Allocation Panel"
        className="hidden xl:block xl:w-[370px] xl:shrink-0"
      >
        <div className="sticky top-4">{panelContent}</div>
      </aside>

      {/* Mobile / tablet modal drawer */}
      <div
        className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-0 backdrop-blur-[2px] sm:items-center sm:p-4 xl:hidden"
        onClick={() => {
          if (!isSaving) {
            onClose?.();
          }
        }}
      >
        <div
          role="dialog"
          aria-modal="true"
          aria-label={`Department Allocation - ${department.name}`}
          onClick={(event) => event.stopPropagation()}
          className="w-full max-w-md rounded-t-2xl sm:rounded-2xl"
        >
          {panelContent}
        </div>
      </div>
    </>
  );
}

/**
 * Right-side detail panel wrapper keying form state by department identity.
 */
export default function DepartmentAllocationPanel({
  department,
  ...props
}) {
  if (!department) {
    return null;
  }

  const formKey = department.is_custom
    ? `CD:${department.custom_department_id ?? department.name}`
    : `TP:${department.department_template_id ?? department.name}`;

  return (
    <DepartmentAllocationForm
      key={`${formKey}:${department.department_budget_id ?? "new"}:${department.allocated_amount ?? ""}`}
      department={department}
      {...props}
    />
  );
}
