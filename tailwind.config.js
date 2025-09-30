/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./core/templates/**/*.html",
    "./templates/**/*.html",
    "./static/src/**/*.js"
  ],
  theme: {
    extend: {
      colors: {
        primary: {
          dark: '#2C191F',
          light: '#E5E6E1',
        },
        accent: {
          DEFAULT: '#AD7762',
          light: '#C49A8A',
          dark: '#8B5A47',
        },
      },
    },
  },
  plugins: [],
}
