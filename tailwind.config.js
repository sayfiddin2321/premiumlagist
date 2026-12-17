module.exports = {
  darkMode: "class",
  content: ["./templates/landing.html"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Inter", "sans-serif"],
        display: ["Plus Jakarta Sans", "Inter", "sans-serif"],
      },
      colors: {
        navy: {
          950: "#050d17",
          900: "#07111e",
          800: "#0d1d31",
        },
        brand: {
          orange: "#f37021",
          light: "#ff8c3b",
        },
      },
    },
  },
  plugins: [],
};
