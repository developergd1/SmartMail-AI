import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: ["class"],
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        background: "#0A0A0A",
        surface: "#0F0F11",
        panel: "#18181B",
        foreground: "#FFFFFF",
        muted: "#71717A",
        accent: {
          DEFAULT: "#0898A8",
          pressed: "#067A87",
          gold: "#E8A818",
          crimson: "#E81818",
          foreground: "#FFFFFF",
        },
        border: {
          DEFAULT: "rgba(255, 255, 255, 0.10)",
          subtle: "rgba(255, 255, 255, 0.06)",
        },
      },
      fontFamily: {
        sans: ["Inter", "-apple-system", "BlinkMacSystemFont", "Segoe UI", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      borderRadius: {
        none: "0px",
        DEFAULT: "0px",
      },
      screens: {
        xs: "560px",
        md: "768px",
        lg: "1000px",
        xl: "1280px",
      },
    },
  },
  plugins: [],
};

export default config;
