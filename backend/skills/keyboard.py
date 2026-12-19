"""Allowlisted Chrome keyboard shortcuts."""


KEYS = {
    "new window": "{Ctrl}n",
    "downloads": "{Ctrl}j", "history": "{Ctrl}h", "bookmark": "{Ctrl}d",
    "next match": "{F3}", "previous match": "{Shift}{F3}",
    "new tab": "{Ctrl}t", "close tab": "{Ctrl}w", "reopen tab": "{Ctrl}{Shift}t",
    "next tab": "{Ctrl}{Tab}", "previous tab": "{Ctrl}{Shift}{Tab}",
    "back": "{Alt}{Left}", "forward": "{Alt}{Right}", "reload": "{Ctrl}r",
    "zoom in": "{Ctrl}=", "zoom out": "{Ctrl}-", "reset zoom": "{Ctrl}0",
    "address bar": "{Ctrl}l", "full screen": "{F11}", "select word": "{Ctrl}{Shift}{Right}",
    "select line": "{Home}{Shift}{End}", "delete word": "{Ctrl}{Backspace}",
    "scroll to top": "{Ctrl}{Home}", "scroll to bottom": "{Ctrl}{End}",
    "page up": "{PageUp}", "page down": "{PageDown}", "shift tab": "{Shift}{Tab}",
    "copy": "{Ctrl}c", "paste": "{Ctrl}v", "cut": "{Ctrl}x", "select all": "{Ctrl}a",
    "undo": "{Ctrl}z", "redo": "{Ctrl}y", "find": "{Ctrl}f",
    **{key: "{" + key.title() + "}" for key in
       "enter esc tab backspace space delete home end left right up down".split()},
}
