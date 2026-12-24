
// ================================
// CONFIRMATION DIALOG VARIANTS
// ================================

// Different actions need different visual styles.
//
// default  → General confirmation.
// success  → Successful or positive action.
// warning  → Action that requires caution.
// danger   → Destructive or risky action.
//
// Each variant defines:
// 1. Which icon to display.
// 2. Icon background and text colors.
// 3. Confirm button colors.



import { useEffect, useId } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Info,
  Loader2,
  X,
} from "lucide-react";

const VARIANT_CONFIG = {
  default: {
    icon: Info,
    iconBoxClass: "bg-primary/10 text-primary",
    confirmButtonClass:
      "bg-primary text-primary-foreground hover:opacity-90",
  },

  success: {
    icon: CheckCircle2,
    iconBoxClass:
      "bg-emerald-500/12 text-emerald-600 dark:text-emerald-400",
    confirmButtonClass:
      "bg-emerald-600 text-white hover:bg-emerald-700",
  },

  warning: {
    icon: AlertTriangle,
    iconBoxClass:
      "bg-amber-500/12 text-amber-600 dark:text-amber-400",
    confirmButtonClass:
      "bg-amber-600 text-white hover:bg-amber-700",
  },

  danger: {
    icon: AlertTriangle,
    iconBoxClass: "bg-destructive/12 text-destructive",
    confirmButtonClass:
      "bg-destructive text-white hover:opacity-90",
  },
};

export default function ConfirmDialog({
  isOpen,
  title,
  description,
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  variant = "default",
  isProcessing = false,

  // NEW: Parent can disable confirmation when an action is not allowed.
  isConfirmDisabled = false,

  onConfirm,
  onCancel,
}) {
  const titleId = useId();
  const descriptionId = useId();

  useEffect(() => {
    if (!isOpen) return undefined;

    function handleKeyDown(event) {
      if (event.key === "Escape" && !isProcessing) {
        onCancel();
      }
    }

    window.addEventListener("keydown", handleKeyDown);

    return () => {
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [isOpen, isProcessing, onCancel]);

  if (!isOpen) {
    return null;
  }

  const config =
    VARIANT_CONFIG[variant] || VARIANT_CONFIG.default;

  const Icon = config.icon;

  const confirmDisabled =
    isProcessing || isConfirmDisabled;

  return (
    <div
      className="fixed inset-0 z-[1100] flex items-center justify-center bg-black/55 p-4 backdrop-blur-[2px]"
      onMouseDown={(event) => {
        if (
          event.target === event.currentTarget &&
          !isProcessing
        ) {
          onCancel();
        }
      }}
    >
      <div
        role="alertdialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={
          description ? descriptionId : undefined
        }
        className="w-full max-w-md rounded-2xl border border-border bg-card p-6 text-card-foreground shadow-2xl"
      >
        {/* Dialog Header */}

        <div className="flex items-start gap-4">
          <div
            className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl ${config.iconBoxClass}`}
          >
            <Icon size={21} />
          </div>

          <div className="min-w-0 flex-1">
            <h2
              id={titleId}
              className="text-base font-semibold tracking-tight text-foreground"
            >
              {title}
            </h2>

            {description && (
              <p
                id={descriptionId}
                className="mt-1.5 text-sm leading-relaxed text-muted-foreground"
              >
                {description}
              </p>
            )}
          </div>

          <button
            type="button"
            onClick={onCancel}
            disabled={isProcessing}
            aria-label="Close confirmation dialog"
            className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:cursor-not-allowed disabled:opacity-50"
          >
            <X size={17} />
          </button>
        </div>

        {/* Dialog Actions */}

        <div className="mt-6 flex items-center justify-end gap-2.5">
          <button
            type="button"
            onClick={onCancel}
            disabled={isProcessing}
            className="inline-flex h-10 items-center justify-center rounded-lg border border-border bg-background px-4 text-sm font-medium text-foreground transition-colors hover:bg-muted disabled:cursor-not-allowed disabled:opacity-50"
          >
            {cancelLabel}
          </button>

          <button
            type="button"
            onClick={onConfirm}
            disabled={confirmDisabled}
            title={
              isConfirmDisabled
                ? "This schedule cannot be deleted because it contains financial history or is not in a deletable status."
                : undefined
            }
            className={`inline-flex h-10 items-center justify-center gap-2 rounded-lg px-4 text-sm font-semibold transition-opacity disabled:cursor-not-allowed disabled:opacity-40 ${config.confirmButtonClass}`}
          >
            {isProcessing && (
              <Loader2
                size={15}
                className="animate-spin"
              />
            )}

            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}