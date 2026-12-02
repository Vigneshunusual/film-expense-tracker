
import { useEffect, useId } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Info,
  Loader2,
  X,
} from "lucide-react";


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


// ================================
// CONFIRM DIALOG COMPONENT
// ================================

// Reusable confirmation dialog.
//
// Parent components control:
// isOpen       → Whether the dialog is visible.
// title        → Dialog heading.
// description  → Explanation of the action.
// confirmLabel → Text on the confirm button.
// cancelLabel  → Text on the cancel button.
// variant      → Visual style.
// isProcessing → Whether an action is currently running.
// onConfirm    → Function executed when user confirms.
// onCancel     → Function executed when user cancels.

export default function ConfirmDialog({
  isOpen,
  title,
  description,
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  variant = "default",
  isProcessing = false,
  onConfirm,
  onCancel,
}) {

  // useId() generates unique IDs for accessibility.
  // These IDs connect the dialog heading and description
  // to the alert dialog using ARIA attributes.

  const titleId = useId();
  const descriptionId = useId();


  // ================================
  // ESCAPE KEY HANDLING
  // ================================

  // When the dialog is open, listen for the Escape key.
  //
  // Pressing Escape closes the dialog.
  // However, closing is disabled while an action is processing.

  useEffect(() => {

    // If the dialog is closed, no keyboard listener is needed.
    if (!isOpen) {
      return undefined;
    }

    // Function that handles keyboard events.
    function handleKeyDown(event) {

      // Check whether the user pressed Escape.
      // Do not allow closing while processing.

      if (event.key === "Escape" && !isProcessing) {
        onCancel();
      }
    }

    // Register the keyboard event listener.
    window.addEventListener("keydown", handleKeyDown);

    // Cleanup:
    // Remove the listener when the dialog closes
    // or when the component is unmounted.
    //
    // This prevents unnecessary event listeners.

    return () => window.removeEventListener("keydown", handleKeyDown);

  }, [isOpen, isProcessing, onCancel]);


  // ================================
  // HIDE DIALOG WHEN CLOSED
  // ================================

  // If isOpen is false, don't render the dialog at all.

  if (!isOpen) {
    return null;
  }


  // ================================
  // SELECT VISUAL VARIANT
  // ================================

  // Get the configuration for the selected variant.
  //
  // If an invalid variant is provided,
  // use the default configuration.

  const config = VARIANT_CONFIG[variant] || VARIANT_CONFIG.default;

  // Store the selected icon component.
  const Icon = config.icon;


  // ================================
  // DIALOG UI
  // ================================

  return (

    // Full-screen background overlay.
    // The dark background makes the dialog stand out.

    <div
      className="fixed inset-0 z-[1100] flex items-center justify-center bg-black/55 p-4 backdrop-blur-[2px]"

      // Close the dialog when the user clicks outside it.
      // Do not close if the action is currently processing.

      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !isProcessing) {
          onCancel();
        }
      }}
    >

      {/* ================================
          MAIN DIALOG CONTAINER
          ================================ */}

      <div
        role="alertdialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={description ? descriptionId : undefined}
        className="w-full max-w-md rounded-2xl border border-border bg-card p-6 text-card-foreground shadow-2xl"
      >

        {/* ================================
            DIALOG HEADER
            ================================ */}

        <div className="flex items-start gap-4">

          {/* Variant-based icon container */}

          <div
            className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl ${config.iconBoxClass}`}
          >
            <Icon size={21} />
          </div>


          {/* Dialog title and description */}

          <div className="min-w-0 flex-1">

            <h2
              id={titleId}
              className="text-base font-semibold tracking-tight text-foreground"
            >
              {title}
            </h2>

            {/* Show the description only when provided. */}

            {description && (
              <p
                id={descriptionId}
                className="mt-1.5 text-sm leading-relaxed text-muted-foreground"
              >
                {description}
              </p>
            )}

          </div>


          {/* ================================
              CLOSE BUTTON
              ================================ */}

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


        {/* ================================
            DIALOG ACTION BUTTONS
            ================================ */}

        <div className="mt-6 flex items-center justify-end gap-2.5">

          {/* CANCEL BUTTON */}

          <button
            type="button"
            onClick={onCancel}
            disabled={isProcessing}
            className="inline-flex h-10 items-center justify-center rounded-lg border border-border bg-background px-4 text-sm font-medium text-foreground transition-colors hover:bg-muted disabled:cursor-not-allowed disabled:opacity-50"
          >
            {cancelLabel}
          </button>


          {/* CONFIRM BUTTON */}

          <button
            type="button"
            onClick={onConfirm}
            disabled={isProcessing}
            className={`inline-flex h-10 items-center justify-center gap-2 rounded-lg px-4 text-sm font-semibold transition-opacity disabled:cursor-not-allowed disabled:opacity-60 ${config.confirmButtonClass}`}
          >

            {/* Display a loading spinner while the action is running. */}

            {isProcessing && (
              <Loader2 size={15} className="animate-spin" />
            )}

            {/* Display the confirmation button text. */}

            {confirmLabel}

          </button>

        </div>

      </div>

    </div>
  );
}
