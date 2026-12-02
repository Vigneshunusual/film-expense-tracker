
import {
  CalendarClock,
  CheckCircle2,
  Clapperboard,
  FolderKanban,
} from "lucide-react";

import ProductionStatCard from "./ProductionStatCard";

// Displays the four production summary cards.
// Optional props allow the cards to work as status filters.
export default function ProductionStats({
  stats,
  selectedStatus,
  onSelectStatus,
}) {
  // Prepare the data and icons for each summary card.
  // Optional chaining and ?? 0 safely handle missing statistics.
  const cards = [
    {
      statusKey: "ALL",
      title: "Total Productions",
      value: stats?.total ?? 0,
      description: "All organization productions",
      icon: FolderKanban,
      accent: "blue",
    },
    {
      statusKey: "ACTIVE",
      title: "Active Productions",
      value: stats?.active ?? 0,
      description: "Currently in progress",
      icon: Clapperboard,
      accent: "green",
    },
    {
      statusKey: "PLANNED",
      title: "Planned Productions",
      value: stats?.planned ?? 0,
      description: "Waiting to start",
      icon: CalendarClock,
      accent: "orange",
    },
    {
      statusKey: "COMPLETED",
      title: "Completed Productions",
      value: stats?.completed ?? 0,
      description: "Wrapped and finalized",
      icon: CheckCircle2,
      accent: "purple",
    },
  ];

  // Enable click-to-filter only when the parent provides onSelectStatus.
  const handleCardClick =
    typeof onSelectStatus === "function"
      ? (statusKey) => {
          // Clicking All or the currently selected status resets the filter.
          if (statusKey === "ALL" || selectedStatus === statusKey) {
            onSelectStatus("ALL");
          } else {
            // Otherwise, filter by the selected production status.
            onSelectStatus(statusKey);
          }
        }
      : undefined;

  return (
    // Semantic section identifies the production summary area.
    <section
      className="production-stats-grid"
      aria-label="Production summary statistics"
    >
      {/* Render one reusable card for each statistic. */}
      {cards.map((card) => (
        <ProductionStatCard
          key={card.title}
          title={card.title}
          value={card.value}
          description={card.description}
          icon={card.icon}
          accent={card.accent}
          // Highlight the selected status card, excluding the All card.
          isSelected={
            typeof onSelectStatus === "function" &&
            selectedStatus === card.statusKey &&
            card.statusKey !== "ALL"
          }
          // Keep the card display-only if filtering isn't wired up yet.
          onClick={
            handleCardClick
              ? () => handleCardClick(card.statusKey)
              : undefined
          }
        />
      ))}
    </section>
  );
}
