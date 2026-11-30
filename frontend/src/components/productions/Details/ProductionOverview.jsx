import {
  Clapperboard,
  CalendarDays,
  Clock,
  Hash,
} from "lucide-react";

import ProductionStatusBadge from "./ProductionStatusBadge";

function formatDate(dateString) {
  if (!dateString) return "Not specified";

  const date = new Date(`${dateString}T00:00:00`);

  if (Number.isNaN(date.getTime())) {
    return "Not available";
  }

  return date.toLocaleDateString("en-IN", {
    date: "2-digit",
    month: "short",
    year: "numeric",
  });
}

function formatUpdatedAt(dateString) {
  if (!dateString) return "Not available";

  const date = new Date(dateString);

  if (Number.isNaN(date.getTime())) {
    return "Not available";
  }

  return date.toLocaleString("en-IN", {
    date: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function OverviewItem({ icon: Icon, label, children }) {
  return (
    <div className="production-overview-item">
      <div className="production-overview-label">
        <Icon size={16} />
        <span>{label}</span>
      </div>

      <div className="production-overview-value">
        {children}
      </div>
    </div>
  );
}

export default function ProductionOverview({ production }) {
  return (
    <section className="production-overview-card">
      <div className="production-section-heading">
        <div className="production-section-icon">
          <Clapperboard size={21} />
        </div>

        <div>
          <h2>Production Overview</h2>
          <p>Basic information about this production.</p>
        </div>
      </div>

      <div className="production-overview-grid">
        <OverviewItem
          icon={Clapperboard}
          label="Production Name"
        >
          {production.name || "Not available"}
        </OverviewItem>

        <OverviewItem
          icon={Hash}
          label="Production Code"
        >
          {production.code || "Not available"}
        </OverviewItem>

        <OverviewItem
          icon={Clock}
          label="Production Status"
        >
          <ProductionStatusBadge status={production.status} />
        </OverviewItem>

        <OverviewItem
          icon={CalendarDays}
          label="Start Date"
        >
          {formatDate(production.start_date)}
        </OverviewItem>

        <OverviewItem
          icon={CalendarDays}
          label="Expected End Date"
        >
          {formatDate(production.end_date)}
        </OverviewItem>

        <OverviewItem
          icon={Clock}
          label="Last Updated"
        >
          {formatUpdatedAt(production.updated_at)}
        </OverviewItem>
      </div>
    </section>
  );
}