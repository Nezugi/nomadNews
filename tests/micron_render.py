"""Render Micron markup with the REAL NomadNet parser and report what a
visitor would actually see: plain text, links (label + target), form
fields (name + prefilled data), headings and dividers.

Used to verify escaping against ground truth instead of against our own
assumptions about Micron. Needs the `nomadnet` package (pulls in urwid);
tests that use it are skipped without it.
"""
try:
    import urwid
    from nomadnet.ui.textui import MicronParser as MP
    HAVE_PARSER = True
except Exception:  # pragma: no cover - depends on environment
    HAVE_PARSER = False


class _FakeApp:
    """The parser asks the running NomadNet app for its theme and screen
    (to register colour palette entries). Outside the app, supply a
    minimal stand-in with a real urwid screen object (never started)."""
    def __init__(self):
        import nomadnet.ui.TextUI as TextUI
        self.config = {"textui": {"theme": TextUI.THEME_DARK}}

        class _UI:
            pass
        self.ui = _UI()
        self.ui.screen = urwid.raw_display.Screen()
        self.ui.colormode = 256


_fake_app = None


def _ensure_app():
    global _fake_app
    import nomadnet
    try:
        nomadnet.NomadNetworkApp.get_shared_instance()
    except Exception:
        if _fake_app is None:
            _fake_app = _FakeApp()
        nomadnet.NomadNetworkApp.get_shared_instance = staticmethod(lambda: _fake_app)


class _Delegate:
    """url_delegate stand-in: makes the parser emit LinkSpec link parts."""
    pass


class Rendered:
    def __init__(self):
        self.text_parts = []      # plain (non-link) text fragments
        self.links = []           # (label, target, fields)
        self.fields = []          # dicts: name, data, width, ...
        self.header_texts = []    # text of heading rows
        self.dividers = 0
        self.lines = []           # (visible text of one source line, section depth)

    @property
    def plain(self):
        return "".join(self.text_parts)

    @property
    def all_text(self):
        """Everything a reader can see: text, link labels, field contents."""
        return (self.plain + "".join(l[0] for l in self.links)
                + "".join(f.get("data", "") for f in self.fields))


def render(markup):
    """Parse `markup` exactly like NomadNet's browser does."""
    if not HAVE_PARSER:
        raise RuntimeError("nomadnet not installed")
    out = Rendered()
    orig_make_output = MP.make_output

    def recording_make_output(state, line, url_delegate, pre_escape=False):
        parts = orig_make_output(state, line, url_delegate, pre_escape)
        line_text = "".join(p[1] for p in parts or [] if isinstance(p, tuple) and len(p) == 2)
        out.lines.append((line_text, state["depth"]))
        for p in parts or []:
            if isinstance(p, dict):
                out.fields.append(p)
            elif isinstance(p, tuple) and len(p) == 2:
                spec, text = p
                if isinstance(spec, MP.LinkSpec):
                    out.links.append((text, spec.link_target, spec.link_fields))
                else:
                    out.text_parts.append(text)
        out.text_parts.append("\n")
        return parts

    _ensure_app()
    MP.make_output = recording_make_output
    try:
        attrmaps = MP.markup_to_attrmaps(markup, url_delegate=_Delegate())
    finally:
        MP.make_output = orig_make_output

    header_rows = set(getattr(attrmaps, "header_rows", []))
    for idx, am in enumerate(attrmaps):
        w = am.original_widget
        while isinstance(w, (urwid.Padding, urwid.AttrMap)):
            w = w.original_widget
        if isinstance(w, urwid.Divider):
            out.dividers += 1
        if idx in header_rows:
            try:
                out.header_texts.append(w.get_text()[0])
            except Exception:
                pass
    return out
