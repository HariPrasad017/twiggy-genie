/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        genie: {
          ivory: "#FFF9F1",
          cream: "#F7EFE5",
          charcoal: "#252323",
          plum: "#482C42",
          coral: "#EF654A",
          saffron: "#F4B544",
          rose: "#EBC7BE",
          success: "#27845B",
          warning: "#C88925",
          error: "#C64A4A",
        },
      },
      fontFamily: {
        display: ['"Plus Jakarta Sans"', "Inter", "system-ui", "sans-serif"],
        sans: ["Inter", "system-ui", "-apple-system", "sans-serif"],
        ui: ['"DM Sans"', "Inter", "system-ui", "sans-serif"],
      },
      boxShadow: {
        "warm-sm": "0 2px 8px rgba(37, 35, 35, 0.05)",
        "warm-md": "0 8px 24px rgba(72, 44, 66, 0.08)",
      },
    },
  },
  plugins: [],
};
