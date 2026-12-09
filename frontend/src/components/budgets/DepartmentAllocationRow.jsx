import {
  formatAbbreviatedInrFromPaise,
  formatInrFromPaise,
} from "../../utils/budgetUtils";

export default function DepartmentAllocationRow({
  item,
  draftValue,
  error,
  isDirty,
  isEditable,
  isSaving,
  effectivePaise,
  roundTop,
  roundBottom,
  hasTopBorder,
  sectionMarginBottom,
  registerInputRef,
  onAmountChange,
  onAmountBlur,
}) {
  const trimmedDescription = (item.description || "").trim();
  const hasAbbreviation = effectivePaise >= 100000n;
  const abbreviatedAmount = hasAbbreviation
    ? formatAbbreviatedInrFromPaise(effectivePaise)
    : "";

  const borderClasses = [
    "border-x border-b border-border bg-card px-4 py-3.5 transition-colors sm:px-5",
    hasTopBorder ? "border-t" : "",
    roundTop ? "rounded-t-xl" : "",
    roundBottom ? "rounded-b-xl" : "",
    sectionMarginBottom ? "mb-4" : "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <div className={borderClasses}>
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between sm:gap-6">
        {/* Left: Department identity & description */}
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-medium text-foreground">{item.name}</h3>

            {item.is_custom && (
              <span className="inline-flex items-center rounded-full border border-purple-500/25 bg-purple-500/10 px-2 py-0.5 text-[11px] font-medium text-purple-700 dark:text-purple-300">
                Custom
              </span>
            )}

            {isDirty && (
              <span className="inline-flex items-center rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[11px] font-medium text-amber-700 dark:text-amber-300">
                Edited
              </span>
            )}
          </div>

          <p className="mt-1 text-xs font-normal text-muted-foreground">
            <span className="font-mono uppercase tracking-wide">
              {item.code}
            </span>
            {trimmedDescription ? ` · ${trimmedDescription}` : ""}
          </p>
        </div>

        {/* Right: Amount input (or read-only amount) + right-aligned abbreviation below */}
        <div className="flex w-full shrink-0 flex-col items-end sm:w-52">
          {isEditable ? (
            <div
              className={`flex w-full items-center rounded-lg border bg-background px-3 py-2 text-sm transition-colors ${
                error
                  ? "border-destructive ring-2 ring-destructive/15"
                  : isDirty
                    ? "border-amber-500/60 focus-within:border-amber-500 focus-within:ring-2 focus-within:ring-amber-500/15"
                    : "border-input focus-within:border-ring focus-within:ring-2 focus-within:ring-ring/20"
              } ${isSaving ? "opacity-60" : ""}`}
            >
              <span
                className="mr-2 select-none text-sm font-normal text-muted-foreground"
                aria-hidden="true"
              >
                ₹
              </span>
              <input
                ref={registerInputRef}
                type="text"
                inputMode="decimal"
                value={draftValue}
                onChange={onAmountChange}
                onBlur={onAmountBlur}
                disabled={isSaving}
                placeholder="0"
                aria-label={`Allocation amount for ${item.name}`}
                aria-invalid={Boolean(error)}
                className="w-full bg-transparent text-right text-sm font-medium tabular-nums text-foreground placeholder:text-muted-foreground/60 focus:outline-none disabled:cursor-not-allowed"
              />
            </div>
          ) : (
            <div className="py-1 text-right text-sm font-medium tabular-nums text-foreground">
              {formatInrFromPaise(effectivePaise)}
            </div>
          )}

          {abbreviatedAmount && (
            <p className="mt-1 text-right text-[11px] font-normal tabular-nums text-muted-foreground">
              ({abbreviatedAmount})
            </p>
          )}

          {error && (
            <p
              className="mt-1 text-right text-xs text-destructive"
              role="alert"
            >
              {error}
            </p>
          )}
        </div>
      </div>
    </div>
  );
}