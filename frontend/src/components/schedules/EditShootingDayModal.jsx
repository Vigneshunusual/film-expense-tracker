import { useEffect, useId, useState } from "react";
import { Loader2, X } from "lucide-react";

import {
  extractApiErrorMessage,
  extractApiFieldErrors,
} from "../../utils/productionUtils";

const DAY_STATUS_OPTIONS = [
  { value: "PLANNED", label: "Planned" },
  { value: "IN_PROGRESS", label: "In Progress" },
  { value: "COMPLETED", label: "Completed" },
  { value: "CANCELLED", label: "Cancelled" },
];

function EditShootingDayModalInner({
  day,
  isSubmitting = false,
  onSubmit,
  onClose,
}) {
  const titleId = useId();

  const initialShootDate = day?.shoot_date || "";
  const initialStatus = day?.status || "PLANNED";
  const initialNotes = day?.notes || "";

  const [shootDate, setShootDate] = useState(initialShootDate);
  const [status, setStatus] = useState(initialStatus);
  const [notes, setNotes] = useState(initialNotes);
  const [reason, setReason] = useState("");

  const [fieldErrors, setFieldErrors] = useState({});
  const [generalError, setGeneralError] = useState("");

  const hasChanges =
    shootDate !== initialShootDate ||
    status !== initialStatus ||
    notes.trim() !== initialNotes.trim();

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

  const clearFieldError = (field) => {
    if (!fieldErrors[field]) return;

    setFieldErrors((previous) => ({
      ...previous,
      [field]: "",
    }));
  };

  const handleSubmit = async (event) => {
    event.preventDefault();

    if (isSubmitting || !day?.id || !hasChanges) return;

    setFieldErrors({});
    setGeneralError("");

    try {
      await onSubmit({
        dayId: day.id,
        payload: {
          shoot_date: shootDate || null,
          status,
          notes: notes.trim(),
          reason: reason.trim(),
        },
      });
    } catch (error) {
      setFieldErrors(extractApiFieldErrors(error));

      setGeneralError(
        extractApiErrorMessage(
          error,
          "Unable to update shooting day."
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
              Edit Day {day?.day_number}
            </h2>

            <p className="mt-0.5 text-sm text-muted-foreground">
              Update shooting date, status, or day notes.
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

        <form onSubmit={handleSubmit} className="mt-5 space-y-4">
          {generalError && (
            <div
              role="alert"
              className="rounded-xl border border-destructive/30 bg-destructive/10 px-3.5 py-2.5 text-sm text-destructive"
            >
              {generalError}
            </div>
          )}

          {/* SHOOTING DATE */}

          <div>
            <div className="flex items-center justify-between">
              <label
                htmlFor="day-shoot-date"
                className="block text-sm font-medium text-foreground"
              >
                Shooting Date (Optional)
              </label>

              {shootDate && (
                <button
                  type="button"
                  disabled={isSubmitting}
                  onClick={() => {
                    setShootDate("");
                    clearFieldError("shoot_date");
                  }}
                  className="text-xs font-medium text-blue-600 hover:underline disabled:opacity-50 dark:text-blue-400"
                >
                  Clear Date
                </button>
              )}
            </div>

            <input
              id="day-shoot-date"
              type="date"
              value={shootDate}
              onChange={(event) => {
                setShootDate(event.target.value);
                clearFieldError("shoot_date");
              }}
              disabled={isSubmitting}
              aria-invalid={Boolean(fieldErrors.shoot_date)}
              aria-describedby={
                fieldErrors.shoot_date
                  ? "day-shoot-date-error"
                  : undefined
              }
              className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3.5 text-sm text-foreground outline-none transition-colors focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 disabled:opacity-50"
            />

            {fieldErrors.shoot_date && (
              <p
                id="day-shoot-date-error"
                className="mt-1 text-xs text-destructive"
              >
                {fieldErrors.shoot_date}
              </p>
            )}
          </div>

          {/* DAY STATUS */}

          <div>
            <label
              htmlFor="day-status-select"
              className="block text-sm font-medium text-foreground"
            >
              Day Status
            </label>

            <select
              id="day-status-select"
              value={status}
              onChange={(event) => {
                setStatus(event.target.value);
                clearFieldError("status");
              }}
              disabled={isSubmitting}
              aria-invalid={Boolean(fieldErrors.status)}
              aria-describedby={
                fieldErrors.status
                  ? "day-status-error"
                  : undefined
              }
              className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none transition-colors focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 disabled:opacity-50"
            >
              {DAY_STATUS_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>

            {fieldErrors.status && (
              <p
                id="day-status-error"
                className="mt-1 text-xs text-destructive"
              >
                {fieldErrors.status}
              </p>
            )}
          </div>

          {/* DAY NOTES */}

          <div>
            <label
              htmlFor="day-notes-input"
              className="block text-sm font-medium text-foreground"
            >
              Day Notes (Optional)
            </label>

            <textarea
              id="day-notes-input"
              rows={3}
              value={notes}
              onChange={(event) => {
                setNotes(event.target.value);
                clearFieldError("notes");
              }}
              placeholder="Add shooting-day information, unit details, or location notes..."
              disabled={isSubmitting}
              aria-invalid={Boolean(fieldErrors.notes)}
              aria-describedby={
                fieldErrors.notes
                  ? "day-notes-error"
                  : undefined
              }
              className="mt-1.5 w-full resize-y rounded-xl border border-input bg-background px-3.5 py-2.5 text-sm text-foreground outline-none transition-colors focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 disabled:opacity-50"
            />

            {fieldErrors.notes && (
              <p
                id="day-notes-error"
                className="mt-1 text-xs text-destructive"
              >
                {fieldErrors.notes}
              </p>
            )}
          </div>

          {/* CHANGE REASON */}

          <div>
            <label
              htmlFor="day-reason-input"
              className="block text-sm font-medium text-foreground"
            >
              Change Reason (Optional)
            </label>

            <input
              id="day-reason-input"
              type="text"
              maxLength={255}
              value={reason}
              onChange={(event) => {
                setReason(event.target.value);
                clearFieldError("reason");
              }}
              placeholder="e.g., Locked location date"
              disabled={isSubmitting}
              aria-invalid={Boolean(fieldErrors.reason)}
              aria-describedby={
                fieldErrors.reason
                  ? "day-reason-error"
                  : undefined
              }
              className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3.5 text-sm text-foreground outline-none transition-colors focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 disabled:opacity-50"
            />

            {fieldErrors.reason && (
              <p
                id="day-reason-error"
                className="mt-1 text-xs text-destructive"
              >
                {fieldErrors.reason}
              </p>
            )}
          </div>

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
              disabled={isSubmitting || !day?.id || !hasChanges}
              className="inline-flex h-10 items-center justify-center gap-2 rounded-xl bg-blue-600 px-5 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {isSubmitting && (
                <Loader2 size={15} className="animate-spin" />
              )}

              <span>Save Day</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

export default function EditShootingDayModal({
  isOpen,
  day,
  ...props
}) {
  if (!isOpen || !day) return null;

  return (
    <EditShootingDayModalInner
      key={`edit-day-${day.id}-${day.updated_at || ""}`}
      day={day}
      {...props}
    />
  );
}