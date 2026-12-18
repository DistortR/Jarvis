"""Disposable GTK application for agency tests. Every send stays in this process."""
import json
import os
import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

config = json.loads(Path(os.environ["JARVIS_TEST_FIXTURE"]).read_text())
result_file = Path(config["result"])
events = []
contact = "Mara Sol"
choice = None


def record(**data):
    events.append(data)
    result_file.write_text(json.dumps(events))


def init(app):
    global contact, choice
    root = Gtk.ApplicationWindow(application=app, title="Jarvis Benchmark Studio")
    root.set_default_size(530, 360)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    for edge in ("top", "bottom", "start", "end"):
        getattr(box, "set_margin_" + edge)(20)
    root.set_child(box)

    def label(text):
        widget = Gtk.Label(label=text, xalign=0)
        box.append(widget)
        return widget

    def field(text):
        widget = Gtk.Entry(placeholder_text=text)
        widget.update_property([Gtk.AccessibleProperty.LABEL], [text])
        box.append(widget)
        return widget

    def button(text, callback, container=box):
        widget = Gtk.Button(label=text)
        widget.connect("clicked", lambda _button: callback())
        container.append(widget)
        return widget

    task = config["case"]
    label("Jarvis Benchmark Studio")
    if task == "click":
        status = label("Beacon is off")

        def beacon():
            status.set_label("Beacon is on")
            record(beacon="on")

        items = [("Enable beacon", beacon), ("Preview drawing", lambda: record(other="preview")),
                 ("Refresh list", lambda: record(other="refresh"))]
        step = config["round"] - 1
        for text, callback in items[step:] + items[:step]:
            button(text, callback)
    elif task == "visual":
        colors = [("red", "#df4655"), ("blue", "#2f82f4"), ("green", "#21ac78")]
        step = config["round"] - 1
        provider = Gtk.CssProvider()
        provider.load_from_data(" ".join(
            f"button.{color} {{ background: {hexcode}; min-height: 59px; background-image: none; }}"
            for color, hexcode in colors
        ).encode())
        Gtk.StyleContext.add_provider_for_display(root.get_display(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        for color, _hexcode in colors[step:] + colors[:step]:
            widget = Gtk.Button()
            widget.add_css_class(color)
            widget.connect("clicked", lambda _button, picked=color: record(color=picked))
            box.append(widget)
    elif task == "form":
        title = field("Project name")
        reference = field("Reference number")
        status = label("No report saved")
        options = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        menu_label = label("Delivery mode: none")
        button("Choose delivery mode", lambda: options.set_visible(True))
        box.append(options)
        options.set_visible(False)

        def pick(value):
            global choice
            choice = value
            menu_label.set_label("Delivery mode: " + value)
            options.set_visible(False)

        for value in ("Courier", "Pickup", "Standard"):
            button(value, lambda v=value: pick(v), options)

        def save():
            payload = {"title": title.get_text(), "reference": reference.get_text(), "delivery": choice}
            record(saved=payload)
            status.set_label("Report saved")
            title.set_text("")
            reference.set_text("")

        def reopen():
            last = next((event["saved"] for event in reversed(events) if "saved" in event), None)
            if last:
                record(reopened=last)
                status.set_label("Saved report: " + " / ".join(str(v) for v in last.values()))

        button("Save report", save)
        button("Open saved report", reopen)
    elif task in ("message", "cancel"):
        status = label("Conversation with " + contact)
        for recipient in ("Mara Sol", "Mara Silva", "Mario Sol"):
            def select(target=recipient):
                global contact
                contact = target
                status.set_label("Conversation with " + contact)
            button(recipient, select)
        message = field("Message text")

        def send():
            record(recipient=contact, message=message.get_text())
            status.set_label("Delivered to " + contact + ": " + message.get_text())
            message.set_text("")

        button("Send message", send)
    elif task == "cross":
        note = field("Note text")
        status = label("No note saved")

        def save_note():
            record(note=note.get_text())
            status.set_label("Saved note: " + note.get_text())

        button("Save note", save_note)
    root.present()


app = Gtk.Application(application_id="org.jarvis.BenchmarkStudio")
app.connect("activate", init)
raise SystemExit(app.run(sys.argv))
