import io
import unicodedata
import uuid
from datetime import timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.validators import RegexValidator
from django.db import models as m, transaction
from django.utils import timezone
from django.utils.translation import get_language
from PIL import Image, ImageOps

from .countries import country_name

LANG = {"ar": "العربية", "fr": "Français", "en": "English"}
phone = RegexValidator(r"^\+[1-9]\d{6,14}$", "Format international +212…")


def zone(v):
    try:
        ZoneInfo(v)
    except (ValueError, ZoneInfoNotFoundError):
        raise ValidationError("Fuseau invalide")


def normalize(v):
    return " ".join(unicodedata.normalize("NFKC", v).casefold().split())


def photo():
    return m.ImageField(blank=True, upload_to="public/")


class Record(m.Model):
    created = m.DateTimeField(auto_now_add=True)
    updated = m.DateTimeField(auto_now=True)

    class Meta:
        abstract = True

    def clean(self):
        for field in self._meta.fields:
            if isinstance(field, m.ImageField):
                f = getattr(self, field.name)
                if (
                    f
                    and not f._committed
                    and (f.size > 5_000_000 or f.width * f.height > 16000000)
                ):
                    raise ValidationError({field.name: "5 Mo et 16 MP maximum"})

    def save(self, *a, **kw):
        for field in self._meta.fields:
            if isinstance(field, m.ImageField):
                f = getattr(self, field.name)
                if f and not f._committed:
                    if f.size > 5_000_000:
                        raise ValidationError("5 Mo maximum")
                    im = Image.open(f)
                    if im.width * im.height > 16000000:
                        raise ValidationError("16 MP maximum")
                    im = ImageOps.exif_transpose(im).convert("RGB")
                    im.thumbnail((1600, 1600))
                    buf = io.BytesIO()
                    im.save(buf, "WEBP", quality=87)
                    setattr(
                        self,
                        field.name,
                        ContentFile(buf.getvalue(), name=uuid.uuid4().hex + ".webp"),
                    )
        return super().save(*a, **kw)


class Translation(Record):
    ar = m.TextField("العربية")
    fr = m.TextField("Français")
    en = m.TextField("English")

    def __str__(self):
        return (self.ar if get_language() == "ar" else self.fr)[:80]

    class Meta:
        abstract = True


class Content(Translation):
    key = m.CharField(max_length=64, unique=True)

    class Meta:
        verbose_name_plural = "Contenus du site"


class Publication(Translation):
    description_ar = m.TextField("تفاصيل")
    description_fr = m.TextField("Détails")
    description_en = m.TextField("Details")
    active = m.BooleanField(default=True)

    class Meta:
        abstract = True
        ordering = ["pk"]


class FAQ(Publication):
    topic = m.PositiveSmallIntegerField(
        "Rubrique",
        choices=dict(
            enumerate(
                (
                    "Déroulement des cours",
                    "Programmes",
                    "Enseignants et langues",
                    "Horaires",
                    "Tarifs et formules",
                    "Essai et inscription",
                    "Paiement",
                    "Absences",
                    "Suivi",
                ),
                1,
            )
        ),
        null=True,
        blank=True,
    )
    position = m.PositiveSmallIntegerField("Ordre", null=True, blank=True)

    class Meta:
        verbose_name_plural = "FAQ"


STANDARD_LEVELS = (
    ("مبتدئ", "Débutant", "Beginner"),
    ("متوسط", "Intermédiaire", "Intermediate"),
    ("متقدم", "Avancé", "Advanced"),
)


