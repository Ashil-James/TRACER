import * as React from 'react'
import { cva } from 'class-variance-authority'
import { cn } from '@/lib/utils'

const badgeVariants = cva(
  'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium transition-colors whitespace-nowrap',
  {
    variants: {
      variant: {
        default: 'border-transparent bg-[#171721] text-white',
        secondary: 'border-lavender-200/80 bg-lavender-50 text-lavender-700',
        blue: 'border-ice-200 bg-ice-50 text-[#3B62B8]',
        outline: 'border-border bg-white text-muted-foreground',
        success: 'border-emerald-200 bg-emerald-50 text-emerald-700',
        warning: 'border-amber-200 bg-amber-50 text-amber-700',
        info: 'border-sky-200 bg-sky-50 text-sky-700',
        destructive: 'border-rose-200 bg-rose-50 text-rose-700',
        muted: 'border-border/80 bg-[#F4F4F8] text-[#55556A]',
      },
    },
    defaultVariants: {
      variant: 'default',
    },
  }
)

function Badge({ className, variant, ...props }) {
  return <div className={cn(badgeVariants({ variant }), className)} {...props} />
}

export { Badge, badgeVariants }
