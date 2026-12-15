from django import forms
from django.utils.translation import get_language
from unfold.widgets import UnfoldAdminSelectWidget

from .models import Enrollment
from .registration import COMMUNICATION_LANGUAGES


class PathForm(forms.ModelForm):
    class Meta:
        model = Enrollment
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        ar = get_language() == "ar"
        choices = {
            key: names[0 if ar else 1] for key, names in COMMUNICATION_LANGUAGES.items()
        }
        for key, options in (
            ("language", choices),
            (
                "gender",
                {
                    "": "—",
                    "Female": "أنثى" if ar else "Féminin",
                    "Male": "ذكر" if ar else "Masculin",
                },
            ),
        ):
            if key not in self.fields:
                continue
            current = self.initial.get(key)
            if current and current not in options:
                if key == "gender" and current in (
                    "أنثى",
                    "Féminin",
                    "ذكر",
                    "Masculin",
                ):
                    default = "Female" if current in ("أنثى", "Féminin") else "Male"
                    options[current] = options.pop(default)
                else:
                    options[current] = current
            field = self.fields[key]
            self.fields[key] = forms.ChoiceField(
                label=("لغة التواصل" if ar else "Langue de communication")
                if key == "language"
                else field.label,
                choices=options,
                required=field.required,
                widget=UnfoldAdminSelectWidget,
            )
