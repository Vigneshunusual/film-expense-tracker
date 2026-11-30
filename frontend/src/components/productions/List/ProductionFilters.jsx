import { Search, Filter, X } from "lucide-react";

export default function ProductionFilters({
  searchQuery,
  onSearchChange,
  selectedStatus,
  onStatusChange,
  totalCount,
  filteredCount,
}) {
  return (
    <div className="production-filters">
      <div className="production-search-wrapper">
        <Search size={18} />

        <input
          type="text"
          placeholder="Search by production name or code..."
          value={searchQuery}
          onChange={(event) => onSearchChange(event.target.value)}
        />

        {searchQuery && (
          <button
            type="button"
            className="production-search-clear"
            onClick={() => onSearchChange("")}
            aria-label="Clear search"
          >
            <X size={16} />
          </button>
        )}
      </div>

      <div className="production-filter-wrapper">
        <Filter size={17} />

        <select
          value={selectedStatus}
          onChange={(event) => onStatusChange(event.target.value)}
          aria-label="Filter productions by status"
        >
          <option value="ALL">All Statuses</option>
          <option value="PLANNED">Planned</option>
          <option value="ACTIVE">Active</option>
          <option value="COMPLETED">Completed</option>
          <option value="ARCHIVED">Archived</option>
        </select>
      </div>

      <div className="production-results-count">
        Showing <strong>{filteredCount}</strong> of{" "}
        <strong>{totalCount}</strong> productions
      </div>
    </div>
  );
}