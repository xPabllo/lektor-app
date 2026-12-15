import { useState, useRef, useEffect } from "react";
import { Check, ChevronRight, ChevronDown } from "lucide-react";
const steps = [
  "Źródło",
  "Transkrypcja",
  "Tłumaczenie",
  "Lektor",
  "Pobierz",
  "YouTube",
];
export function Steps({
  step,
  until,
  go,
  disabled,
}: {
  step: number;
  until: number;
  go: (n: number) => void;
  disabled: boolean;
}) {
  const [expanded, setExpanded] = useState(false);
  const nav = useRef<HTMLElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!expanded) return;
    function close(e: Event) {
      if (!nav.current?.contains(e.target as Node)) setExpanded(false);
    }
    window.addEventListener("pointerdown", close);
    window.addEventListener("focusin", close);
    return () => {
      window.removeEventListener("pointerdown", close);
      window.removeEventListener("focusin", close);
    };
  }, [expanded]);
  return (
    <nav
      ref={nav}
      aria-label="Etapy projektu"
      onKeyDown={(e) => {
        if (e.key === "Escape" && expanded) {
          setExpanded(false);
          trigger.current?.focus();
        }
      }}
    >
      <button
        className="current-step"
        aria-expanded={expanded}
        aria-controls="steps"
        ref={trigger}
        onClick={() => setExpanded(!expanded)}
      >
        <span>
          {step + 1}/{steps.length}
        </span>{" "}
        {steps[step]} <ChevronDown size={14} />
      </button>
      <ol className="steps" id="steps">
        {steps.map((label, i) => (
          <li
            key={label}
            className={step === i ? "active" : i < until ? "passed" : ""}
          >
            {i > 0 && (
              <ChevronRight className="separator" aria-hidden size={14} />
            )}
            <button
              onClick={() => {
                if (expanded) trigger.current?.focus();
                setExpanded(false);
                go(i);
              }}
              aria-current={step === i ? "step" : undefined}
              aria-label={label}
              disabled={disabled || i > until}
            >
              <span>
                {i < until && step !== i ? (
                  <Check size={12} strokeWidth={2.5} />
                ) : (
                  i + 1
                )}
              </span>
              {label}
            </button>
          </li>
        ))}
      </ol>
    </nav>
  );
}
