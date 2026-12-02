
import { Filter, Search, X } from "lucide-react";

// Displays the production search field, status filter and results count.
export default function ProductionFilters({
  searchQuery,
  onSearchChange,
  selectedStatus,
  onStatusChange,
  totalCount,
  filteredCount,
}) {
  // Use the singular form when there is exactly one production.
  const productionWord = totalCount === 1 ? "production" : "productions";

  return (
    <div className="production-filters">

      {/* Search field for finding productions by name or code. */}
      <div className="production-search-wrapper">
        {/* Decorative search icon; hidden from screen readers. */}
        <Search size={17} aria-hidden="true" />

        <input
          type="text"
          placeholder="Search by production name or code..."
          aria-label="Search productions by name or code"
          value={searchQuery}
          onChange={(event) => onSearchChange(event.target.value)}
        />

        {/* Show the clear button only when the search field has text. */}
        {searchQuery && (
          <button
            type="button"
            className="production-search-clear"
            onClick={() => onSearchChange("")}
            aria-label="Clear search"
          >
            <X size={15} aria-hidden="true" />
          </button>
        )}
      </div>

      {/* Dropdown for filtering productions by their current status. */}
      <div className="production-filter-wrapper">
        {/* Decorative filter icon. */}
        <Filter size={16} aria-hidden="true" />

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

      {/* Displays how many productions match the current filters. */}
      <div className="production-results-count">
        Showing <strong>{filteredCount}</strong> of{" "}
        <strong>{totalCount}</strong> {productionWord}
      </div>
    </div>
  );
}
