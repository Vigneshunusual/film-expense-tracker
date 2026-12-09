import { useEffect, useId, useRef, useState } from "react";
import { Loader2, Plus, X } from "lucide-react";

import {
  extractApiErrorMessage,
  extractApiFieldErrors,
} from "../../utils/productionUtils";

function AddCustomDepartmentDialog({
  productionName = "",
  existingDepartmentNames = [],
  onClose,
  onCreate,
}) {
  const titleId = useId();
  const inputId = useId();
  const inputRef = useRef(null);

  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    const focusTimer = setTimeout(() => {
      inputRef.current?.focus();
    }, 0);

    return () => {
      clearTimeout(focusTimer);
    };
  }, []);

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

    const trimmed = name.trim();
    if (!trimmed) {
      setError("Department name is required.");
      return;
    }

    if (trimmed.length > 150) {
      setError("Department name cannot exceed 150 characters.");
      return;
    }

    const isDuplicate = existingDepartmentNames.some(
      (existing) => existing.trim().toLowerCase() === trimmed.toLowerCase()
    );
    if (isDuplicate) {
      setError(
        `An active department named "${trimmed}" already exists in this production.`
      );
      return;
    }

    try {
      setIsSubmitting(true);
      setError("");
      await onCreate(trimmed);
      onClose();
    } catch (err) {
      const fieldErrors = extractApiFieldErrors(err);
      setError(
        fieldErrors.name ||
          extractApiErrorMessage(err, "Unable to create custom department.")
      );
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
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 id={titleId} className="text-base font-semibold tracking-tight">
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

        <form onSubmit={handleSubmit} className="mt-5 space-y-4">
          <div>
            <label
              htmlFor={inputId}
              className="block text-sm font-medium text-foreground"
            >
              Department Name
            </label>
            <input
              ref={inputRef}
              id={inputId}
              type="text"
              maxLength={150}
              disabled={isSubmitting}
              placeholder="e.g., Drone Unit, Animal Handling"
              value={name}
              onChange={(event) => {
                setName(event.target.value);
                if (error) {
                  setError("");
                }
              }}
              className="mt-1.5 h-10 w-full rounded-xl border border-input bg-background px-3 text-sm outline-none transition-colors focus:border-ring focus:ring-2 focus:ring-ring/20 disabled:opacity-60"
            />
            {error && (
              <p className="mt-1.5 text-xs font-medium text-destructive">
                {error}
              </p>
            )}
          </div>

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
              disabled={isSubmitting}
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

export default function AddCustomDepartmentModal({ isOpen, ...props }) {
  if (!isOpen) {
    return null;
  }

  return <AddCustomDepartmentDialog {...props} />;
}