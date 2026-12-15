from django import forms
from django.utils.translation import get_language
from unfold.widgets import UnfoldAdminSelectWidget

from .models import Enrollment, Registration
from .registration import COMMUNICATION_LANGUAGES


class ScheduleForm(forms.ModelForm):
    class Meta:
        model = Registration
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        ar = get_language() == "ar"
        days = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"]
        labels = (
            ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
            if ar
            else [
                "Lundi",
                "Mardi",
                "Mercredi",
                "Jeudi",
                "Vendredi",
                "Samedi",
                "Dimanche",
            ]
        )
        options = {
            "days": dict(zip(days, labels, strict=True)),
            "hours": {f"{i:02}:00": f"{i:02}:00" for i in range(24)},
        }
        for key, choices in options.items():
            if key not in self.fields:
                continue
            selected = [
                v.strip() for v in self.initial.get(key, "").split(",") if v.strip()
            ]
            # Preserve older manually entered slots until staff explicitly remove them.
            for item in selected:
                choices.setdefault(item, item)
            self.initial[key] = selected
            self.fields[key] = forms.MultipleChoiceField(
                label=self.fields[key].label,
                choices=choices,
                widget=forms.CheckboxSelectMultiple(attrs={"class": "office-slots"}),
            )

    def clean_days(self):
        return ", ".join(self.cleaned_data["days"])

    def clean_hours(self):
        values = self.cleaned_data["hours"]
        hours = ", ".join(values)
        if len(hours) > Registration._meta.get_field("hours").max_length:
            return ",".join(values)
        return hours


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
