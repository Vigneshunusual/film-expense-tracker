import { useEffect, useRef, useState } from "react";
import { Check, RefreshCw } from "lucide-react";

const MIN_SPIN_MS = 450;
const SUCCESS_FLASH_MS = 1400;

export default function ScheduleRefreshButton({
  onRefresh,
  isFetching = false,
  ariaLabel = "Refresh",
  size = "md",
  surface = "card",
  onError,
}) {
  const [isSpinning, setIsSpinning] = useState(false);
  const [justRefreshed, setJustRefreshed] = useState(false);

  const isMountedRef = useRef(true);
  const flashTimerRef = useRef(null);

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
      if (flashTimerRef.current) {
        clearTimeout(flashTimerRef.current);
      }
    };
  }, []);

  const isBusy = isFetching || isSpinning;

  const handleClick = async () => {
    if (isBusy || typeof onRefresh !== "function") return;

    if (flashTimerRef.current) {
      clearTimeout(flashTimerRef.current);
      flashTimerRef.current = null;
    }

    setJustRefreshed(false);
    setIsSpinning(true);

    try {
      const [result] = await Promise.all([
        onRefresh(),
        new Promise((resolve) => setTimeout(resolve, MIN_SPIN_MS)),
      ]);

      if (!isMountedRef.current) return;

      if (result?.isError || result?.error) {
        onError?.(result.error);
        return;
      }

      setJustRefreshed(true);
      flashTimerRef.current = setTimeout(() => {
        if (isMountedRef.current) {
          setJustRefreshed(false);
        }
      }, SUCCESS_FLASH_MS);
    } catch (error) {
      if (isMountedRef.current) {
        onError?.(error);
      }
    } finally {
      if (isMountedRef.current) {
        setIsSpinning(false);
      }
    }
  };

  const sizeClasses =
    size === "sm"
      ? "h-8 w-8 rounded-lg"
      : "h-10 w-10 rounded-xl shadow-xs";

  const surfaceClass =
    surface === "background" ? "bg-background" : "bg-card";

  const iconSize = size === "sm" ? 14 : 15;

  const stateClasses = justRefreshed
    ? "border-emerald-500/45 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400"
    : `border-border ${surfaceClass} text-foreground hover:bg-accent`;

  return (
    <button
      type="button"
      onClick={handleClick}
      disabled={isBusy}
      aria-label={ariaLabel}
      title={justRefreshed ? "Refreshed" : ariaLabel}
      className={`inline-flex items-center justify-center border transition-colors disabled:opacity-60 ${sizeClasses} ${stateClasses}`}
    >
      {justRefreshed && !isBusy ? (
        <Check size={iconSize} />
      ) : (
        <RefreshCw
          size={iconSize}
          className={isBusy ? "animate-spin text-blue-600 dark:text-blue-400" : ""}
        />
      )}
    </button>
  );
}
