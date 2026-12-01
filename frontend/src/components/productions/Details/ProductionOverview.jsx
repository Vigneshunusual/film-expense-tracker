import { useState } from "react";

import {
  Clapperboard,
  CalendarDays,
  Clock,
  Hash,
  User,
  IndianRupee,
  FileText,
  Image as ImageIcon,
} from "lucide-react";

import ProductionStatusBadge from "./ProductionStatusBadge";

// =========================================
// DATE FORMATTING
// =========================================

function formatDate(dateString) {
  if (!dateString) return "Not specified";

  const date = new Date(`${dateString}T00:00:00`);

  if (Number.isNaN(date.getTime())) {
    return "Not available";
  }

  return date.toLocaleDateString("en-IN", {
    day: "2-digit",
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
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

// =========================================
// BUDGET FORMATTING
// =========================================

function formatBudget(value) {
  if (value === null || value === undefined || value === "") {
    return "Not specified";
  }

  return Number(value).toLocaleString("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  });
}

// =========================================
// POSTER URL
// =========================================

function getPosterUrl(poster) {
  if (!poster) return "";

  if (poster.startsWith("http")) {
    return poster;
  }

  return `http://localhost:8000${
    poster.startsWith("/") ? "" : "/"
  }${poster}`;
}

// =========================================
// DETAIL ITEM
// =========================================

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

// =========================================
// MAIN COMPONENT
// =========================================

export default function ProductionOverview({ production }) {
  const [isOpen, setIsOpen] = useState(false);

  const posterUrl = getPosterUrl(production.poster);

  return (
    <section
      className={`production-overview-card ${
        isOpen ? "overview-open" : ""
      }`}
      onMouseLeave={() => setIsOpen(false)}
    >

      {/* =================================
          LEFT SIDE
      ================================= */}

      <div className="production-overview-main">

        {/* POSTER */}

        <div
          className="production-overview-poster"
          onMouseEnter={() => setIsOpen(true)}
          onClick={() => setIsOpen((previous) => !previous)}
          role="button"
          tabIndex={0}
          aria-label="Show production details"
          onKeyDown={(event) => {
            if (event.key === "Enter" || event.key === " ") {
              event.preventDefault();
              setIsOpen((previous) => !previous);
            }
          }}
        >

          {posterUrl ? (
            <img
              src={posterUrl}
              alt={`${production.name} poster`}
            />
          ) : (
            <div className="production-overview-poster-placeholder">
              <ImageIcon size={32} />
              <span>No Poster</span>
            </div>
          )}

        </div>

        {/* BASIC INFORMATION */}

        <div className="production-overview-main-content">

          <span className="production-overview-eyebrow">
            PRODUCTION
          </span>

          <h2>
            {production.name || "Untitled Production"}
          </h2>

          <div className="production-overview-main-meta">

            <span>
              <Hash size={14} />
              {production.code || "NO CODE"}
            </span>

            <ProductionStatusBadge
              status={production.status}
            />

          </div>

          <p className="production-overview-hint">
            Hover over poster to explore details
          </p>

        </div>

      </div>

      {/* =================================
          RIGHT SIDE
      ================================= */}

      <div
        className="production-overview-floating-panel"
        aria-hidden={!isOpen}
      >

        {/* HEADING */}

        <div className="production-overview-floating-heading">

          <div>
            <span>PRODUCTION DETAILS</span>

            <h3>
              {production.name || "Untitled Production"}
            </h3>
          </div>

          <Clapperboard size={23} />

        </div>

        {/* DETAILS GRID */}

        <div className="production-overview-grid">

          <OverviewItem
            icon={User}
            label="Director"
          >
            {production.director_name || "Not specified"}
          </OverviewItem>

          <OverviewItem
            icon={User}
            label="Producer"
          >
            {production.producer_name || "Not specified"}
          </OverviewItem>

          <OverviewItem
            icon={IndianRupee}
            label="Total Budget"
          >
            {formatBudget(production.total_budget)}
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

        {/* DESCRIPTION */}

        <div className="production-overview-description">

          <div className="production-overview-label">
            <FileText size={16} />
            <span>Description</span>
          </div>

          <p>
            {production.description || "No description added yet."}
          </p>

        </div>

      </div>

    </section>
  );
}