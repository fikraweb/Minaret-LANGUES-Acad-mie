from django.db import migrations

from school.initial_content import TEXT

GOALS = [
    (
        "نشر وتعليم اللغة العربية للأطفال والبالغين من مختلف الجنسيات.",
        "Promouvoir et enseigner l’arabe aux enfants et aux adultes de toutes nationalités.",
        "Promote and teach Arabic to children and adults of all nationalities.",
    ),
    (
        "مساعدة أبناء الجاليات المقيمة بالخارج على تعلم اللغة العربية والمحافظة على ارتباطهم بها.",
        "Aider les enfants des familles établies à l’étranger à apprendre l’arabe et à garder un lien vivant avec cette langue.",
        "Help children in communities abroad learn Arabic and maintain their connection to the language.",
    ),
    (
        "تعليم القرآن الكريم وتحفيظ سوره وفق مستوى كل متعلم.",
        "Enseigner le Coran et accompagner la mémorisation des sourates selon le niveau de chaque élève.",
        "Teach the Quran and guide each learner in memorizing its chapters at their own level.",
    ),
    (
        "ترسيخ المبادئ والقيم الإسلامية من خلال برامج تربوية هادفة.",
        "Transmettre les principes et les valeurs de l’islam à travers des programmes aux objectifs pédagogiques précis.",
        "Foster Islamic principles and values through purposeful educational programs.",
    ),
    (
        "تطوير مهارات اللغة الإنجليزية لدى الأطفال والبالغين.",
        "Développer les compétences en anglais des enfants et des adultes.",
        "Develop English language skills in children and adults.",
    ),
    (
        "توفير فرص تعليمية مرنة ومتاحة للمتعلمين داخل المغرب وخارجه.",
        "Offrir des possibilités d’apprentissage souples et accessibles au Maroc et à l’étranger.",
        "Offer flexible, accessible learning opportunities in Morocco and abroad.",
    ),
    (
        "اعتماد أساليب تعليمية تراعي الفروق الفردية والمستويات العمرية.",
        "Adapter les méthodes pédagogiques à l’âge et aux particularités de chaque élève.",
        "Adapt teaching methods to each learner’s age and individual needs.",
    ),
    (
        "ضمان المتابعة المستمرة والتواصل الإيجابي مع الأسر.",
        "Assurer un suivi continu et des échanges constructifs avec les familles.",
        "Provide ongoing support and maintain constructive communication with families.",
    ),
]


def update_profile(apps, schema_editor):
    content = apps.get_model("school", "Content").objects.using(
        schema_editor.connection.alias
    )
    content.update_or_create(
        key="overview",
        defaults={
            "ar": "نبذة عن الأكاديمية",
            "fr": "Présentation de l’académie",
            "en": "About the academy",
        },
    )
    story = next(
        line.split("|")[1] for line in TEXT.splitlines() if line.startswith("story|")
    )
    content.filter(key="story").update(
        ar=story.replace(". ", ".\n\n"),
        fr="""L’académie associe excellence scolaire et accompagnement pédagogique dans quatre programmes consacrés à l’arabe, au Coran, à l’éducation islamique et à l’anglais.

Nous aidons les familles à transmettre l’arabe à leurs enfants et à renforcer leur lien avec cette langue, en particulier au sein des communautés marocaines, arabes et musulmanes établies à l’étranger. Nous accueillons aussi les élèves vivant au Maroc et toute personne qui souhaite apprendre l’arabe ou perfectionner ses compétences linguistiques.

Des enseignants qualifiés, formés à la pédagogie, assurent des cours individuels et un suivi continu adaptés au niveau et aux besoins de chaque élève.""",
        en="""The academy combines academic excellence with educational guidance through programs in Arabic, Quran studies, Islamic education and English.

We help families teach their children Arabic and strengthen their connection to the language, especially in Moroccan, Arab and Muslim communities abroad. We also welcome learners in Morocco and anyone wishing to learn Arabic or improve their language skills.

Qualified educators provide individual lessons and ongoing support tailored to each learner’s level and needs.""",
    )
    content.filter(key="goals").update(
        **{
            lang: "؛".join(row[i] for row in GOALS)
            for i, lang in enumerate(("ar", "fr", "en"))
        }
    )


class Migration(migrations.Migration):
    dependencies = [("school", "0003_teacher_private_email")]
    operations = [migrations.RunPython(update_profile)]
