import React, { useEffect, useCallback } from "react";

export interface VariantOption<T extends string = string> {
  key: T;
  name?: string;
}

export interface PrototypeSwitcherProps<T extends string = string> {
  variants: readonly VariantOption<T>[];
  currentVariant: T;
  /**
   * Optional custom callback when switching variants.
   * If omitted, defaults to updating the `?variant=` URL search parameter.
   */
  onVariantChange?: (variant: T) => void;
}

/**
 * Floating bottom-bar switcher for UI Prototypes.
 * Automatically cycles through variants, binds ArrowLeft / ArrowRight keyboard shortcuts,
 * and completely hides itself in production builds.
 */
export function PrototypeSwitcher<T extends string = string>({
  variants,
  currentVariant,
  onVariantChange,
}: PrototypeSwitcherProps<T>) {
  // Safety Invariant: Completely invisible in production builds
  if (process.env.NODE_ENV === "production") {
    return null;
  }

  const currentIndex = variants.findIndex((v) => v.key === currentVariant);
  const activeIndex = currentIndex === -1 ? 0 : currentIndex;

  const setVariant = useCallback(
    (nextKey: T) => {
      if (onVariantChange) {
        onVariantChange(nextKey);
        return;
      }

      if (typeof window !== "undefined") {
        const url = new URL(window.location.href);
        url.searchParams.set("variant", nextKey);
        window.history.replaceState({}, "", url.toString());
        // Trigger a popstate or re-render event if needed by router
        window.dispatchEvent(new Event("popstate"));
      }
    },
    [onVariantChange]
  );

  const cyclePrevious = useCallback(() => {
    const prevIndex = (activeIndex - 1 + variants.length) % variants.length;
    const prev = variants[prevIndex];
    if (prev) {
      setVariant(prev.key);
    }
  }, [activeIndex, variants, setVariant]);

  const cycleNext = useCallback(() => {
    const nextIndex = (activeIndex + 1) % variants.length;
    const next = variants[nextIndex];
    if (next) {
      setVariant(next.key);
    }
  }, [activeIndex, variants, setVariant]);

  // Keyboard Navigation: ← and → arrows cycle variants (ignored when typing in inputs)
  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent) {
      const activeElement = document.activeElement;
      const isInputFocused =
        activeElement instanceof HTMLInputElement ||
        activeElement instanceof HTMLTextAreaElement ||
        activeElement instanceof HTMLSelectElement ||
        (activeElement instanceof HTMLElement && activeElement.isContentEditable);

      if (isInputFocused) return;

      if (event.key === "ArrowLeft") {
        event.preventDefault();
        cyclePrevious();
      } else if (event.key === "ArrowRight") {
        event.preventDefault();
        cycleNext();
      }
    }

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [cyclePrevious, cycleNext]);

  const currentOption = variants[activeIndex];

  return (
    <aside
      aria-label="UI Prototype Switcher"
      style={{
        position: "fixed",
        bottom: "1.5rem",
        left: "50%",
        transform: "translateX(-50%)",
        zIndex: 99999,
        display: "flex",
        alignItems: "center",
        gap: "0.75rem",
        padding: "0.5rem 1rem",
        backgroundColor: "rgba(15, 23, 42, 0.92)",
        backdropFilter: "blur(8px)",
        border: "1px solid rgba(148, 163, 184, 0.25)",
        borderRadius: "9999px",
        boxShadow: "0 10px 25px -5px rgba(0, 0, 0, 0.5), 0 8px 10px -6px rgba(0, 0, 0, 0.4)",
        fontFamily: "-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, sans-serif",
        fontSize: "0.875rem",
        color: "#f8fafc",
        userSelect: "none",
      }}
    >
      <span
        style={{
          display: "inline-block",
          fontSize: "0.7rem",
          fontWeight: 700,
          letterSpacing: "0.08em",
          textTransform: "uppercase",
          padding: "0.15rem 0.45rem",
          borderRadius: "4px",
          backgroundColor: "#38bdf8",
          color: "#0f172a",
        }}
      >
        Spike
      </span>

      <button
        type="button"
        onClick={cyclePrevious}
        title="Previous Variant (←)"
        style={{
          background: "transparent",
          border: "none",
          color: "#94a3b8",
          cursor: "pointer",
          padding: "0.25rem 0.5rem",
          borderRadius: "6px",
          fontSize: "1rem",
          display: "flex",
          alignItems: "center",
          transition: "color 0.15s ease",
        }}
        onMouseEnter={(e) => (e.currentTarget.style.color = "#ffffff")}
        onMouseLeave={(e) => (e.currentTarget.style.color = "#94a3b8")}
      >
        ◀
      </button>

      <div style={{ textAlign: "center", minWidth: "140px" }}>
        <strong style={{ color: "#38bdf8", marginRight: "0.35rem" }}>
          Variant {currentOption?.key}
        </strong>
        {currentOption?.name && (
          <span style={{ color: "#cbd5e1", fontSize: "0.8rem" }}>
            ({currentOption.name})
          </span>
        )}
      </div>

      <button
        type="button"
        onClick={cycleNext}
        title="Next Variant (→)"
        style={{
          background: "transparent",
          border: "none",
          color: "#94a3b8",
          cursor: "pointer",
          padding: "0.25rem 0.5rem",
          borderRadius: "6px",
          fontSize: "1rem",
          display: "flex",
          alignItems: "center",
          transition: "color 0.15s ease",
        }}
        onMouseEnter={(e) => (e.currentTarget.style.color = "#ffffff")}
        onMouseLeave={(e) => (e.currentTarget.style.color = "#94a3b8")}
      >
        ▶
      </button>

      <span style={{ fontSize: "0.75rem", color: "#64748b", marginLeft: "0.25rem" }}>
        [←/→]
      </span>
    </aside>
  );
}
