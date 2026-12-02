
import ProductionCard from "./ProductionCard";

// Displays all productions in the production grid.
// The optional showOverlayAlways prop controls poster information visibility.
export default function ProductionGrid({
  productions,
  onViewDetails,
  showOverlayAlways = false,
}) {
  return (
    // Semantic section identifies the collection of production cards.
    <section
      className="production-grid"
      aria-label="Productions list"
    >
      {/* Render an individual card for every production. */}
      {productions.map((production) => (
        <ProductionCard
          key={production.id}
          production={production}
          onViewDetails={onViewDetails}
          // Forward the search overlay setting to each production card.
          showOverlayAlways={showOverlayAlways}
        />
      ))}
    </section>
  );
}
