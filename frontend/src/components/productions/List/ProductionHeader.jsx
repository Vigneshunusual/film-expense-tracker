
import { Clapperboard, Plus, RefreshCw } from "lucide-react";

// Displays the Productions page title and its action buttons.
// The parent component (ProductionList) supplies all props and API handlers.
export default function ProductionHeader({
  isOwner,
  onCreate,
  onRefresh,
  refreshing,
}) {
  return (
    // Semantic header identifies the top section of the Productions page.
    <header className="production-header">
      <div className="production-header-content">

        {/* Decorative page icon. Screen readers can ignore this icon. */}
        <div className="production-header-icon" aria-hidden="true">
          <Clapperboard size={22} />
        </div>

        {/* min-w-0 allows the text container to shrink on narrow screens. */}
        <div className="min-w-0">
          <h1>Productions</h1>
          <p>
            Manage and track all your productions in one place.
          </p>
        </div>
      </div>

      <div className="production-header-actions">
        {/* Refresh button requests the latest production data. */}
        <button
          type="button"
          className="production-button production-button-secondary"
          onClick={onRefresh}
          disabled={refreshing}
          aria-busy={refreshing}
        >
          <RefreshCw
            size={15}
            className={refreshing ? "production-spin" : ""}
            aria-hidden="true"
          />
          <span>{refreshing ? "Refreshing..." : "Refresh"}</span>
        </button>

        {/* Only organization Owners can create a new production. */}
        {isOwner && (
          <button
            type="button"
            className="production-button production-button-primary"
            onClick={onCreate}
          >
            <Plus size={17} aria-hidden="true" />
            <span>New Production</span>
          </button>
        )}
      </div>
    </header>
  );
}