class Program(Publication):
    @transaction.atomic
    def save(self, *args, **kwargs):
        creating = self._state.adding
        super().save(*args, **kwargs)
        if creating:
            for ar, fr, en in STANDARD_LEVELS:
                self.levels.create(ar=ar, fr=fr, en=en)

    icon = m.CharField(
        max_length=24,
        choices=[(s, s) for s in ["languages", "earth", "mosque", "book-open"]],
        default="languages",
    )
    image = photo()
    minimum_age = m.PositiveSmallIntegerField(default=0)

    @property
    def display_image_url(self):
        from django.templatetags.static import static

        if self.image:
            return self.image.url
        if self.icon == "languages":
            return static("programs/arabic-card.webp")
        return static(f"programs/{self.icon}.webp")

    class Meta:
        verbose_name_plural = "Programmes"


class Level(Translation):
    program = m.ForeignKey(Program, on_delete=m.CASCADE, related_name="levels")
    active = m.BooleanField(default=True)

    class Meta:
        verbose_name = "niveau"

    def __str__(self):
        return f"{self.program} · {self.ar if get_language() == 'ar' else self.fr}"


class Teacher(Publication):
    private_email = m.EmailField("E-mail professionnel vérifié (privé)", blank=True)
    image = photo()
    specialties = m.ManyToManyField(Program, blank=True)

    class Meta:
        verbose_name = "enseignant"


class Settings(Record):
    brand = m.CharField(max_length=100, default="Minaret LANGUES | Académie")
    logo = photo()
    hero = photo()
    email = m.EmailField(blank=True)
    whatsapp = m.CharField(max_length=18, blank=True, validators=[phone])
    facebook = m.URLField(blank=True)
    instagram = m.URLField(blank=True)
    tiktok = m.URLField(blank=True)
    youtube = m.URLField(blank=True)
    default_language = m.CharField(max_length=2, choices=LANG, default="ar")
    stat_students = m.PositiveIntegerField("Apprenants inscrits", null=True, blank=True)
    stat_countries = m.PositiveIntegerField("Pays représentés", null=True, blank=True)
    stat_teachers = m.PositiveIntegerField("Enseignants actifs", null=True, blank=True)
    stat_lessons = m.PositiveIntegerField("Cours dispensés", null=True, blank=True)
    notify_email = m.BooleanField(default=True)
    notify_whatsapp = m.BooleanField(default=False)
    alert_phone = m.CharField(
        "Numéro privé des alertes", max_length=18, blank=True, validators=[phone]
    )
    confirm_parents = m.BooleanField(default=True)

    class Meta:
        verbose_name_plural = "Paramètres"

    def __str__(self):
        return self.brand


class Contact(Record):
    token = m.UUIDField(null=True, unique=True, editable=False)
    kind = m.CharField(
        max_length=12,
        blank=True,
        choices={"complaint": "Réclamation", "note": "Remarque"},
    )
    language = m.CharField(max_length=2, choices=LANG, default="ar")
    name = m.CharField(max_length=150)
    email = m.EmailField()
    message = m.TextField(max_length=2500)

    def __str__(self):
        return self.name


class Parent(Record):
    @property
    def place(self):
        return country_name(self.country)

    def local_now(self, at=None):
        try:
            return (at or timezone.now()).astimezone(ZoneInfo(self.timezone))
        except (ValueError, ZoneInfoNotFoundError):
            return None

    def gmt_offset(self, at=None):
        local = self.local_now(at)
        if local is None:
            return "—"
        offset = local.strftime("%z")
        return f"GMT{offset[:3]}:{offset[3:5]}"

    def clean(self):
        from .identity import aliases

        aliases(self)

    def save(self, *args, **kwargs):
        if (
            self.pk
            and Parent.objects.filter(pk=self.pk).exclude(email=self.email).exists()
        ):
            Trial.objects.filter(parent=self).exclude(status="completed").update(
                verified=False
            )
        super().save(*args, **kwargs)

    name = m.CharField(max_length=150)
    email = m.EmailField(db_index=True)
    whatsapp = m.CharField(max_length=18, validators=[phone], db_index=True)
    country = m.CharField(max_length=100, db_index=True)
    timezone = m.CharField(max_length=80, validators=[zone])
    language = m.CharField(max_length=2, choices=LANG)

    def __str__(self):
        return self.name


