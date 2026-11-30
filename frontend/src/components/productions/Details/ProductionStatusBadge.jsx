const statusConfig = {
  PLANNED: {
    label: "Planned",
    className: "planned",
  },
  ACTIVE: {
    label: "Active",
    className: "active",
  },
  COMPLETED: {
    label: "Completed",
    className: "completed",
  },
  ARCHIVED: {
    label: "Archived",
    className: "archived",
  },
};

export default function ProductionStatusBadge({ status }) {
  const config = statusConfig[status] || {
    label: status || "Unknown",
    className: "default",
  };

  return (
    <span
      className={`production-detail-status ${config.className}`}
    >
      <span className="production-status-dot" />
      {config.label}
    </span>
  );
}