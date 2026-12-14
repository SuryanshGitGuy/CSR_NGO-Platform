/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        brand: {
          50: "#eef7f4",
          100: "#d6ece4",
          500: "#176953",
          600: "#125543",
          700: "#0e4335",
          900: "#082920",
        },
      },
    },
  },
  plugins: [],
};
