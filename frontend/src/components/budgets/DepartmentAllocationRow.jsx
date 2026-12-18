import { useEffect, useRef } from "react";
import { X } from "lucide-react";

import {
  MAX_ALLOCATED_PAISE,
  decimalToEditableString,
  formatAbbreviatedInrFromPaise,
  formatInrFromPaise,
  paiseToDecimalString,
} from "../../utils/budgetUtils";

const QUICK_ADD_OPTIONS = [
  { label: "+10K", paise: 1000000n },
  { label: "+50K", paise: 5000000n },
  { label: "+1L", paise: 10000000n },
];

function formatOneDecimalShare(partPaise, totalPaise) {
  if (
    typeof partPaise !== "bigint" ||
    typeof totalPaise !== "bigint" ||
    partPaise <= 0n ||
    totalPaise <= 0n
  ) {
    return { text: "—", numeric: 0 };
  }

  const tenths = (partPaise * 1000n + totalPaise / 2n) / totalPaise;
  const clampedTenths = tenths > 1000n ? 1000n : tenths;
  const whole = clampedTenths / 10n;
  const dec = clampedTenths % 10n;

  return {
    text: `${whole}.${dec}%`,
    numeric: Number(clampedTenths) / 10,
  };
}

export default function DepartmentAllocationRow({
  variant = "table",
  item,
  draftValue,
  error,
  isDirty,
  isEditable,
  isSaving,
  effectivePaise,
  totalAllocatedPaise = 0n,
  hasBottomBorder = true,
  registerInputRef,
  onInputFocus,
  onAmountChange,
  onQuickAction,
  onAmountBlur,
}) {
  const isPointerFocusingRef = useRef(false);
  const rafIdRef = useRef(null);

  useEffect(() => {
    return () => {
      if (rafIdRef.current !== null) {
        cancelAnimationFrame(rafIdRef.current);
      }
    };
  }, []);

  const handleMouseDown = (event) => {
    isPointerFocusingRef.current = document.activeElement !== event.currentTarget;
  };

  const handleMouseUp = (event) => {
    if (!isPointerFocusingRef.current) {
      return;
    }
    isPointerFocusingRef.current = false;

    const input = event.currentTarget;
    if (
      typeof input.setSelectionRange === "function" &&
      input.selectionStart === input.selectionEnd
    ) {
      const len = input.value.length;
      try {
        input.setSelectionRange(len, len);
      } catch {
        // Ignore selection errors on unsupported input states.
      }
    }
  };

  const handleFocus = (event) => {
    onInputFocus?.();
    const input = event.currentTarget;

    // Preserve exact caret position restored by useBudgetDraft across section moves.
    if (input.dataset.restoringFocus === "1") {
      isPointerFocusingRef.current = false;
      return;
    }

    // Pointer clicks finalize caret placement inside handleMouseUp.
    if (isPointerFocusingRef.current) {
      return;
    }

    const valueAtFocus = input.value;
    if (rafIdRef.current !== null) {
      cancelAnimationFrame(rafIdRef.current);
    }

    rafIdRef.current = requestAnimationFrame(() => {
      rafIdRef.current = null;
      if (
        document.activeElement === input &&
        input.value === valueAtFocus &&
        typeof input.setSelectionRange === "function"
      ) {
        const len = input.value.length;
        try {
          input.setSelectionRange(len, len);
        } catch {
          // Ignore selection errors on unsupported input states.
        }
      }
    });
  };

  const handleBlur = () => {
    isPointerFocusingRef.current = false;
    if (rafIdRef.current !== null) {
      cancelAnimationFrame(rafIdRef.current);
      rafIdRef.current = null;
    }
    onAmountBlur();
  };

  const emitSyntheticValue = (nextValue) => {
    const handler = onQuickAction || onAmountChange;
    handler({
      target: {
        value: nextValue,
        selectionStart: nextValue.length,
        selectionEnd: nextValue.length,
      },
    });
  };

  const handleQuickAdd = (deltaPaise) => {
    if (!isEditable || isSaving) {
      return;
    }
    const basePaise = typeof effectivePaise === "bigint" ? effectivePaise : 0n;
    const sum = basePaise + deltaPaise;
    const nextPaise = sum > MAX_ALLOCATED_PAISE ? MAX_ALLOCATED_PAISE : sum;
    emitSyntheticValue(decimalToEditableString(paiseToDecimalString(nextPaise)));
  };

  const handleClearAmount = () => {
    if (!isEditable || isSaving) {
      return;
    }
    emitSyntheticValue("0");
  };

  const trimmedDescription = (item.description || "").trim();
  const isInactive = item?.is_department_active === false;
  const isFunded = typeof effectivePaise === "bigint" && effectivePaise > 0n;
  const hasAbbreviation =
    typeof effectivePaise === "bigint" && effectivePaise >= 100000n;
  const abbreviatedAmount = hasAbbreviation
    ? formatAbbreviatedInrFromPaise(effectivePaise)
    : "";

  const share = formatOneDecimalShare(effectivePaise, totalAllocatedPaise);

  const inputShellClass = `flex h-9 w-full items-center gap-1.5 rounded-lg border px-2.5 text-sm transition-all ${
    error
      ? "border-destructive bg-destructive/[0.04] ring-2 ring-destructive/15"
      : isDirty
        ? "border-amber-500/60 bg-amber-500/[0.06] focus-within:border-amber-500 focus-within:bg-background focus-within:ring-2 focus-within:ring-amber-500/20 dark:focus-within:bg-white/[0.06]"
        : isFunded
          ? "border-emerald-500/30 bg-emerald-500/[0.03] hover:border-emerald-500/50 focus-within:border-emerald-500 focus-within:bg-background focus-within:ring-2 focus-within:ring-emerald-500/20 dark:bg-emerald-500/[0.04] dark:focus-within:bg-white/[0.06]"
          : "border-border/70 bg-muted/45 hover:border-border hover:bg-muted/60 focus-within:border-ring focus-within:bg-background focus-within:ring-2 focus-within:ring-ring/20 dark:border-white/10 dark:bg-white/[0.04] dark:hover:border-white/20 dark:focus-within:bg-white/[0.06]"
  } ${isSaving ? "opacity-60" : ""}`;

  const renderInputControl = (alignRightInput = true) =>
    isEditable ? (
      <div className={inputShellClass}>
        <span
          className={`select-none text-xs font-medium ${
            error
              ? "text-destructive"
              : isDirty
                ? "text-amber-600 dark:text-amber-400"
                : isFunded
                  ? "text-emerald-600 dark:text-emerald-400"
                  : "text-muted-foreground"
          }`}
          aria-hidden="true"
        >
          ₹
        </span>
        <input
          ref={registerInputRef}
          type="text"
          inputMode="decimal"
          value={draftValue}
          onMouseDown={handleMouseDown}
          onMouseUp={handleMouseUp}
          onFocus={handleFocus}
          onChange={onAmountChange}
          onBlur={handleBlur}
          disabled={isSaving}
          placeholder="0"
          aria-label={`Allocation amount for ${item.name}`}
          aria-invalid={Boolean(error)}
          className={`min-w-0 flex-1 bg-transparent text-sm tabular-nums placeholder:text-muted-foreground/50 focus:outline-none disabled:cursor-not-allowed ${
            alignRightInput ? "text-right" : "text-left"
          } ${
            isFunded || isDirty
              ? "font-semibold text-foreground"
              : "font-medium text-muted-foreground focus:text-foreground"
          }`}
        />
        {abbreviatedAmount && (
          <span className="shrink-0 text-[11px] font-medium tabular-nums text-muted-foreground">
            ({abbreviatedAmount})
          </span>
        )}
        {isFunded && !isSaving && (
          <button
            type="button"
            tabIndex={-1}
            title={`Clear ${item.name} allocation`}
            aria-label={`Clear ${item.name} allocation`}
            onMouseDown={(event) => event.preventDefault()}
            onClick={handleClearAmount}
            className="shrink-0 rounded p-0.5 text-muted-foreground/80 transition-colors hover:bg-muted hover:text-foreground"
          >
            <X size={12} />
          </button>
        )}
      </div>
    ) : (
      <div className="flex h-9 w-full items-center justify-end px-1 text-sm font-semibold tabular-nums text-foreground">
        {formatInrFromPaise(effectivePaise)}
      </div>
    );

  const renderQuickAddChips = (alignClass = "justify-end") =>
    isEditable ? (
      <div
        className={`flex items-center gap-1 ${alignClass} opacity-100 transition-opacity lg:opacity-0 lg:group-hover:opacity-100 lg:group-focus-within:opacity-100`}
      >
        {QUICK_ADD_OPTIONS.map((option) => (
          <button
            key={option.label}
            type="button"
            tabIndex={-1}
            disabled={isSaving}
            onMouseDown={(event) => event.preventDefault()}
            onClick={() => handleQuickAdd(option.paise)}
            className="rounded-md border border-border/80 bg-muted/60 px-1.5 py-0.5 text-[10px] font-medium tabular-nums text-muted-foreground transition-colors hover:border-foreground/25 hover:bg-accent hover:text-foreground disabled:opacity-50 dark:border-white/10 dark:bg-white/[0.04]"
          >
            {option.label}
          </button>
        ))}
      </div>
    ) : null;

  if (variant === "grid") {
    const cardStateClasses = error
      ? "border-destructive/40 bg-destructive/[0.03]"
      : isDirty
        ? "border-amber-500/45 bg-amber-500/[0.03]"
        : isFunded && !isInactive
          ? "border-emerald-500/25 bg-emerald-500/[0.025] hover:border-emerald-500/40"
          : "border-border bg-card hover:border-foreground/20 dark:border-white/10 dark:hover:border-white/20";

    return (
      <div
        className={`group flex flex-col justify-between gap-3 rounded-xl border p-4 transition-all ${cardStateClasses}`}
      >
        <div className="space-y-1.5">
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-1.5">
                <h3
                  className={`truncate text-sm font-semibold ${
                    isInactive ? "text-muted-foreground" : "text-foreground"
                  }`}
                >
                  {item.name}
                </h3>
                {item?.is_custom && (
                  <span className="inline-flex items-center rounded border border-border bg-muted/60 px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground">
                    Custom
                  </span>
                )}
                {isInactive && (
                  <span className="inline-flex items-center rounded border border-border bg-muted px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground">
                    Inactive
                  </span>
                )}
                {isDirty && (
                  <span className="inline-flex items-center rounded border border-amber-500/30 bg-amber-500/10 px-1.5 py-0.5 text-[10px] font-medium text-amber-700 dark:text-amber-300">
                    Edited
                  </span>
                )}
              </div>
              <p className="mt-0.5 font-mono text-[10px] uppercase tracking-wider text-muted-foreground/80">
                {item.code}
              </p>
            </div>

            {isFunded && !isInactive && share.numeric > 0 && (
              <span className="shrink-0 rounded-full border border-emerald-500/25 bg-emerald-500/10 px-2 py-0.5 text-[11px] font-semibold tabular-nums text-emerald-700 dark:text-emerald-400">
                {share.text}
              </span>
            )}
          </div>

          <p className="line-clamp-2 min-h-[2rem] text-xs leading-relaxed text-muted-foreground">
            {trimmedDescription ||
              (item?.is_custom ? "Custom production department" : "—")}
          </p>
        </div>

        <div className="space-y-1.5">
          {renderInputControl(false)}

          {error ? (
            <p className="text-xs text-destructive" role="alert">
              {error}
            </p>
          ) : (
            <div className="flex min-h-[1.25rem] items-center justify-end">
              {renderQuickAddChips("justify-end")}
            </div>
          )}
        </div>
      </div>
    );
  }

  return (
    <div
      className={`group grid grid-cols-1 items-center gap-3 bg-card px-4 py-3 transition-colors hover:bg-muted/25 dark:hover:bg-white/[0.02] sm:px-5 lg:grid-cols-[minmax(180px,1.25fr)_minmax(200px,2.2fr)_110px_148px_220px] ${
        hasBottomBorder ? "border-b border-border/80" : ""
      } ${isDirty ? "bg-amber-500/[0.02]" : ""}`}
    >
      {/* Col 1: Department + Code */}
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-1.5">
          <h3
            className={`text-sm font-semibold ${
              isInactive
                ? "text-muted-foreground"
                : isFunded || isDirty
                  ? "text-foreground"
                  : "text-foreground/90"
            }`}
          >
            {item.name}
          </h3>
          {item?.is_custom && (
            <span className="inline-flex items-center rounded border border-border bg-muted/60 px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground">
              Custom
            </span>
          )}
          {isInactive && (
            <span className="inline-flex items-center rounded border border-border bg-muted px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground">
              Inactive
            </span>
          )}
          {isDirty && (
            <span className="inline-flex items-center rounded border border-amber-500/30 bg-amber-500/10 px-1.5 py-0.5 text-[10px] font-medium text-amber-700 dark:text-amber-300">
              Edited
            </span>
          )}
        </div>
        <p className="mt-0.5 font-mono text-[10px] uppercase tracking-wider text-muted-foreground/80">
          {item.code}
        </p>
      </div>

      {/* Col 2: Description */}
      <div className="min-w-0 text-xs leading-relaxed text-muted-foreground">
        <p className="line-clamp-2">
          {trimmedDescription || (item?.is_custom ? "Custom department" : "—")}
        </p>
      </div>

      {/* Col 3: % Share of Allocated */}
      <div className="flex items-center justify-between gap-2 lg:flex-col lg:items-end lg:justify-center lg:gap-1">
        <span className="text-[11px] font-medium text-muted-foreground lg:hidden">
          Share
        </span>
        <span
          className={`text-xs font-semibold tabular-nums ${
            isFunded && share.numeric > 0
              ? "text-emerald-600 dark:text-emerald-400"
              : "text-muted-foreground/60"
          }`}
        >
          {share.text}
        </span>
        <div className="h-1 w-20 overflow-hidden rounded-full bg-muted lg:w-full">
          {share.numeric > 0 && (
            <div
              className="h-full rounded-full bg-emerald-500 transition-all duration-300"
              style={{ width: `${Math.max(3, share.numeric)}%` }}
            />
          )}
        </div>
      </div>

      {/* Col 4: Quick Add */}
      <div className="flex items-center justify-between gap-2 lg:justify-center">
        <span className="text-[11px] font-medium text-muted-foreground lg:hidden">
          Quick Add
        </span>
        {renderQuickAddChips("justify-center")}
      </div>

      {/* Col 5: Allocation Input */}
      <div className="flex w-full flex-col items-end">
        {renderInputControl(true)}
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
  );
}