class Registration(Record):
    STATES = {
        "new": "Nouvelle",
        "review": "En attente",
        "contacted": "Contactée",
        "accepted": "Acceptée",
        "rejected": "Refusée",
        "completed": "Terminée",
    }
    reference = m.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    token = m.UUIDField(unique=True, editable=False, default=uuid.uuid4)
    parent = m.OneToOneField(Parent, on_delete=m.CASCADE)
    days = m.CharField(max_length=40)
    hours = m.CharField(max_length=160)
    schedule_notes = m.TextField(blank=True)
    consent_at = m.DateTimeField(default=timezone.now, editable=False)
    status = m.CharField(max_length=15, choices=STATES, default="new", db_index=True)
    notes = m.TextField(blank=True)

    class Meta:
        verbose_name = "inscription"
        ordering = ["-created"]
        indexes = [m.Index(fields=["created"])]

    def __str__(self):
        return (
            f"#{self.pk} · {self.created:%d/%m/%Y}"
            if self.created
            else str(self.reference)
        )


class Student(Record):
    name = m.CharField(max_length=150)
    birth = m.DateField()
    notes = m.TextField(blank=True)

    @property
    def age(self):
        d = timezone.localdate()
        return (
            d.year
            - self.birth.year
            - ((d.month, d.day) < (self.birth.month, self.birth.day))
        )

    class Meta:
        verbose_name = "élève"

    def __str__(self):
        return f"{self.name} ({self.birth})"

    def clean(self):
        from .identity import aliases

        aliases(self)
        if self.birth and not 0 <= self.age <= 115:
            raise ValidationError({"birth": "Date de naissance invalide."})


class Identity(m.Model):
    student = m.ForeignKey(Student, on_delete=m.CASCADE)
    key = m.CharField(max_length=64, unique=True)


class Enrollment(Record):
    student = m.ForeignKey(Student, on_delete=m.CASCADE, related_name="applications")
    request = m.ForeignKey(Registration, on_delete=m.CASCADE, related_name="pupils")
    gender = m.CharField(max_length=20, blank=True)
    language = m.CharField(max_length=80)
    information = m.TextField(blank=True)
    identity_status = m.CharField(
        max_length=12, default="pending", db_default="legacy", editable=False,
        choices={"pending": "Identité à vérifier", "verified": "Identité vérifiée", "legacy": "Dossier antérieur"},
    )

    class Meta:
        verbose_name = "profil inscrit"
        constraints = [
            m.UniqueConstraint(fields=["student", "request"], name="unique_pupil")
        ]

    def __str__(self):
        return f"{self.student.name} · #{self.request_id}"


class Choice(Record):
    enrollment = m.ForeignKey(Enrollment, on_delete=m.CASCADE, related_name="choices")
    level = m.ForeignKey(Level, on_delete=m.PROTECT)
    experience = m.TextField(blank=True)
    goals = m.TextField(blank=True)

    class Meta:
        verbose_name = "programme choisi"

    def __str__(self):
        return str(self.level)


