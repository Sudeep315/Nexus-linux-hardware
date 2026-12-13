/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
      colors: {
        nexus: {
          bg: "var(--nexus-bg)",
          surface: "var(--nexus-surface)",
          elevated: "var(--nexus-elevated)",
          border: "var(--nexus-border)",
          text: "var(--nexus-text)",
          muted: "var(--nexus-muted)",
          accent: "var(--nexus-accent)",
        },
      },
    },
  },
  plugins: [],
};
