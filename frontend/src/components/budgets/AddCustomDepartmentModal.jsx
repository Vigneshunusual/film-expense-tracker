import { useEffect, useId, useMemo, useRef, useState } from "react";
import { Loader2, Plus, X } from "lucide-react";
import { listProductionDepartments } from "../../services/budgetService";
import {
  extractApiErrorMessage,
  extractApiFieldErrors,
} from "../../utils/productionUtils";

const MAX_DESCRIPTION_LENGTH = 1000;

function getDuplicateDepartmentError(
  rawName,
  allDepartmentRecords,
  existingDepartmentNames
) {
  const normalizedTarget = (rawName || "").trim().toLowerCase();
  if (!normalizedTarget) {
    return "";
  }

  const matchedRecord = allDepartmentRecords.find(
    (item) => (item?.name || "").trim().toLowerCase() === normalizedTarget
  );

  if (matchedRecord) {
    const isCustom =
      Boolean(matchedRecord.is_custom) ||
      (matchedRecord.custom_department_id !== null &&
        matchedRecord.custom_department_id !== undefined);

    if (isCustom) {
      const isIdentityActive =
        matchedRecord.is_department_active !== undefined &&
        matchedRecord.is_department_active !== null
          ? Boolean(matchedRecord.is_department_active)
          : matchedRecord.status !== "INACTIVE";
      const budgetId = matchedRecord.department_budget_id ?? matchedRecord.id;
      const hasAllocation = budgetId !== null && budgetId !== undefined;
      const isAllocationInactive =
        hasAllocation && matchedRecord.is_allocation_active === false;

      if (!isIdentityActive) {
        return `A deleted custom department named "${matchedRecord.name}" already exists in this production. Restore it from Manage Departments instead.`;
      }

      if (isAllocationInactive) {
        return `An active custom department named "${matchedRecord.name}" already exists in this production (its budget allocation is currently inactive).`;
      }

      return `A department named "${matchedRecord.name}" already exists in this production.`;
    }

    const isTemplateInactive = matchedRecord.is_department_active === false;
    const budgetId = matchedRecord.department_budget_id ?? matchedRecord.id;
    const hasAllocation = budgetId !== null && budgetId !== undefined;
    const isAllocationInactive =
      hasAllocation &&
      (matchedRecord.is_allocation_active === false ||
        matchedRecord.status === "INACTIVE");

    if (isTemplateInactive) {
      return `A globally inactive built-in department named "${matchedRecord.name}" already exists for this production.`;
    }

    if (isAllocationInactive) {
      return `A built-in department named "${matchedRecord.name}" already exists in this production (its budget allocation is currently inactive).`;
    }

    return `A department named "${matchedRecord.name}" already exists in this production or built-in library.`;
  }

  const matchedFallbackName = existingDepartmentNames.find(
    (existing) => (existing || "").trim().toLowerCase() === normalizedTarget
  );

  if (matchedFallbackName) {
    return `A department named "${matchedFallbackName.trim()}" already exists in this production.`;
  }

  return "";
}

