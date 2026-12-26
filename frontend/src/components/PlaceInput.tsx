import { useEffect, useId, useRef, useState } from "react";
import { searchPlaces } from "../api";
import type { Place } from "../types";

interface Props {
  label: string;
  value: Place | null;
  onChange: (place: Place | null) => void;
  error?: string;
}

/** Address search with a keyboard-friendly list (WAI-ARIA combobox pattern). */
export function PlaceInput({ label, value, onChange, error }: Props) {
  const id = useId();
  const [text, setText] = useState(value?.label ?? "");
  const [options, setOptions] = useState<Place[]>([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [status, setStatus] = useState<"idle" | "loading" | "empty" | "failed">("idle");
  const typed = useRef(false);

  // The parent can set a place itself (swap, example trip).
  useEffect(() => {
    if (value) {
      typed.current = false;
      setText(value.label);
      setOpen(false);
    }
  }, [value]);

  useEffect(() => {
    if (!typed.current || text.trim().length < 3) {
      setOptions([]);
      setStatus("idle");
      return;
    }
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      setStatus("loading");
      try {
        const found = await searchPlaces(text.trim(), controller.signal);
        if (controller.signal.aborted) return;
        setOptions(found);
        setActive(0);
        setStatus(found.length ? "idle" : "empty");
      } catch {
        if (controller.signal.aborted) return;
        setOptions([]);
        setStatus("failed");
      }
    }, 250);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [text]);

  const choose = (place: Place) => {
    typed.current = false;
    setText(place.label);
    setOpen(false);
    onChange(place);
  };

  const onKeyDown = (event: React.KeyboardEvent) => {
    if (event.key === "Escape") setOpen(false);
    if (!open || !options.length) return;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      setActive((i) => (i + (event.key === "ArrowDown" ? 1 : -1) + options.length) % options.length);
    }
    if (event.key === "Enter") {
      event.preventDefault();
      choose(options[active]);
    }
  };

  const note = { idle: "", loading: "Searching", empty: "No US place found", failed: "Search is unavailable. Try again." }[status];
  const showList = open && (options.length > 0 || note !== "");

  return (
    <div className="field place">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        type="text"
        role="combobox"
        autoComplete="off"
        spellCheck={false}
        placeholder="City or address"
        value={text}
        aria-expanded={showList}
        aria-controls={`${id}-list`}
        aria-autocomplete="list"
        aria-activedescendant={showList && options.length ? `${id}-${active}` : undefined}
        aria-invalid={Boolean(error)}
        aria-describedby={error ? `${id}-error` : undefined}
        onChange={(e) => {
          typed.current = true;
          setText(e.target.value);
          setOpen(true);
          if (value) onChange(null);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={onKeyDown}
      />
      {showList && (
        <ul className="suggestions" id={`${id}-list`} role="listbox" aria-label={label}>
          {options.map((place, i) => (
            <li
              key={place.label}
              id={`${id}-${i}`}
              role="option"
              aria-selected={i === active}
              onMouseDown={(e) => {
                e.preventDefault(); // keep focus, so blur does not close the list first
                choose(place);
              }}
            >
              {place.label}
            </li>
          ))}
          {!options.length && <li className="note">{note}</li>}
        </ul>
      )}
      {error && (
        <p className="field-error" id={`${id}-error`}>
          {error}
        </p>
      )}
    </div>
  );
}
