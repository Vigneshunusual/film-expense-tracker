import {
  formatAbbreviatedInrFromPaise,
  formatInrFromPaise,
} from "../../utils/budgetUtils";

export default function DepartmentAllocationRow({
  item,
  draftValue,
  shorthandNote = "",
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
  const showAbbrev = effectivePaise >= 100000n;
  const fullDisplay = formatInrFromPaise(effectivePaise, "₹0");
  const abbrevDisplay = showAbbrev
    ? formatAbbreviatedInrFromPaise(effectivePaise)
    : "";

  const borderRadiusClass = `${roundTop ? "rounded-t-xl" : ""} ${
    roundBottom ? "rounded-b-xl" : ""
  }`.trim();

  return (
    <div
      className={`border-x border-b border-border bg-card px-4 py-3.5 transition-colors sm:px-5 ${
        hasTopBorder ? "border-t" : ""
      } ${borderRadiusClass} ${sectionMarginBottom ? "mb-5" : ""} ${
        isDirty ? "bg-primary/[0.02]" : ""
      }`}
    >
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        {/* Left: Department metadata */}
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="truncate text-sm font-semibold text-foreground">
              {item.name}
            </span>

            {item.is_custom && (
              <span className="inline-flex items-center rounded-full border border-violet-500/25 bg-violet-500/10 px-2 py-0.5 text-[11px] font-medium text-violet-700 dark:text-violet-300">
                Custom
              </span>
            )}

            <span
              className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium ${
                effectivePaise > 0n
                  ? "border-emerald-500/25 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
                  : "border-border bg-muted text-muted-foreground"
              }`}
            >
              {effectivePaise > 0n ? "Allocated" : "Not Allocated"}
            </span>

            {isDirty && (
              <span className="inline-flex items-center rounded-full border border-amber-500/30 bg-amber-500/12 px-2 py-0.5 text-[11px] font-medium text-amber-700 dark:text-amber-300">
                Edited
              </span>
            )}
          </div>

          <div className="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
            <span className="font-mono tracking-tight">{item.code}</span>
            {item.description && (
              <>
                <span aria-hidden="true">·</span>
                <span className="line-clamp-1">{item.description}</span>
              </>
            )}
          </div>
        </div>

        {/* Right: Editable input + live Indian currency readout */}
        <div className="flex flex-col items-stretch sm:items-end">
          {isEditable ? (
            <div className="flex flex-wrap items-center justify-between gap-2.5 sm:justify-end">
              <div className="text-left sm:text-right">
                <p
                  className={`text-xs font-medium ${
                    effectivePaise > 0n
                      ? "text-emerald-700 dark:text-emerald-400"
                      : "text-muted-foreground"
                  }`}
                >
                  {effectivePaise > 0n
                    ? showAbbrev
                      ? `${fullDisplay} (${abbrevDisplay})`
                      : fullDisplay
                    : "₹0.00"}
                </p>
              </div>

              <div className="relative w-44 sm:w-48">
                <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-sm font-medium text-muted-foreground">
                  ₹
                </span>
                <input
                  ref={registerInputRef}
                  type="text"
                  inputMode="decimal"
                  aria-label={`${item.name} allocation`}
                  aria-invalid={Boolean(error)}
                  disabled={isSaving}
                  value={draftValue}
                  onChange={onAmountChange}
                  onBlur={onAmountBlur}
                  placeholder="0"
                  className={`h-9 w-full rounded-lg border bg-background pl-7 pr-3 text-right text-sm font-medium tabular-nums outline-none transition-colors focus:ring-2 disabled:opacity-60 ${
                    error
                      ? "border-destructive focus:border-destructive focus:ring-destructive/20"
                      : "border-input focus:border-ring focus:ring-ring/20"
                  }`}
                />
              </div>
            </div>
          ) : (
            <div className="text-left sm:text-right">
              <p
                className={`text-sm font-semibold tabular-nums ${
                  effectivePaise > 0n
                    ? "text-emerald-700 dark:text-emerald-400"
                    : "text-muted-foreground"
                }`}
              >
                {effectivePaise > 0n ? fullDisplay : "₹0.00"}
              </p>
              {showAbbrev && (
                <p className="text-xs text-muted-foreground">{abbrevDisplay}</p>
              )}
            </div>
          )}

          {shorthandNote && !error && (
            <p className="mt-1 text-[11px] font-medium text-muted-foreground">
              ({shorthandNote})
            </p>
          )}

          {error && (
            <p className="mt-1 text-xs font-medium text-destructive">{error}</p>
          )}
        </div>
      </div>
    </div>
  );
}