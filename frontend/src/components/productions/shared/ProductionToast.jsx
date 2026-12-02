// // #When a user performs an action, the application should display a small notification instead of leaving them wondering whether it worked.

// Examples:
// - Production created successfully.
// - Production updated successfully.
// - Production activated successfully.
// - Production completed successfully.
// - Production archived successfully.
// - Production restored successfully.



import { useEffect } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Info,
  X,
} from "lucide-react";


// ================================
// TOAST STYLE CONFIGURATION
// ================================

// Defines the appearance of each notification type.
//
// success → Green icon for successful actions.
// error   → Red icon for failed actions.
// info    → General information notification.
//
// Each type has its own icon, background and border styling.

const TOAST_STYLES = {

  success: {
    icon: CheckCircle2,
    containerClass:
      "border-emerald-500/30 bg-card text-foreground shadow-lg",
    iconClass:
      "bg-emerald-500/12 text-emerald-600 dark:text-emerald-400",
  },

  error: {
    icon: AlertCircle,
    containerClass:
      "border-destructive/35 bg-card text-foreground shadow-lg",
    iconClass:
      "bg-destructive/12 text-destructive",
  },

  info: {
    icon: Info,
    containerClass:
      "border-border bg-card text-foreground shadow-lg",
    iconClass:
      "bg-primary/10 text-primary",
  },
};


// ================================
// PRODUCTION TOAST COMPONENT
// ================================

// Reusable notification component.
//
// toast       → Contains notification title, message and type.
// onDismiss   → Function to close the notification.
// duration    → How long the notification stays visible.
//
// Default duration is 5000 milliseconds (5 seconds).

export default function ProductionToast({
  toast,
  onDismiss,
  duration = 5000,
}) {


  // ================================
  // AUTOMATIC DISMISSAL
  // ================================

  // useEffect manages the automatic closing timer.
  //
  // When a notification appears, start a timer.
  // After the specified duration, automatically close it.
  //
  // If a new notification arrives, restart the timer.
  // If the component is removed, clear the existing timer.

  useEffect(() => {

    // If there is no notification message
    // or the duration is zero, don't start a timer.

    if (!toast?.message || !duration) {
      return undefined;
    }

    // Start a timer to dismiss the notification.
    const timer = window.setTimeout(() => {
      onDismiss();
    }, duration);

    // Cleanup:
    // Clear the timer when the notification changes
    // or when the component is unmounted.

    return () => window.clearTimeout(timer);

  }, [toast, duration, onDismiss]);


  // ================================
  // HIDE TOAST WHEN EMPTY
  // ================================

  // If there is no message, don't display anything.

  if (!toast?.message) {
    return null;
  }


  // ================================
  // SELECT NOTIFICATION STYLE
  // ================================

  // Get the notification type.
  // If no type is provided, use "info".

  const type = toast.type || "info";

  // Find the matching visual configuration.
  // If an unknown type is provided, use the info style.

  const style = TOAST_STYLES[type] || TOAST_STYLES.info;

  // Store the selected icon component.
  const Icon = style.icon;


  // ================================
  // TOAST USER INTERFACE
  // ================================

  return (

    // Main notification wrapper.
    //
    // Desktop → Bottom-right corner.
    // Mobile  → Bottom of the screen with horizontal spacing.
    //
    // pointer-events-none allows clicks to pass through
    // the empty surrounding area.

    <div
      className="pointer-events-none fixed inset-x-4 bottom-4 z-[1200] flex justify-end sm:inset-x-auto sm:right-6 sm:bottom-6 sm:w-full sm:max-w-sm"
      aria-live="polite"
    >

      {/* ================================
          NOTIFICATION CONTAINER
          ================================ */}

      <div
        // Error notifications use alert semantics.
        // Other notifications use status semantics.

        role={type === "error" ? "alert" : "status"}

        className={`pointer-events-auto flex w-full items-start gap-3 rounded-xl border p-4 ${style.containerClass}`}
      >

        {/* ================================
            NOTIFICATION ICON
            ================================ */}

        <div
          className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ${style.iconClass}`}
        >
          <Icon size={18} />
        </div>


        {/* ================================
            NOTIFICATION CONTENT
            ================================ */}

        <div className="min-w-0 flex-1 pt-0.5">

          {/* Display the title only if provided. */}

          {toast.title && (
            <p className="text-sm font-semibold text-foreground">
              {toast.title}
            </p>
          )}

          {/* Display the notification message. */}

          <p className="text-sm leading-snug text-muted-foreground">
            {toast.message}
          </p>

        </div>


        {/* ================================
            MANUAL DISMISS BUTTON
            ================================ */}

        {/* User can close the notification immediately
            instead of waiting for the automatic timer. */}

        <button
          type="button"
          onClick={onDismiss}
          aria-label="Dismiss notification"
          className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
        >
          <X size={15} />
        </button>

      </div>

    </div>
  );
}
