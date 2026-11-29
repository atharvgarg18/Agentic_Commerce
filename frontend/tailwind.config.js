export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  safelist: [
    // Force-compile all classes used dynamically
    "bg-emerald-950","border-emerald-800","text-emerald-400",
    "bg-red-950","border-red-800","text-red-400",
    "bg-amber-950","border-amber-800","text-amber-400",
    "bg-blue-950","border-blue-800","text-blue-400","bg-blue-700","hover:bg-blue-600",
    "bg-slate-800","bg-slate-900","border-slate-700","border-slate-800",
    "text-slate-100","text-slate-400","text-slate-500","text-slate-600",
  ],
  theme: {
    extend: {
      fontFamily: {
        mono: ['"JetBrains Mono"', '"Fira Code"', 'Consolas', 'monospace'],
        sans: ['Inter', 'system-ui', 'sans-serif'],
      },
      colors: {
        navy: {
          950: "#070f1c",
          900: "#0c1829",
          800: "#102035",
          700: "#162840",
          600: "#1e3450",
          500: "#27425e",
        },
      },
      gridTemplateColumns: {
        ledger: "72px minmax(150px,1.5fr) 84px 84px 1fr",
      },
    },
  },
  plugins: [],
};
