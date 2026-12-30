import React, { useRef, useState } from 'react'
import { MoreHorizontal, Pencil, Trash2, Play } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from '@/components/ui/dialog'
import {
  DropdownMenu,
  DropdownMenuTrigger,
  DropdownMenuContent,
  DropdownMenuItem,
} from '@/components/ui/dropdown-menu'

export function PageMark({ icon: Icon = Play }) {
  return (
    <span className="film-mark" aria-hidden="true">
      <i />
      <i />
      <i>
        <Icon size={26} fill={Icon === Play ? 'currentColor' : 'none'} />
      </i>
    </span>
  )
}

export function WelcomePage({ icon, heading, children }) {
  return (
    <section className="chat welcome collection-welcome">
      <div className="panorama" aria-hidden="true" />
      <div className="text-center">
        <div className="hero-mark">
          <PageMark icon={icon} />
        </div>
        <h1>{heading}</h1>
      </div>
      <div className="conversation mx-auto px-4 sm:px-0 pb-6 text-center">{children}</div>
    </section>
  )
}

export function Library({ heading, tools, children }) {
  return (
    <section className="page collection">
      <div className="wrap library">
        <header className="library-header">
          <h1>{heading}</h1>
          {tools}
        </header>
        <div className="library-list">{children}</div>
      </div>
    </section>
  )
}

export function RowActions({ title, onRename, onDelete }) {
  const [open, setOpen] = useState(false)
  const [renaming, setRenaming] = useState(false)
  const [value, setValue] = useState('')
  const [busy, setBusy] = useState(false)
  const trigger = useRef()
  const item = onRename ? 'chat' : 'video'
  async function submit(event) {
    event.preventDefault()
    if (busy) return
    setBusy(true)
    try {
      if (renaming) onRename(value.trim())
      else await onDelete()
      setOpen(false)
    } catch {
      toast.error('Could not delete this ' + item + '. Try again.')
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger ref={trigger} className="icon" aria-label={'Options for ' + title}>
          <MoreHorizontal size={18} />
        </DropdownMenuTrigger>
        <DropdownMenuContent
          align="end"
          onCloseAutoFocus={(e) => {
            if (open) e.preventDefault()
          }}
        >
          {onRename && (
            <DropdownMenuItem
              onSelect={() => {
                setValue(title)
                setRenaming(true)
                setOpen(true)
              }}
            >
              <Pencil />
              Rename
            </DropdownMenuItem>
          )}
          <DropdownMenuItem
            className="text-red-700 focus:bg-red-50 focus:text-red-700"
            onSelect={() => {
              setRenaming(false)
              setOpen(true)
            }}
          >
            <Trash2 />
            Delete
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      <Dialog
        open={open}
        onOpenChange={(nextOpen) => {
          if (!busy) setOpen(nextOpen)
        }}
      >
        <DialogContent
          className="max-w-sm"
          onCloseAutoFocus={(e) => {
            e.preventDefault()
            trigger.current?.focus()
          }}
        >
          <DialogTitle>{renaming ? 'Rename chat' : 'Delete ' + item + '?'}</DialogTitle>
          <form onSubmit={submit} className="space-y-5">
            {renaming ? (
              <>
                <DialogDescription className="sr-only">
                  Enter a new name for this chat.
                </DialogDescription>
                <label className="field">
                  Chat name
                  <input
                    required
                    value={value}
                    onChange={(e) => setValue(e.target.value)}
                    onFocus={(e) => e.target.select()}
                  />
                </label>
              </>
            ) : (
              <DialogDescription className="break-words">
                “{title}”
                {onRename
                  ? ' will be removed from history.'
                  : ' and its search results will be permanently deleted.'}
              </DialogDescription>
            )}
            <DialogFooter>
              <Button type="button" variant="outline" disabled={busy} onClick={() => setOpen(false)}>
                Cancel
              </Button>
              <Button
                type="submit"
                variant={renaming ? 'default' : 'destructive'}
                disabled={busy || (renaming && !value.trim())}
              >
                {renaming ? 'Save' : busy ? 'Deleting…' : 'Delete'}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </>
  )
}
