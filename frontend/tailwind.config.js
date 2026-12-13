/** Indigo + violet brand on soft lavender surfaces; teal, amber, rose and sky as chart accents. */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: { 950: "#100E33", 900: "#1C1A4B", 800: "#2A2766", 700: "#3A3688" },
        brand: { 50: "#EEF0FF", 100: "#E0E4FF", 500: "#6366F1", 600: "#5457E6", 700: "#4338CA" },
        teal2: { 50: "#E6FAF6", 500: "#14B8A6", 600: "#0D9488" },
        rose2: { 50: "#FFF0F3", 500: "#F43F5E", 600: "#E11D48" },
        amber2: { 50: "#FFF7E6", 500: "#F59E0B", 600: "#D97706" },
        sky2: { 50: "#E9F6FE", 500: "#0EA5E9", 600: "#0284C7" },
        ink: { DEFAULT: "rgb(var(--ink) / <alpha-value>)", soft: "rgb(var(--ink-soft) / <alpha-value>)", faint: "rgb(var(--ink-faint) / <alpha-value>)" },
        surface: { DEFAULT: "rgb(var(--surface) / <alpha-value>)", alt: "rgb(var(--surface-alt) / <alpha-value>)", line: "rgb(var(--surface-line) / <alpha-value>)" },
      },
      fontFamily: { sans: ["Inter", "ui-sans-serif", "system-ui", "Segoe UI", "sans-serif"] },
      boxShadow: { card: "0 1px 2px rgba(60,55,160,.06), 0 8px 24px rgba(60,55,160,.08)" },
    },
  },
  plugins: [],
};
