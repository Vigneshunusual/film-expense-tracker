import { useEffect, useId, useMemo, useRef, useState } from "react";
import { Loader2, X } from "lucide-react";
import { listProductionDepartments } from "../../services/budgetService";
import {
  formatAbbreviatedInrFromPaise,
  formatInrFromPaise,
  paiseToDecimalString,
  parseAllocationInput,
} from "../../utils/budgetUtils";
import {
  extractApiErrorMessage,
  extractApiFieldErrors,
} from "../../utils/productionUtils";

const MAX_DESCRIPTION_LENGTH = 1000;

function generatePreviewCode(rawName) {
  const cleaned = String(rawName || "")
    .trim()
    .toUpperCase()
    .replace(/[^A-Z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");

  return cleaned.slice(0, 90).replace(/_+$/, "");
}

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
  isBudgetConfigured = false,
  availableBudgetPaise = null,
  onClose,
  onCreate,
}) {
  const titleId = useId();
  const nameInputId = useId();
  const codeInputId = useId();
  const descriptionInputId = useId();
  const amountInputId = useId();
  const inputRef = useRef(null);

  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [description, setDescription] = useState("");
  const [initialAmountInput, setInitialAmountInput] = useState("0");
  const [allDepartmentRecords, setAllDepartmentRecords] = useState([]);
  const [error, setError] = useState("");
  const [codeError, setCodeError] = useState("");
  const [descriptionError, setDescriptionError] = useState("");
  const [amountError, setAmountError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  // Focus department name when modal opens.
  useEffect(() => {
    const focusTimer = setTimeout(() => {
      inputRef.current?.focus();
    }, 0);

    return () => clearTimeout(focusTimer);
  }, []);

  // Lazily fetch all production departments (active, not-added, and inactive)
  // so client-side duplicate checks cover deleted/inactive names & codes too.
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

  const liveDuplicateCodeError = useMemo(() => {
    const trimmedCode = code.trim().toLowerCase();
    if (!trimmedCode) {
      return "";
    }
    const matched = allDepartmentRecords.find(
      (item) =>
        Boolean(item?.is_custom) &&
        (item?.code || "").trim().toLowerCase() === trimmedCode
    );
    return matched
      ? `A custom department with code "${matched.code}" already exists in this production.`
      : "";
  }, [code, allDepartmentRecords]);

  const parsedAmount = useMemo(
    () => parseAllocationInput(initialAmountInput),
    [initialAmountInput]
  );

  const liveAmountValidationError = useMemo(() => {
    if (parsedAmount.error) {
      return parsedAmount.error;
    }

    if (typeof parsedAmount.paise === "bigint" && parsedAmount.paise > 0n) {
      if (!isBudgetConfigured) {
        return "Configure total production budget before setting an initial allocation.";
      }

      if (
        typeof availableBudgetPaise === "bigint" &&
        parsedAmount.paise > availableBudgetPaise
      ) {
        return availableBudgetPaise <= 0n
          ? "No available production budget remaining for a positive initial allocation."
          : `Initial amount exceeds remaining available budget (${formatInrFromPaise(
              availableBudgetPaise
            )}).`;
      }
    }

    return "";
  }, [parsedAmount, isBudgetConfigured, availableBudgetPaise]);

  const generatedCodePreview = useMemo(
    () => generatePreviewCode(name) || "DRONE_AERIAL_UNIT",
    [name]
  );

  const displayedNameError = error || liveDuplicateError;
  const displayedCodeError = codeError || liveDuplicateCodeError;
  const displayedAmountError = amountError || liveAmountValidationError;
  const amountAbbreviation =
    !parsedAmount.error &&
    typeof parsedAmount.paise === "bigint" &&
    parsedAmount.paise >= 100000n
      ? formatAbbreviatedInrFromPaise(parsedAmount.paise)
      : "";

  const handleSubmit = async (event) => {
    event.preventDefault();

    const trimmedName = name.trim();
    const trimmedCode = code.trim().toUpperCase();
    const trimmedDescription = description.trim();

    if (!trimmedName) {
      setError("Department name is required.");
      return;
    }

    if (trimmedName.length > 150) {
      setError("Department name cannot exceed 150 characters.");
      return;
    }

    const duplicateError = getDuplicateDepartmentError(
      trimmedName,
      allDepartmentRecords,
      existingDepartmentNames
    );

    if (duplicateError) {
      setError(duplicateError);
      return;
    }

    if (trimmedCode.length > 100) {
      setCodeError("Department code cannot exceed 100 characters.");
      return;
    }

    if (liveDuplicateCodeError) {
      setCodeError(liveDuplicateCodeError);
      return;
    }

    if (trimmedDescription.length > MAX_DESCRIPTION_LENGTH) {
      setDescriptionError(
        `Description cannot exceed ${MAX_DESCRIPTION_LENGTH} characters.`
      );
      return;
    }

    if (liveAmountValidationError || parsedAmount.paise === null) {
      setAmountError(
        liveAmountValidationError || "Enter a valid non-negative amount."
      );
      return;
    }

    try {
      setIsSubmitting(true);
      setError("");
      setCodeError("");
      setDescriptionError("");
      setAmountError("");

      await onCreate({
        name: trimmedName,
        code: trimmedCode,
        description: trimmedDescription,
        initial_amount: paiseToDecimalString(parsedAmount.paise),
      });

      onClose();
    } catch (err) {
      const fieldErrors = extractApiFieldErrors(err);
      if (fieldErrors.name) {
        setError(fieldErrors.name);
      }
      if (fieldErrors.code) {
        setCodeError(fieldErrors.code);
      }
      if (fieldErrors.description) {
        setDescriptionError(fieldErrors.description);
      }
      if (fieldErrors.initial_amount || fieldErrors.allocated_amount) {
        setAmountError(
          fieldErrors.initial_amount || fieldErrors.allocated_amount
        );
      }
      if (
        !fieldErrors.name &&
        !fieldErrors.code &&
        !fieldErrors.description &&
        !fieldErrors.initial_amount &&
        !fieldErrors.allocated_amount
      ) {
        setError(
          extractApiErrorMessage(err, "Unable to create custom department.")
        );
      }

      setIsSubmitting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 p-4 backdrop-blur-[2px]"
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
        <div className="flex items-start justify-between gap-4 border-b border-border/80 pb-4">
          <div>
            <h2
              id={titleId}
              className="text-base font-semibold tracking-tight"
            >
              Add Custom Department
            </h2>

            <p className="mt-1 text-xs text-muted-foreground">
              {productionName
                ? `Add a custom department to ${productionName}.`
                : "Add a bespoke line item to your production budget."}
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
        <form onSubmit={handleSubmit} className="mt-4 space-y-4">
          {/* 1. Department Name */}
          <div>
            <label
              htmlFor={nameInputId}
              className="block text-xs font-semibold text-foreground"
            >
              Department Name <span className="text-emerald-500">*</span>
            </label>

            <input
              ref={inputRef}
              id={nameInputId}
              type="text"
              maxLength={150}
              disabled={isSubmitting}
              placeholder="e.g., Drone & Aerial Unit"
              value={name}
              onChange={(event) => {
                setName(event.target.value);
                if (error) {
                  setError("");
                }
              }}
              className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3 text-sm outline-none transition-colors focus:border-ring focus:ring-2 focus:ring-ring/20 disabled:opacity-60 dark:border-white/10 dark:bg-white/[0.03]"
            />

            {displayedNameError && (
              <p className="mt-1.5 text-xs font-medium text-destructive">
                {displayedNameError}
              </p>
            )}
          </div>

          {/* 2. Code (optional, auto-generated) */}
          <div>
            <label
              htmlFor={codeInputId}
              className="block text-xs font-semibold text-foreground"
            >
              Code{" "}
              <span className="font-normal text-muted-foreground">
                (optional, auto-generated)
              </span>
            </label>

            <input
              id={codeInputId}
              type="text"
              maxLength={100}
              disabled={isSubmitting}
              placeholder={generatedCodePreview}
              value={code}
              onChange={(event) => {
                setCode(event.target.value.toUpperCase());
                if (codeError) {
                  setCodeError("");
                }
              }}
              className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3 font-mono text-xs uppercase tracking-wider outline-none transition-colors focus:border-ring focus:ring-2 focus:ring-ring/20 disabled:opacity-60 dark:border-white/10 dark:bg-white/[0.03]"
            />

            {displayedCodeError && (
              <p className="mt-1.5 text-xs font-medium text-destructive">
                {displayedCodeError}
              </p>
            )}
          </div>

          {/* 3. Description */}
          <div>
            <div className="flex items-center justify-between gap-2">
              <label
                htmlFor={descriptionInputId}
                className="block text-xs font-semibold text-foreground"
              >
                Description
              </label>
              <span className="text-[11px] tabular-nums text-muted-foreground">
                {description.length}/{MAX_DESCRIPTION_LENGTH}
              </span>
            </div>

            <textarea
              id={descriptionInputId}
              rows={3}
              maxLength={MAX_DESCRIPTION_LENGTH}
              disabled={isSubmitting}
              placeholder="e.g., FPV drone operator, aviation permits, and batteries."
              value={description}
              onChange={(event) => {
                setDescription(event.target.value);
                if (descriptionError) {
                  setDescriptionError("");
                }
              }}
              className="mt-1.5 w-full resize-none rounded-xl border border-input bg-background px-3 py-2.5 text-sm outline-none transition-colors focus:border-ring focus:ring-2 focus:ring-ring/20 disabled:opacity-60 dark:border-white/10 dark:bg-white/[0.03]"
            />

            {descriptionError && (
              <p className="mt-1.5 text-xs font-medium text-destructive">
                {descriptionError}
              </p>
            )}
          </div>

          {/* 4. Initial Amount */}
          <div>
            <div className="flex items-center justify-between gap-2">
              <label
                htmlFor={amountInputId}
                className="block text-xs font-semibold text-foreground"
              >
                Initial Amount (₹)
              </label>
              {isBudgetConfigured && typeof availableBudgetPaise === "bigint" && (
                <span className="text-[11px] tabular-nums text-muted-foreground">
                  Available: {formatInrFromPaise(availableBudgetPaise, "₹0")}
                </span>
              )}
            </div>

            <div className="mt-1.5 flex h-10 w-full items-center gap-2 rounded-xl border border-input bg-background px-3 text-sm transition-colors focus-within:border-ring focus-within:ring-2 focus-within:ring-ring/20 dark:border-white/10 dark:bg-white/[0.03]">
              <span className="select-none text-sm text-muted-foreground">
                ₹
              </span>
              <input
                id={amountInputId}
                type="text"
                inputMode="decimal"
                disabled={isSubmitting}
                placeholder="0"
                value={initialAmountInput}
                onChange={(event) => {
                  setInitialAmountInput(event.target.value);
                  if (amountError) {
                    setAmountError("");
                  }
                }}
                onBlur={() => {
                  if (!initialAmountInput.trim()) {
                    setInitialAmountInput("0");
                  }
                }}
                className="min-w-0 flex-1 bg-transparent text-sm font-medium tabular-nums outline-none placeholder:text-muted-foreground/60 disabled:opacity-60"
              />
              {amountAbbreviation && (
                <span className="shrink-0 text-xs font-medium tabular-nums text-muted-foreground">
                  ({amountAbbreviation})
                </span>
              )}
            </div>

            {displayedAmountError && (
              <p className="mt-1.5 text-xs font-medium text-destructive">
                {displayedAmountError}
              </p>
            )}
          </div>

          {/* Buttons */}
          <div className="flex items-center justify-end gap-2.5 border-t border-border/80 pt-4">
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
              disabled={
                isSubmitting ||
                Boolean(liveDuplicateError) ||
                Boolean(liveDuplicateCodeError) ||
                Boolean(liveAmountValidationError)
              }
              className="inline-flex h-9 items-center justify-center gap-2 rounded-xl bg-emerald-600 px-4 text-sm font-semibold text-white transition-colors hover:bg-emerald-700 disabled:opacity-50 dark:bg-emerald-600 dark:hover:bg-emerald-500"
            >
              {isSubmitting ? (
                <>
                  <Loader2 size={15} className="animate-spin" />
                  Adding...
                </>
              ) : (
                "Add Department"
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