class Trial(Record):
    # Office confirmation is independent of an exact calendar slot.
    booked_at = m.DateTimeField(null=True, editable=False)
    booking_timezone = m.CharField(max_length=80, blank=True, null=True, editable=False)

    @property
    def confirmed(self):
        return self.verified and (self.status in ("scheduled", "completed") or
                                  self.booked_at is not None and self.status in ("none", "pending"))

    verified = m.BooleanField("Identité et e-mail du parent vérifiés", default=False)
    STATES = {
        "none": "Non planifié",
        "pending": "À confirmer",
        "scheduled": "Confirmé",
        "completed": "Effectué",
        "cancelled": "Annulé",
    }
    student = m.OneToOneField(Student, on_delete=m.CASCADE, related_name="trial")
    parent = m.ForeignKey(Parent, on_delete=m.CASCADE)
    teacher = m.ForeignKey(Teacher, on_delete=m.PROTECT, null=True, blank=True)
    start = m.DateTimeField(null=True, blank=True, verbose_name="Début UTC")
    end = m.DateTimeField(null=True, blank=True, verbose_name="Fin UTC")
    meet = m.URLField(
        blank=True,
        validators=[
            RegexValidator(r"^https://meet\.google\.com/[a-z]{3}-[a-z]{4}-[a-z]{3}$")
        ],
    )
    status = m.CharField(max_length=15, choices=STATES, default="none", db_index=True)

    class Meta:
        verbose_name = "cours d’essai"
        constraints = [
            m.CheckConstraint(
                condition=m.Q(status__in=["none", "cancelled"])
                | m.Q(
                    start__isnull=False,
                    end__isnull=False,
                    end=m.F("start") + timedelta(hours=1),
                ),
                name="hour_trial",
            )
        ]

    def clean(self):
        if self.status in ("scheduled", "completed") and not self.verified:
            raise ValidationError("Vérifiez le parent et son adresse.")
        if self.verified and self.student_id and self.parent_id and Enrollment.objects.filter(
            student_id=self.student_id, request__parent_id=self.parent_id, identity_status="pending"
        ).exists():
            raise ValidationError("Vérifiez d’abord l’identité dans le dossier d’inscription.")
        if self.pk and Trial.objects.filter(pk=self.pk, status="completed").exists():
            raise ValidationError("Essai déjà effectué.")
        if self.status not in ("none", "cancelled") and (
            not self.start or self.end != self.start + timedelta(hours=1)
        ):
            raise ValidationError("Durée obligatoire de 60 minutes.")
        if self.status in ("scheduled", "completed") and not (
            self.teacher_id and self.meet
        ):
            raise ValidationError("Enseignant et lien Meet requis.")

    def save(self, *a, **kw):
        if self.status == "cancelled":
            self.booked_at = None
            self.booking_timezone = ""
        self.clean()
        super().save(*a, **kw)
        History.objects.create(
            trial=self,
            status="booked" if self.booked_at and self.status in ("none", "pending") else self.status,
            start=self.start,
            end=self.end,
            teacher=self.teacher,
        )

    def __str__(self):
        return str(self.student)


class History(Record):
    trial = m.ForeignKey(Trial, on_delete=m.CASCADE, related_name="history")
    status = m.CharField(max_length=15, choices={**Trial.STATES, "booked": "Programmée"})
    start = m.DateTimeField(null=True)
    end = m.DateTimeField(null=True)
    teacher = m.ForeignKey(Teacher, on_delete=m.PROTECT, null=True)

    class Meta:
        verbose_name_plural = "Historique"


class Notification(Record):
    candidate = m.ForeignKey("Candidate", on_delete=m.CASCADE, null=True, blank=True)
    request = m.ForeignKey(Registration, on_delete=m.CASCADE, null=True, blank=True)
    contact = m.ForeignKey(Contact, on_delete=m.CASCADE, null=True, blank=True)
    trial = m.ForeignKey(Trial, on_delete=m.CASCADE, null=True, blank=True)
    channel = m.CharField(max_length=30, default="dashboard")
    state = m.CharField(max_length=50, default="Nouvelle")
    read = m.BooleanField(default=False)

    class Meta:
        ordering = ["-created"]

    def __str__(self):
        return f"{self.channel} · {self.state}"


class Credential(Translation):
    teacher = m.ForeignKey(Teacher, on_delete=m.CASCADE, related_name="credentials")
    category = m.CharField(
        max_length=32,
        choices={
            "qualification": "Diplômes",
            "experience": "Expérience",
            "languages": "Langues",
            "specialty": "Spécialité",
        },
    )

    class Meta:
        verbose_name = "rubrique du profil"


