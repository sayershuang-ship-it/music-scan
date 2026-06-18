/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        surface: {
          900: "#0f0f14",
          800: "#16161f",
          700: "#1e1e2a",
          600: "#252535",
          500: "#2e2e40",
        },
        accent: {
          DEFAULT: "#7c3aed",
          light: "#a855f7",
          dark: "#5b21b6",
        },
      },
    },
  },
  plugins: [],
};
