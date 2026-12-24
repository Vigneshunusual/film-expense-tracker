import { useEffect, useId, useState } from "react";
import { Loader2, Plus, X } from "lucide-react";

import {
  extractApiErrorMessage,
  extractApiFieldErrors,
} from "../../utils/productionUtils";

function AddExtensionDaysModalInner({
  scheduleName = "",
  existingDays = [],
  nextDayNumber = 8,
  isSubmitting = false,
  onSubmit,
  onClose,
}) {
  const titleId = useId();

  const [count, setCount] = useState("1");
  const [copyFromDayId, setCopyFromDayId] = useState("");
  const [includeAmounts, setIncludeAmounts] = useState(false);

  const [fieldErrors, setFieldErrors] = useState({});
  const [generalError, setGeneralError] = useState("");

  const trimmedCount = String(count).trim();
  const parsedCount = Number(trimmedCount);
  const isCountValid =
    trimmedCount !== "" &&
    Number.isInteger(parsedCount) &&
    parsedCount >= 1 &&
    parsedCount <= 30;

  const liveCountError =
    trimmedCount !== "" && !isCountValid
      ? "Extension day count must be a whole number between 1 and 30."
      : "";

  const countError = fieldErrors.count || liveCountError;

  useEffect(() => {
    const handleKeyDown = (event) => {
      if (event.key === "Escape" && !isSubmitting) {
        onClose();
      }
    };

    document.addEventListener("keydown", handleKeyDown);

    return () => {
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [isSubmitting, onClose]);

  const handleSubmit = async (event) => {
    event.preventDefault();

    if (isSubmitting) return;

    const nextErrors = {};

    if (!isCountValid) {
      nextErrors.count =
        "Extension day count must be a whole number between 1 and 30.";
    }

    if (Object.keys(nextErrors).length > 0) {
      setFieldErrors(nextErrors);
      setGeneralError("");
      return;
    }

    setFieldErrors({});
    setGeneralError("");

    try {
      await onSubmit({
        count: parsedCount,
        copy_structure_from_day_id: copyFromDayId
          ? Number(copyFromDayId)
          : null,
        include_amounts: copyFromDayId
          ? includeAmounts
          : false,
      });
    } catch (error) {
      setFieldErrors(extractApiFieldErrors(error));

      setGeneralError(
        extractApiErrorMessage(
          error,
          "Unable to add extension shooting days."
        )
      );
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-sm"
      onClick={(event) => {
        if (
          event.target === event.currentTarget &&
          !isSubmitting
        ) {
          onClose();
        }
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="w-full max-w-md rounded-2xl border border-border bg-card p-6 text-card-foreground shadow-xl"
      >
        {/* HEADER */}

        <div className="flex items-start justify-between gap-4 border-b border-border pb-4">
          <div>
            <h2
              id={titleId}
              className="text-lg font-semibold text-foreground"
            >
              Add Extension Shooting Days
            </h2>

            <p className="mt-0.5 text-sm text-muted-foreground">
              Extend {scheduleName} starting from Day {nextDayNumber}.
            </p>
          </div>

          <button
            type="button"
            disabled={isSubmitting}
            onClick={onClose}
            aria-label="Close dialog"
            className="flex h-8 w-8 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-accent hover:text-foreground disabled:opacity-50"
          >
            <X size={18} />
          </button>
        </div>

        {/* FORM */}

        <form onSubmit={handleSubmit} noValidate className="mt-5 space-y-4">
          {generalError && (
            <div className="rounded-xl border border-destructive/30 bg-destructive/10 px-3.5 py-2.5 text-sm text-destructive">
              {generalError}
            </div>
          )}

          {/* EXTENSION DAY COUNT */}

          <div>
            <label
              htmlFor="extension-days-count"
              className="block text-sm font-medium text-foreground"
            >
              Number of Extension Days{" "}
              <span className="text-destructive">*</span>
            </label>

            <input
              id="extension-days-count"
              type="number"
              min={1}
              max={30}
              step={1}
              value={count}
              onChange={(event) => {
                setCount(event.target.value);

                if (fieldErrors.count) {
                  setFieldErrors((previous) => ({
                    ...previous,
                    count: "",
                  }));
                }
              }}
              disabled={isSubmitting}
              aria-invalid={Boolean(countError)}
              className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3.5 text-sm text-foreground outline-none transition-colors focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
            />

            {countError && (
              <p role="alert" className="mt-1 text-xs text-destructive">
                {countError}
              </p>
            )}

            <p className="mt-1 text-xs text-muted-foreground">
              You can add between 1 and 30 shooting days.
            </p>
          </div>

          {/* COPY STRUCTURE */}

          <div>
            <label
              htmlFor="copy-day-select"
              className="block text-sm font-medium text-foreground"
            >
              Copy Estimate Structure From (Optional)
            </label>

            <select
              id="copy-day-select"
              value={copyFromDayId}
              onChange={(event) => {
                const nextValue = event.target.value;

                setCopyFromDayId(nextValue);

                if (!nextValue) {
                  setIncludeAmounts(false);
                }
              }}
              disabled={isSubmitting}
              className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none transition-colors focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
            >
              <option value="">
                Blank days (no departments copied)
              </option>

              {(Array.isArray(existingDays) ? existingDays : []).map(
                (day) => (
                  <option key={day.id} value={day.id}>
                    Day {day.day_number}
                    {day.shoot_date
                      ? ` — ${day.shoot_date}`
                      : ""}
                  </option>
                )
              )}
            </select>
          </div>

          {/* INCLUDE AMOUNTS */}

          {copyFromDayId && (
            <label className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-slate-200 bg-slate-50 p-3 text-sm dark:border-slate-800 dark:bg-slate-900/50">
              <input
                type="checkbox"
                checked={includeAmounts}
                onChange={(event) =>
                  setIncludeAmounts(event.target.checked)
                }
                disabled={isSubmitting}
                className="mt-0.5 h-4 w-4 accent-blue-600"
              />

              <span>
                <span className="font-medium text-foreground">
                  Include estimate amounts
                </span>

                <span className="mt-0.5 block text-xs text-muted-foreground">
                  Leave unchecked to copy departments, subcategories,
                  and line items with ₹0 amounts.
                </span>
              </span>
            </label>
          )}

          {/* ACTIONS */}

          <div className="flex items-center justify-end gap-2.5 border-t border-border pt-4">
            <button
              type="button"
              disabled={isSubmitting}
              onClick={onClose}
              className="inline-flex h-10 items-center justify-center rounded-xl border border-border bg-background px-4 text-sm font-medium text-foreground transition-colors hover:bg-accent disabled:opacity-50"
            >
              Cancel
            </button>

            <button
              type="submit"
              disabled={isSubmitting || !isCountValid}
              className="inline-flex h-10 items-center justify-center gap-2 rounded-xl bg-blue-600 px-5 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {isSubmitting ? (
                <Loader2 size={15} className="animate-spin" />
              ) : (
                <Plus size={15} />
              )}

              <span>Add Extension Days</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

export default function AddExtensionDaysModal({
  isOpen,
  ...props
}) {
  if (!isOpen) return null;

  return (
    <AddExtensionDaysModalInner
      key={`ext-${props.nextDayNumber}`}
      {...props}
    />
  );
}