import { useEffect, useId, useState } from "react";
import { Loader2, X } from "lucide-react";

import {
  extractApiErrorMessage,
  extractApiFieldErrors,
} from "../../utils/productionUtils";

// =========================================
// STATUS OPTIONS
// =========================================

const CREATE_STATUS_OPTIONS = [
  { value: "PLANNED", label: "Planned" },
  { value: "ACTIVE", label: "Active" },
];

const EDIT_STATUS_OPTIONS = [
  { value: "PLANNED", label: "Planned" },
  { value: "ACTIVE", label: "Active" },
];

// =========================================
// SCHEDULE FORM MODAL
// =========================================

function ScheduleFormModalInner({
  schedule = null,
  productionName = "",
  isSubmitting = false,
  onSubmit,
  onClose,
}) {
  const isEdit = Boolean(schedule);
  const titleId = useId();

  const [name, setName] = useState(schedule?.name || "");

  const [plannedDaysCount, setPlannedDaysCount] = useState(
    String(schedule?.shooting_days_count ?? 7)
  );

  const [status, setStatus] = useState(schedule?.status || "PLANNED");
  const [notes, setNotes] = useState(schedule?.notes || "");

  const [fieldErrors, setFieldErrors] = useState({});
  const [generalError, setGeneralError] = useState("");

  // =========================================
  // CLOSE MODAL WITH ESCAPE KEY
  // =========================================

  useEffect(() => {
    const handleKeyDown = (event) => {
      if (event.key === "Escape" && !isSubmitting) {
        onClose();
      }
    };

    document.addEventListener("keydown", handleKeyDown);

    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [isSubmitting, onClose]);

  // =========================================
  // FORM SUBMISSION
  // =========================================

  const handleFormSubmit = async (event) => {
    event.preventDefault();

    if (isSubmitting) return;

    const trimmedName = name.trim();
    const nextFieldErrors = {};

    if (!trimmedName) {
      nextFieldErrors.name = "Schedule name is required.";
    }

    if (!isEdit) {
      const daysNum = Number(plannedDaysCount);

      if (
        !Number.isInteger(daysNum) ||
        daysNum < 1 ||
        daysNum > 365
      ) {
        nextFieldErrors.planned_days_count =
          "Planned shooting days must be a whole number between 1 and 365.";
      }
    }

    if (Object.keys(nextFieldErrors).length > 0) {
      setFieldErrors(nextFieldErrors);
      setGeneralError("");
      return;
    }

    setFieldErrors({});
    setGeneralError("");

    try {
      await onSubmit(
        isEdit
          ? {
              name: trimmedName,
              status,
              notes: notes.trim(),
            }
          : {
              name: trimmedName,
              planned_days_count: Number(plannedDaysCount),
              status,
              notes: notes.trim(),
            }
      );
    } catch (error) {
      setFieldErrors(extractApiFieldErrors(error));

      setGeneralError(
        extractApiErrorMessage(
          error,
          isEdit
            ? "Unable to update schedule."
            : "Unable to create schedule."
        )
      );
    }
  };

  const statusOptions = isEdit
    ? EDIT_STATUS_OPTIONS
    : CREATE_STATUS_OPTIONS;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-xs"
      onClick={(e) => {
        if (e.target === e.currentTarget && !isSubmitting) {
          onClose();
        }
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="w-full max-w-lg rounded-2xl border border-border bg-card p-6 text-card-foreground shadow-xl"
      >
        {/* Header */}

        <div className="flex items-start justify-between gap-4 border-b border-border pb-4">
          <div>
            <h2
              id={titleId}
              className="text-lg font-semibold text-foreground"
            >
              {isEdit ? "Edit Schedule" : "Create Schedule"}
            </h2>

            <p className="mt-0.5 text-sm text-muted-foreground">
              {isEdit
                ? `Update schedule details for ${productionName}.`
                : `Create a new shooting schedule for ${productionName}.`}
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

        {/* Form */}

        <form onSubmit={handleFormSubmit} className="mt-5 space-y-4">
          {generalError && (
            <div className="rounded-xl border border-destructive/30 bg-destructive/10 px-3.5 py-2.5 text-sm text-destructive">
              {generalError}
            </div>
          )}

          {/* Schedule Name */}

          <div>
            <label
              htmlFor="schedule-name-input"
              className="block text-sm font-medium text-foreground"
            >
              Schedule Name <span className="text-destructive">*</span>
            </label>

            <input
              id="schedule-name-input"
              type="text"
              maxLength={150}
              value={name}
              onChange={(e) => {
                setName(e.target.value);

                if (fieldErrors.name) {
                  setFieldErrors((prev) => ({
                    ...prev,
                    name: "",
                  }));
                }
              }}
              placeholder="e.g., Schedule 1 - Mumbai Leg"
              disabled={isSubmitting}
              className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3.5 text-sm text-foreground outline-none transition-colors focus:border-violet-600 focus:ring-2 focus:ring-violet-600/20"
            />

            {fieldErrors.name && (
              <p className="mt-1 text-xs text-destructive">
                {fieldErrors.name}
              </p>
            )}
          </div>

          {/* Shooting Days & Status */}

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            {!isEdit && (
              <div>
                <label
                  htmlFor="schedule-days-input"
                  className="block text-sm font-medium text-foreground"
                >
                  Planned Shooting Days{" "}
                  <span className="text-destructive">*</span>
                </label>

                <input
                  id="schedule-days-input"
                  type="number"
                  min={1}
                  max={365}
                  value={plannedDaysCount}
                  onChange={(e) => {
                    setPlannedDaysCount(e.target.value);

                    if (fieldErrors.planned_days_count) {
                      setFieldErrors((prev) => ({
                        ...prev,
                        planned_days_count: "",
                      }));
                    }
                  }}
                  disabled={isSubmitting}
                  className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3.5 text-sm text-foreground outline-none transition-colors focus:border-violet-600 focus:ring-2 focus:ring-violet-600/20"
                />

                {fieldErrors.planned_days_count && (
                  <p className="mt-1 text-xs text-destructive">
                    {fieldErrors.planned_days_count}
                  </p>
                )}
              </div>
            )}

            <div className={isEdit ? "sm:col-span-2" : ""}>
              <label
                htmlFor="schedule-status-select"
                className="block text-sm font-medium text-foreground"
              >
                Status
              </label>

              <select
                id="schedule-status-select"
                value={status}
                onChange={(e) => setStatus(e.target.value)}
                disabled={isSubmitting}
                className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none transition-colors focus:border-violet-600 focus:ring-2 focus:ring-violet-600/20"
              >
                {statusOptions.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>

              {fieldErrors.status && (
                <p className="mt-1 text-xs text-destructive">
                  {fieldErrors.status}
                </p>
              )}
            </div>
          </div>

          {/* Notes */}

          <div>
            <label
              htmlFor="schedule-notes-input"
              className="block text-sm font-medium text-foreground"
            >
              Notes
            </label>

            <textarea
              id="schedule-notes-input"
              rows={3}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Optional unit details, location block, or schedule notes..."
              disabled={isSubmitting}
              className="mt-1.5 w-full rounded-xl border border-input bg-background px-3.5 py-2.5 text-sm text-foreground outline-none transition-colors focus:border-violet-600 focus:ring-2 focus:ring-violet-600/20"
            />
          </div>

          {/* Footer Actions */}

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
              disabled={isSubmitting}
              className="inline-flex h-10 items-center justify-center gap-2 rounded-xl bg-violet-600 px-5 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-violet-700 disabled:opacity-50"
            >
              {isSubmitting && (
                <Loader2 size={15} className="animate-spin" />
              )}

              <span>
                {isEdit ? "Save Changes" : "Create Schedule"}
              </span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// =========================================
// MODAL VISIBILITY
// =========================================

export default function ScheduleFormModal({ isOpen, ...props }) {
  if (!isOpen) return null;

  const modalKey = props.schedule
    ? `edit-${props.schedule.id}`
    : "create-new";

  return <ScheduleFormModalInner key={modalKey} {...props} />;
}