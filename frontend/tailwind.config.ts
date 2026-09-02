import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      // Optom.uz brand scale (Phase 22). Not yet applied across existing
      // pages — those still use Tailwind's built-in `green-*`/`blue-*`
      // utilities directly. This gives future work a named, central token
      // to migrate onto instead of guessing shade numbers again.
      colors: {
        brand: {
          50: "#eff6ff",
          100: "#dbeafe",
          600: "#2563eb",
          700: "#1d4ed8",
          800: "#1e40af",
        },
      },
    },
  },
  plugins: [],
};

export default config;
