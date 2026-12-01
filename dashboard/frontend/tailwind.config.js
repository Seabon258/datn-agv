/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        // GIAO DIEN SANG (2026-12-01): nen trang / xam rat nhat, chu dam, mau trang thai dam hon de doc ro tren nen trang
        bg: '#F4F6F9',
        sidebar: '#FFFFFF',
        card: '#FFFFFF',
        card2: '#F1F4F8',
        border: '#E2E7EE',
        border2: '#CBD3DE',
        primary: { DEFAULT: '#1F6FEB', soft: 'rgba(31,111,235,0.10)' },
        success: { DEFAULT: '#15924F', soft: 'rgba(21,146,79,0.10)' },
        warning: { DEFAULT: '#B7791F', soft: 'rgba(214,158,46,0.14)' },
        danger: { DEFAULT: '#D92D3A', soft: 'rgba(217,45,58,0.09)' },
        info: { DEFAULT: '#0B7FB5', soft: 'rgba(11,127,181,0.10)' },
        violet: { DEFAULT: '#6D5BD0' },
        ink: { DEFAULT: '#18212F', muted: '#536176', dim: '#8691A3' },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'SFMono-Regular', 'Consolas', 'monospace'],
      },
      borderRadius: { xl: '14px', '2xl': '18px' },
      boxShadow: {
        card: '0 1px 2px rgba(16,24,40,0.05), 0 1px 3px rgba(16,24,40,0.06)',
        glow: '0 1px 2px rgba(31,111,235,.25)',
      },
    },
  },
  plugins: [],
}