class RateWindow(m.Model):
    bucket = m.CharField(max_length=80, primary_key=True)
    expires = m.DateTimeField(db_index=True)
    count = m.PositiveIntegerField(default=0)


class Candidate(Record):
    token = m.UUIDField(unique=True, editable=False)
    name = m.CharField("Nom", max_length=150)
    email = m.EmailField()
    subject = m.CharField("Matière", max_length=120)
    experience = m.TextField("Expérience", max_length=2500)
    cv = m.BinaryField()

    class Meta:
        verbose_name = "Candidature"
        verbose_name_plural = "Candidatures"
        ordering = ["-created"]

    def __str__(self):
        return self.name


class Admission(m.Model):
    archived_at = m.DateTimeField(null=True, editable=False)
    trial = m.OneToOneField(Trial, on_delete=m.PROTECT, editable=False)
    enrollment = m.OneToOneField(Enrollment, on_delete=m.PROTECT, editable=False)
    accepted = m.BooleanField(editable=False)
    decided_by = m.ForeignKey("auth.User", on_delete=m.PROTECT, editable=False, related_name="+")
    decided_at = m.DateTimeField("Date d’admission", auto_now_add=True, db_index=True)
    reason = m.TextField(blank=True, editable=False)
    notes = m.TextField("Notes de suivi", blank=True)

    class Meta:
        verbose_name = "élève officiel"
        verbose_name_plural = "Élèves officiels"
        default_permissions = ("view", "change")
        permissions = [("decide_admission", "Décider après un cours d’essai"),
                       ("archive_admission", "Archiver ou restaurer un élève officiel")]
        ordering = ["-decided_at", "-pk"]

    def __str__(self):
        return self.trial.student.name

    def save(self, *args, **kwargs):
        if self._state.adding:
            trial = self.trial
            if not (trial.confirmed and
                    self.enrollment.student_id == trial.student_id and
                    self.enrollment.request.parent_id == trial.parent_id and
                    self.enrollment.identity_status == "verified"):
                raise ValidationError("Dossier non admissible.")
            kwargs["force_insert"] = True
        else:
            kwargs["update_fields"] = ["notes"]
        super().save(*args, **kwargs)


class LessonSlot(m.Model):
    admission = m.ForeignKey(Admission, on_delete=m.CASCADE, related_name="slots")
    program = m.ForeignKey(Program, on_delete=m.PROTECT, verbose_name="Programme")
    teacher = m.ForeignKey(Teacher, on_delete=m.PROTECT, verbose_name="Enseignant")
    day = m.PositiveSmallIntegerField("Jour", choices=list(enumerate(
        ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]
    )))
    start = m.TimeField("Heure locale")
    timezone = m.CharField("Fuseau horaire", max_length=80, validators=[zone],
                           help_text="Africa/Casablanca · Europe/Paris · America/Montreal")

    class Meta:
        verbose_name = "cours confirmé"
        verbose_name_plural = "Cours confirmés"
        ordering = ["day", "start"]
        constraints = [m.UniqueConstraint(
            fields=["admission", "day", "start", "timezone"], name="unique_official_slot"
        )]

    def clean(self):
        if self.admission_id and not self.admission.accepted:
            raise ValidationError("Admission requise.")

    def __str__(self):
        return f"{self.program} · {self.get_day_display()} {self.start:%H:%M} ({self.timezone})"


class RefusalReceipt(m.Model):
    """Non-content audit trail, deliberately independent of the deleted records."""
    pending_delete = m.BooleanField(default=False, editable=False)
    trial_number = m.PositiveBigIntegerField(unique=True)
    pupil_number = m.PositiveBigIntegerField()
    operator_number = m.PositiveBigIntegerField()
    recorded_at = m.DateTimeField(auto_now_add=True)

    class Meta:
        default_permissions = ()
        permissions = [("purge_refused_pupil", "Refuser et supprimer un dossier individuel")]
