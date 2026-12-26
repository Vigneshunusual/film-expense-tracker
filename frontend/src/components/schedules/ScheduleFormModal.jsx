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
// SCHEDULE NAME VALIDATION
// =========================================

const validateScheduleName = (value) => {
  const trimmedName = value.trim();

  if (!trimmedName) {
    return "Schedule name is required.";
  }

  if (trimmedName.length < 2) {
    return "Schedule name must contain at least 2 characters.";
  }

  if (!/[\p{L}\p{N}]/u.test(trimmedName)) {
    return "Schedule name must contain at least one letter or number.";
  }

  if (trimmedName.length > 150) {
    return "Schedule name cannot exceed 150 characters.";
  }

  return "";
};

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

  // Original values for change detection
  const initialName = schedule?.name || "";
  const initialStartDate = schedule?.start_date || "";

  const initialPlannedDaysCount = String(
    schedule?.shooting_days_count ?? 7
  );

  const initialStatus = schedule?.status || "PLANNED";
  const initialNotes = schedule?.notes || "";

  // Form state
  const [name, setName] = useState(initialName);
  const [nameTouched, setNameTouched] = useState(false);
  const [startDate, setStartDate] = useState(initialStartDate);

  const [plannedDaysCount, setPlannedDaysCount] = useState(
    initialPlannedDaysCount
  );

  const [status, setStatus] = useState(initialStatus);
  const [notes, setNotes] = useState(initialNotes);

  const [fieldErrors, setFieldErrors] = useState({});
  const [generalError, setGeneralError] = useState("");

  // =========================================
  // CHANGE DETECTION
  // =========================================

  const hasChanges =
    name.trim() !== initialName.trim() ||
    startDate !== initialStartDate ||
    status !== initialStatus ||
    notes.trim() !== initialNotes.trim();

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

    return () => {
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [isSubmitting, onClose]);

  // =========================================
  // CLEAR FIELD ERROR
  // =========================================

  const clearFieldError = (field) => {
    if (!fieldErrors[field]) return;

    setFieldErrors((previous) => ({
      ...previous,
      [field]: "",
    }));
  };

  // =========================================
  // FORM SUBMISSION
  // =========================================

  const handleFormSubmit = async (event) => {
    event.preventDefault();

    if (isSubmitting) return;

    // Prevent unnecessary update API calls
    if (isEdit && !hasChanges) return;

    const trimmedName = name.trim();
    const nextFieldErrors = {};

    // Validate schedule name
    const nameError = validateScheduleName(name);

    if (nameError) {
      nextFieldErrors.name = nameError;
    }

    // Validate planned shooting days during creation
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
              start_date: startDate || null,
              status,
              notes: notes.trim(),
            }
          : {
              name: trimmedName,
              planned_days_count: Number(plannedDaysCount),
              start_date: startDate || null,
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

  // =========================================
  // BUTTON DISABLED STATE & LIVE VALIDATION
  // =========================================

  const liveNameError = validateScheduleName(name);
  const daysNum = Number(plannedDaysCount);
  const livePlannedDaysError =
    !isEdit &&
    (!Number.isInteger(daysNum) || daysNum < 1 || daysNum > 365)
      ? "Planned shooting days must be a whole number between 1 and 365."
      : "";

  const displayedNameError =
    fieldErrors.name || (nameTouched ? liveNameError : "");

  const isSaveDisabled =
    isSubmitting ||
    Boolean(liveNameError) ||
    Boolean(livePlannedDaysError) ||
    (isEdit && !hasChanges);

  // =========================================
  // RENDER
  // =========================================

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
        className="w-full max-w-lg rounded-2xl border border-border bg-card p-6 text-card-foreground shadow-xl"
      >
        {/* HEADER */}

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

        {/* FORM */}

        <form onSubmit={handleFormSubmit} className="mt-5 space-y-4">
          {generalError && (
            <div
              role="alert"
              className="rounded-xl border border-destructive/30 bg-destructive/10 px-3.5 py-2.5 text-sm text-destructive"
            >
              {generalError}
            </div>
          )}

          {/* SCHEDULE NAME */}

          <div>
            <label
              htmlFor="schedule-name-input"
              className="block text-sm font-medium text-foreground"
            >
              Schedule Name{" "}
              <span className="text-destructive">*</span>
            </label>

            <input
              id="schedule-name-input"
              type="text"
              maxLength={150}
              value={name}
              onChange={(event) => {
                setName(event.target.value);
                setNameTouched(true);
                clearFieldError("name");
              }}
              placeholder="e.g., Schedule 1 - Mumbai Leg"
              disabled={isSubmitting}
              aria-invalid={Boolean(displayedNameError)}
              aria-describedby={
                displayedNameError
                  ? "schedule-name-error"
                  : undefined
              }
              className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3.5 text-sm text-foreground outline-none transition-colors focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 disabled:opacity-50"
            />

            {displayedNameError && (
              <p
                id="schedule-name-error"
                role="alert"
                className="mt-1 text-xs text-destructive"
              >
                {displayedNameError}
              </p>
            )}
          </div>

          {/* SCHEDULE START DATE */}

          <div>
            <div className="flex items-center justify-between">
              <label
                htmlFor="schedule-start-date-input"
                className="block text-sm font-medium text-foreground"
              >
                Schedule Start Date (Optional)
              </label>

              {startDate && (
                <button
                  type="button"
                  disabled={isSubmitting}
                  onClick={() => {
                    setStartDate("");
                    clearFieldError("start_date");
                  }}
                  className="text-xs font-medium text-blue-600 hover:underline disabled:opacity-50 dark:text-blue-400"
                >
                  Clear Date
                </button>
              )}
            </div>

            <input
              id="schedule-start-date-input"
              type="date"
              value={startDate}
              onChange={(event) => {
                setStartDate(event.target.value);
                clearFieldError("start_date");
              }}
              disabled={isSubmitting}
              aria-invalid={Boolean(fieldErrors.start_date)}
              aria-describedby={
                fieldErrors.start_date
                  ? "schedule-start-date-error"
                  : undefined
              }
              className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3.5 text-sm text-foreground outline-none transition-colors focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 disabled:opacity-50"
            />

            {fieldErrors.start_date && (
              <p
                id="schedule-start-date-error"
                role="alert"
                className="mt-1 text-xs text-destructive"
              >
                {fieldErrors.start_date}
              </p>
            )}
          </div>

          {/* SHOOTING DAYS & STATUS */}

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
                  step={1}
                  value={plannedDaysCount}
                  onChange={(event) => {
                    setPlannedDaysCount(event.target.value);
                    clearFieldError("planned_days_count");
                  }}
                  disabled={isSubmitting}
                  aria-invalid={Boolean(
                    fieldErrors.planned_days_count
                  )}
                  className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3.5 text-sm text-foreground outline-none transition-colors focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 disabled:opacity-50"
                />

                {fieldErrors.planned_days_count && (
                  <p
                    role="alert"
                    className="mt-1 text-xs text-destructive"
                  >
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
                onChange={(event) => {
                  setStatus(event.target.value);
                  clearFieldError("status");
                }}
                disabled={isSubmitting}
                aria-invalid={Boolean(fieldErrors.status)}
                className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3 text-sm text-foreground outline-none transition-colors focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 disabled:opacity-50"
              >
                {statusOptions.map((option) => (
                  <option
                    key={option.value}
                    value={option.value}
                  >
                    {option.label}
                  </option>
                ))}
              </select>

              {fieldErrors.status && (
                <p
                  role="alert"
                  className="mt-1 text-xs text-destructive"
                >
                  {fieldErrors.status}
                </p>
              )}
            </div>
          </div>

          {/* NOTES */}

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
              onChange={(event) => {
                setNotes(event.target.value);
                clearFieldError("notes");
              }}
              placeholder="Optional unit details, location block, or schedule notes..."
              disabled={isSubmitting}
              aria-invalid={Boolean(fieldErrors.notes)}
              className="mt-1.5 w-full resize-y rounded-xl border border-input bg-background px-3.5 py-2.5 text-sm text-foreground outline-none transition-colors focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 disabled:opacity-50"
            />

            {fieldErrors.notes && (
              <p
                role="alert"
                className="mt-1 text-xs text-destructive"
              >
                {fieldErrors.notes}
              </p>
            )}
          </div>

          {/* FOOTER ACTIONS */}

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
              disabled={isSaveDisabled}
              className="inline-flex h-10 items-center justify-center gap-2 rounded-xl bg-blue-600 px-5 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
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

export default function ScheduleFormModal({
  isOpen,
  ...props
}) {
  if (!isOpen) return null;

  const modalKey = props.schedule
    ? `edit-${props.schedule.id}-${props.schedule.updated_at || ""}`
    : "create-new";

  return (
    <ScheduleFormModalInner
      key={modalKey}
      {...props}
    />
  );
}