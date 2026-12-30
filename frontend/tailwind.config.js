/** @type {import('tailwindcss').Config} */
export default {
  darkMode: ['class'],
  content: [
    './index.html',
    './src/**/*.{js,jsx}',
  ],
  theme: {
    container: {
      center: true,
      padding: '2rem',
      screens: {
        '2xl': '1400px',
      },
    },
    extend: {
      fontFamily: {
        sans: ['DM Sans Variable', 'system-ui', '-apple-system', 'BlinkMacSystemFont', 'Segoe UI', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'SFMono-Regular', 'Menlo', 'monospace'],
      },
      colors: {
        border: 'hsl(var(--border))',
        input: 'hsl(var(--input))',
        ring: 'hsl(var(--ring))',
        background: 'hsl(var(--background))',
        foreground: 'hsl(var(--foreground))',
        primary: {
          DEFAULT: 'hsl(var(--primary))',
          foreground: 'hsl(var(--primary-foreground))',
        },
        secondary: {
          DEFAULT: 'hsl(var(--secondary))',
          foreground: 'hsl(var(--secondary-foreground))',
        },
        destructive: {
          DEFAULT: 'hsl(var(--destructive))',
          foreground: 'hsl(var(--destructive-foreground))',
        },
        muted: {
          DEFAULT: 'hsl(var(--muted))',
          foreground: 'hsl(var(--muted-foreground))',
        },
        accent: {
          DEFAULT: 'hsl(var(--accent))',
          foreground: 'hsl(var(--accent-foreground))',
        },
        popover: {
          DEFAULT: 'hsl(var(--popover))',
          foreground: 'hsl(var(--popover-foreground))',
        },
        card: {
          DEFAULT: 'hsl(var(--card))',
          foreground: 'hsl(var(--card-foreground))',
        },
        sidebar: {
          DEFAULT: '#F7F7FA',
          foreground: '#1F1F2E',
          border: '#ECECF2',
          accent: '#EEEDF7',
        },
        lavender: {
          50: '#F6F4FE',
          100: '#ECE8FD',
          200: '#DDD6FB',
          300: '#C4B7F7',
          400: '#A590F0',
          500: '#8C72E6',
          600: '#7657D6',
          700: '#6444BA',
        },
        ice: {
          50: '#F2F6FF',
          100: '#E5EDFF',
          200: '#CCDDFD',
          400: '#7AA2F7',
        },
      },
      borderRadius: {
        lg: 'var(--radius)',
        md: 'calc(var(--radius) - 2px)',
        sm: 'calc(var(--radius) - 4px)',
        xl: 'calc(var(--radius) + 4px)',
        '2xl': 'calc(var(--radius) + 8px)',
        '3xl': '1.5rem',
      },
      boxShadow: {
        xs: '0 1px 2px rgba(17, 17, 24, 0.04)',
        composer: '0 2px 12px rgba(108, 92, 231, 0.06), 0 1px 3px rgba(17, 17, 24, 0.04)',
        'composer-focus': '0 4px 24px rgba(124, 102, 236, 0.14), 0 1px 4px rgba(17, 17, 24, 0.05)',
        card: '0 1px 3px rgba(17, 17, 24, 0.04), 0 1px 2px rgba(17, 17, 24, 0.02)',
        'card-hover': '0 8px 24px rgba(108, 92, 231, 0.09), 0 2px 6px rgba(17, 17, 24, 0.04)',
        shell: '0 20px 60px rgba(76, 62, 130, 0.08), 0 4px 16px rgba(17, 17, 24, 0.04)',
        orb: '0 18px 40px -10px rgba(138, 114, 240, 0.55), 0 6px 16px -4px rgba(122, 162, 247, 0.35)',
        'send-orb': '0 4px 14px rgba(126, 98, 238, 0.45), inset 0 1px 2px rgba(255, 255, 255, 0.65)',
      },
      keyframes: {
        'accordion-down': {
          from: { height: '0' },
          to: { height: 'var(--radix-content-height)' },
        },
        'accordion-up': {
          from: { height: 'var(--radix-content-height)' },
          to: { height: '0' },
        },
        'orb-float': {
          '0%, 100%': { transform: 'translateY(0px) scale(1)' },
          '50%': { transform: 'translateY(-4px) scale(1.015)' },
        },
        'pulse-soft': {
          '0%, 100%': { opacity: '0.55' },
          '50%': { opacity: '1' },
        },
        'fade-up': {
          '0%': { opacity: '0', transform: 'translateY(8px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
      },
      animation: {
        'accordion-down': 'accordion-down 0.2s ease-out',
        'accordion-up': 'accordion-up 0.2s ease-out',
        'orb-float': 'orb-float 6s ease-in-out infinite',
        'pulse-soft': 'pulse-soft 2.2s ease-in-out infinite',
        'fade-up': 'fade-up 0.28s ease-out forwards',
      },
    },
  },
  plugins: [require('tailwindcss-animate')],
}
