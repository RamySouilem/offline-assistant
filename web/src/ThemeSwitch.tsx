import { useState } from "react";

/** Dark unless light was chosen. `index.html` applies the choice before the first paint. */
export function ThemeSwitch() {
  const [light, setLight] = useState(document.documentElement.dataset.theme === "light");

  function change() {
    const next = light ? "dark" : "light";
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem("theme", next);
    } catch {
      // Storage can be blocked. The choice then lasts until the page is closed.
    }
    setLight(!light);
  }

  return (
    <button type="button" className="theme" onClick={change}>
      <svg viewBox="0 0 20 20" aria-hidden="true">
        {light ? (
          <path d="M16.5 12.3A7 7 0 0 1 7.7 3.5a7 7 0 1 0 8.8 8.8Z" />
        ) : (
          <path d="M10 6.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7ZM10 1v2.5M10 16.5V19M1 10h2.5M16.5 10H19M3.6 3.6l1.8 1.8M14.6 14.6l1.8 1.8M3.6 16.4l1.8-1.8M14.6 5.4l1.8-1.8" />
        )}
      </svg>
      {light ? "Dark mode" : "Light mode"}
    </button>
  );
}
