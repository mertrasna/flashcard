import { useEffect, useState } from "react";

// Light/dark mode. index.html sets <html data-theme> before the first paint;
// this hook lets the header toggle change it. A choice made with the toggle is
// remembered on this device. Until you choose, it follows the device setting.

const KEY = "theme";
const deviceDark = window.matchMedia("(prefers-color-scheme: dark)");

function apply(theme) {
  document.documentElement.dataset.theme = theme;
  document.querySelector('meta[name="theme-color"]')
    ?.setAttribute("content", theme === "dark" ? "#1a1c23" : "#f8f3e9");
}

export function useTheme() {
  const [theme, setTheme] = useState(() => document.documentElement.dataset.theme || "light");

  // Follow the device while you haven't picked one yourself.
  useEffect(() => {
    const onChange = (e) => {
      if (localStorage.getItem(KEY)) return;
      const t = e.matches ? "dark" : "light";
      apply(t);
      setTheme(t);
    };
    deviceDark.addEventListener("change", onChange);
    return () => deviceDark.removeEventListener("change", onChange);
  }, []);

  function toggle() {
    const t = theme === "dark" ? "light" : "dark";
    try { localStorage.setItem(KEY, t); } catch {}
    apply(t);
    setTheme(t);
  }
  return [theme, toggle];
}
