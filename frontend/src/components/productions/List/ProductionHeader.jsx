import { Plus, RefreshCw, Clapperboard } from "lucide-react";

export default function ProductionHeader({
  isOwner,
  onCreate,
  onRefresh,
  refreshing,
}) {
  return (
    <div className="production-header">
      <div className="production-header-content">
        <div className="production-header-icon">
          <Clapperboard size={24} />
        </div>

        <div>
          <h1>Productions</h1>
          <p>Manage and monitor all your film productions.</p>
        </div>
      </div>

      <div className="production-header-actions">
        <button
          type="button"
          className="production-button production-button-secondary"
          onClick={onRefresh}
          disabled={refreshing}
        >
          <RefreshCw
            size={16}
            className={refreshing ? "production-spin" : ""}
          />
          Refresh
        </button>

        {isOwner && (
          <button
            type="button"
            className="production-button production-button-primary"
            onClick={onCreate}
          >
            <Plus size={18} />
            New Production
          </button>
        )}
      </div>
    </div>
  );
}