function AddCustomDepartmentDialog({
  productionId = null,
  productionName = "",
  existingDepartmentNames = [],
  onClose,
  onCreate,
}) {
  const titleId = useId();
  const inputId = useId();
  const descriptionId = useId();
  const inputRef = useRef(null);

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [allDepartmentRecords, setAllDepartmentRecords] = useState([]);
  const [error, setError] = useState("");
  const [descriptionError, setDescriptionError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  // Focus department name when modal opens.
  useEffect(() => {
    const focusTimer = setTimeout(() => {
      inputRef.current?.focus();
    }, 0);

    return () => clearTimeout(focusTimer);
  }, []);

  // Lazily fetch all production departments (active, not-added, and inactive)
  // only when the modal opens so client-side duplicate validation catches
  // deleted/inactive names as well.
  useEffect(() => {
    if (!productionId) {
      return undefined;
    }

    const controller = new AbortController();

    listProductionDepartments(productionId, { signal: controller.signal })
      .then((data) => {
        if (controller.signal.aborted) {
          return;
        }
        setAllDepartmentRecords(Array.isArray(data) ? data : []);
      })
      .catch(() => {
        // Non-blocking fallback: backend validates duplicates authoritatively on submit.
      });

    return () => {
      controller.abort();
    };
  }, [productionId]);

  // Close modal using Escape.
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

  const liveDuplicateError = useMemo(
    () =>
      getDuplicateDepartmentError(
        name,
        allDepartmentRecords,
        existingDepartmentNames
      ),
    [name, allDepartmentRecords, existingDepartmentNames]
  );

  const displayedNameError = error || liveDuplicateError;

  const handleSubmit = async (event) => {
    event.preventDefault();

    const trimmed = name.trim();
    const trimmedDescription = description.trim();

    if (!trimmed) {
      setError("Department name is required.");
      return;
    }

    if (trimmed.length > 150) {
      setError("Department name cannot exceed 150 characters.");
      return;
    }

    if (trimmedDescription.length > MAX_DESCRIPTION_LENGTH) {
      setDescriptionError(
        `Description cannot exceed ${MAX_DESCRIPTION_LENGTH} characters.`
      );
      return;
    }

    const duplicateError = getDuplicateDepartmentError(
      trimmed,
      allDepartmentRecords,
      existingDepartmentNames
    );

    if (duplicateError) {
      setError(duplicateError);
      return;
    }

    try {
      setIsSubmitting(true);
      setError("");
      setDescriptionError("");

      // Send both name and description to the parent.
      await onCreate(trimmed, trimmedDescription);

      onClose();
    } catch (err) {
      const fieldErrors = extractApiFieldErrors(err);

      if (fieldErrors.description) {
        setDescriptionError(fieldErrors.description);
      }

      if (fieldErrors.name || !fieldErrors.description) {
        setError(
          fieldErrors.name ||
            extractApiErrorMessage(
              err,
              "Unable to create custom department."
            )
        );
      }

      setIsSubmitting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-[2px]"
      onClick={() => {
        if (!isSubmitting) {
          onClose();
        }
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        onClick={(event) => event.stopPropagation()}
        className="w-full max-w-md rounded-2xl border border-border bg-card p-6 text-card-foreground shadow-xl"
      >
        {/* Modal header */}
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2
              id={titleId}
              className="text-base font-semibold tracking-tight"
            >
              Create Custom Department
            </h2>

            <p className="mt-1 text-xs text-muted-foreground">
              {productionName
                ? `Scoped only to ${productionName}. Starts with ₹0 allocation.`
                : "Scoped only to this production. Starts with ₹0 allocation."}
            </p>
          </div>

          <button
            type="button"
            aria-label="Close modal"
            disabled={isSubmitting}
            onClick={onClose}
            className="flex h-8 w-8 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-accent hover:text-foreground disabled:opacity-50"
          >
            <X size={18} />
          </button>
        </div>

        {/* Form */}
        <form onSubmit={handleSubmit} className="mt-5 space-y-4">
          {/* Department name */}
          <div>
            <label
              htmlFor={inputId}
              className="block text-sm font-medium text-foreground"
            >
              Department Name{" "}
              <span className="text-destructive">*</span>
            </label>

            <input
              ref={inputRef}
              id={inputId}
              type="text"
              maxLength={150}
              disabled={isSubmitting}
              placeholder="e.g. Drone Unit"
              value={name}
              onChange={(event) => {
                setName(event.target.value);

                if (error) {
                  setError("");
                }
              }}
              className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3 text-sm outline-none transition-colors focus:border-ring focus:ring-2 focus:ring-ring/20 disabled:opacity-60"
            />

            {displayedNameError && (
              <p className="mt-1.5 text-xs font-medium text-destructive">
                {displayedNameError}
              </p>
            )}
          </div>

          {/* Optional description */}
          <div>
            <div className="flex items-center justify-between gap-2">
              <label
                htmlFor={descriptionId}
                className="block text-sm font-medium text-foreground"
              >
                Description
              </label>

              <span className="text-xs font-normal text-muted-foreground">
                Optional
              </span>
            </div>

            <textarea
              id={descriptionId}
              rows={3}
              maxLength={MAX_DESCRIPTION_LENGTH}
              disabled={isSubmitting}
              placeholder="e.g. Drone rental and aerial shooting expenses"
              value={description}
              onChange={(event) => {
                setDescription(event.target.value);

                if (descriptionError) {
                  setDescriptionError("");
                }
              }}
              className="mt-1.5 w-full resize-none rounded-xl border border-input bg-background px-3 py-2.5 text-sm outline-none transition-colors focus:border-ring focus:ring-2 focus:ring-ring/20 disabled:opacity-60"
            />

            <div className="mt-1 flex items-center justify-between gap-2">
              {descriptionError ? (
                <p className="text-xs font-medium text-destructive">
                  {descriptionError}
                </p>
              ) : (
                <span />
              )}

              <span className="text-[11px] font-normal tabular-nums text-muted-foreground">
                {description.trim().length}/{MAX_DESCRIPTION_LENGTH}
              </span>
            </div>
          </div>

          {/* Buttons */}
          <div className="flex items-center justify-end gap-2.5 pt-2">
            <button
              type="button"
              disabled={isSubmitting}
              onClick={onClose}
              className="inline-flex h-9 items-center justify-center rounded-xl border border-border bg-background px-4 text-sm font-medium transition-colors hover:bg-accent hover:text-accent-foreground disabled:opacity-50"
            >
              Cancel
            </button>

            <button
              type="submit"
              disabled={isSubmitting || Boolean(liveDuplicateError)}
              className="inline-flex h-9 items-center justify-center gap-2 rounded-xl bg-primary px-4 text-sm font-medium text-primary-foreground transition-opacity hover:opacity-90 disabled:opacity-50"
            >
              {isSubmitting ? (
                <>
                  <Loader2 size={15} className="animate-spin" />
                  Creating...
                </>
              ) : (
                <>
                  <Plus size={15} />
                  Create Department
                </>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

export default function AddCustomDepartmentModal({
  isOpen,
  ...props
}) {
  if (!isOpen) {
    return null;
  }

  return <AddCustomDepartmentDialog {...props} />;
}