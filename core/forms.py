from django import forms

from core.i18n import tr


class StyledMixin:
    """Barcha forma maydonlariga yagona CSS klasslar va joriy tildagi matnlarni beradi."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, f in self.fields.items():
            w = f.widget
            if isinstance(w, forms.CheckboxInput):
                w.attrs["class"] = "check"
            elif isinstance(w, forms.CheckboxSelectMultiple):
                w.attrs["class"] = "check-list"
            elif isinstance(w, (forms.Select, forms.SelectMultiple)):
                w.attrs["class"] = "select"
            elif isinstance(w, forms.FileInput):
                w.attrs["class"] = "file"
            else:
                w.attrs["class"] = "input"
            f.label = tr(f.label if f.label is not None else name.replace("_", " ").capitalize())
            if f.help_text:
                f.help_text = tr(f.help_text)
            if w.attrs.get("placeholder"):
                w.attrs["placeholder"] = tr(w.attrs["placeholder"])
            if isinstance(f, forms.ModelChoiceField):
                f.label_from_instance = lambda obj: tr(str(obj))
                if getattr(f, "empty_label", None):
                    f.empty_label = "—" if set(f.empty_label) == {"-"} else tr(f.empty_label)
            elif isinstance(f, forms.ChoiceField):
                f.choices = [(k, "—" if k in ("", None) and set(str(v)) <= {"-", "—"} else tr(v)) for k, v in f.choices]
