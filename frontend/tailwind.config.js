/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["var(--font-sans)", "system-ui", "sans-serif"],
        display: ["var(--font-display)", "system-ui", "sans-serif"],
      },
      colors: {
        forest: { 950: "#0b241c", 900: "#0f2f25", 800: "#16392e", 700: "#1d4a3b", 600: "#2a5e4c", 500: "#3f7a64" },
        mint: { 50: "#f3f9f6", 100: "#e6f2ec", 200: "#d2e8dd", 300: "#b5d6c6", 400: "#8fbfa8" },
        amber: { 300: "#e9c77b", 400: "#dcae55", 500: "#c99a3a" },
        rust: { 400: "#c8694a", 600: "#8a3a22", 700: "#6e2d1a" },
        ink: { 900: "#0f2a22", 700: "#33473f", 500: "#5b6b66", 300: "#9aa8a3", 200: "#d8e0dc", 100: "#eef2f0" },
      },
      boxShadow: { card: "0 1px 2px rgba(15,42,34,.04), 0 8px 24px rgba(15,42,34,.06)" },
    },
  },
};
