from django import forms


class StyledMixin:
    """Barcha forma maydonlariga yagona CSS klasslarini beradi."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for f in self.fields.values():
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
