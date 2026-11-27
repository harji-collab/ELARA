/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: { sans: ['Inter', '"Noto Sans Tamil"', 'system-ui', 'sans-serif'] },
      colors: {
        ink: { 950: '#060914', 900: '#0A0F1F', 850: '#0E1428', 800: '#131A33', 700: '#1B2445', 600: '#273158' },
        brand: { 300: '#9DB5FF', 400: '#7396FF', 500: '#4F7CFF', 600: '#3B63E6' },
        violet: { 400: '#A78BFA', 500: '#8B5CF6', 600: '#7C3AED' },
      },
      boxShadow: { glow: '0 0 0 1px rgba(79,124,255,.25), 0 8px 40px -8px rgba(79,124,255,.35)' },
      keyframes: {
        'fade-up': { from: { opacity: '0', transform: 'translateY(8px)' }, to: { opacity: '1', transform: 'none' } },
        pulseDot: { '0%,100%': { opacity: '1' }, '50%': { opacity: '.35' } },
      },
      animation: { 'fade-up': 'fade-up .35s ease-out both', 'pulse-dot': 'pulseDot 1.6s ease-in-out infinite' },
    },
  },
  plugins: [],
}
