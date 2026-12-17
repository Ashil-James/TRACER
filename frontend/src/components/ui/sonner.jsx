import { Toaster as Sonner } from 'sonner'

export function Toaster(props) {
  return (
    <Sonner
      position="bottom-right"
      toastOptions={{
        classNames: {
          toast:
            'group rounded-xl border border-border bg-white text-foreground shadow-lg font-sans text-sm',
          description: 'text-muted-foreground text-xs',
          actionButton: 'bg-[#171721] text-white rounded-lg text-xs px-3 py-1.5',
          cancelButton: 'bg-[#F2F1F8] text-foreground rounded-lg text-xs px-3 py-1.5',
        },
      }}
      {...props}
    />
  )
}
