
import { getProductionStatusMeta } from "../../../utils/productionUtils";


// ================================
// STATUS BADGE STYLES
// ================================

// Each production status has its own visual style.
//
// planned   → Amber
// active    → Green
// completed → Blue
// archived  → Grey
//
// These Tailwind classes support both light and dark modes.

const BADGE_VARIANT_CLASSES = {

  planned:
    "border-amber-500/25 bg-amber-500/12 text-amber-700 dark:text-amber-300",

  active:
    "border-emerald-500/25 bg-emerald-500/12 text-emerald-700 dark:text-emerald-300",

  completed:
    "border-blue-500/25 bg-blue-500/12 text-blue-700 dark:text-blue-300",

  archived:
    "border-border bg-muted text-muted-foreground",

  // Default styling for unknown or unsupported statuses.
  default:
    "border-border bg-muted text-foreground",
};


// ================================
// PRODUCTION STATUS BADGE
// ================================

// Reusable component to display a production's current status.
//
// status    → Status received from Django.
// className → Optional additional CSS classes.
//
// This component can be reused in:
// 1. Production List cards.
// 2. Production Details header.
// 3. Other Production-related components.

export default function ProductionStatusBadge({
  status,
  className = "",
}) {

  // Get the normalized status information from productionUtils.js.
  //
  // Example:
  // "PLANNED" returns:
  // {
  //   label: "Planned",
  //   className: "planned",
  //   description: "Scheduled and waiting to begin"
  // }

  const meta = getProductionStatusMeta(status);


  // Find the matching Tailwind styling for the status.
  // If no matching style exists, use the default style.

  const variantClass =
    BADGE_VARIANT_CLASSES[meta.className] ||
    BADGE_VARIANT_CLASSES.default;


  // ================================
  // BADGE UI
  // ================================

  return (

    <span

      // Apply the status styling and any additional
      // classes supplied by the parent component.

      className={`inline-flex w-fit items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-semibold tracking-tight whitespace-nowrap ${variantClass} ${className}`.trim()}

      // Show the status description when the user
      // moves the mouse over the badge.

      title={meta.description || undefined}
    >

      {/* Small circular status indicator. */}

      <span
        className="h-1.5 w-1.5 shrink-0 rounded-full bg-current"
        aria-hidden="true"
      />

      {/* Display the normalized status label. */}

      {meta.label}

    </span>
  );
}
