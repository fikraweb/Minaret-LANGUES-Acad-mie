from django.db import migrations
from school.initial_content import PROGRAMS

COPY = """programTitle|البرامج التعليمية|Programmes éducatifs|Educational programs
programIntro|تقدم الأكاديمية برامج تعليمية عن بُعد للأطفال والبالغين من مختلف الجنسيات، داخل المغرب وخارجه، ابتداءً من سن الرابعة، من خلال حصص فردية تراعي مستوى كل متعلم واحتياجاته.|Au Maroc comme à l’étranger, l’académie accueille les enfants dès quatre ans et les adultes de toutes nationalités. Chaque cours individuel en ligne est adapté au niveau et aux besoins de l’élève.|We welcome children aged four and up and adults of all nationalities, in Morocco and abroad. Each private online lesson is tailored to the learner’s level and needs.
syllabus|محتوى البرنامج|Au programme|What you’ll learn
ageTitle|الفئات العمرية والمستويات|Âges et niveaux|Ages and levels
ageInfo|تستقبل الأكاديمية الأطفال ابتداءً من سن 4 سنوات، بالإضافة إلى البالغين، مع توفير برامج للمبتدئين والمتوسطين والمتقدمين، حسب طبيعة المادة التعليمية ومستوى كل متعلم.|Les cours sont ouverts aux enfants dès 4 ans et aux adultes. Selon la matière et les acquis de l’élève, nous proposons des parcours de niveau débutant, intermédiaire ou avancé.|Children aged 4 and up and adults are welcome. Beginner, intermediate and advanced pathways are available depending on the subject and the learner’s current skills.
timeTitle|مدة الحصص ونظام الدراسة|Durée et organisation des cours|Lesson length and format
timeInfo|المدة المعتمدة للحصة هي 60 دقيقة، ويمكن تكييف نظام الدراسة وفق احتياجات المتعلم والبرنامج المختار.|Une séance dure habituellement 60 minutes. Nous adaptons le rythme aux besoins de l’élève et au programme choisi.|A standard lesson lasts 60 minutes. We adapt the schedule to the learner’s needs and chosen program.
timeOptions|كما يمكن توفير حصص مكثفة تصل إلى ساعتين، أو تقسيم وقت الدراسة إلى حصتين مدة كل واحدة 30 دقيقة، حسب الاتفاق مع الأسرة واحتياجات المتعلم.|En accord avec la famille et selon les besoins de l’élève, nous pouvons proposer un cours intensif de deux heures maximum ou répartir une heure en deux séances de 30 minutes.|Depending on the learner’s needs and by agreement with the family, we can offer intensive lessons of up to two hours or split an hour into two 30-minute sessions.
privateInfo|تعتمد الأكاديمية نظام التعليم الفردي (Cours particuliers)، حيث يستفيد كل متعلم من متابعة خاصة تتناسب مع مستواه وسرعة تقدمه.|Les cours sont individuels. Chaque élève bénéficie d’un accompagnement personnalisé qui tient compte de son niveau et de son rythme de progression.|All lessons are one-to-one. Each learner receives personal guidance suited to their level and pace of progress."""

# A line starting with "- " is a curriculum item in the editable description.
LESSONS = {
    "languages": """يستهدف الأطفال والبالغين، وخاصة أبناء الجاليات المغربية والعربية المقيمة بالخارج، وكل الراغبين في تعلم اللغة العربية.|Ce parcours s’adresse à tous ceux qui souhaitent apprendre l’arabe, notamment aux enfants des familles marocaines et arabes vivant à l’étranger.|This program welcomes anyone interested in Arabic, especially children from Moroccan and Arab families living abroad.
الفئات العمرية: ابتداءً من 4 سنوات والبالغون.|Âges : enfants dès 4 ans et adultes.|Ages: children 4 and up and adults.
- تعلم الحروف العربية ومخارجها.|- Reconnaître les lettres arabes et apprendre à les articuler.|- Learn Arabic letters and how to articulate their sounds.
- القراءة والكتابة.|- Lire et écrire.|- Read and write.
- تحسين النطق والتعبير.|- Améliorer la prononciation et l’expression.|- Improve pronunciation and expression.
- تنمية مهارات الفهم والتواصل.|- Développer la compréhension et la communication.|- Build comprehension and communication skills.
- اكتساب المفردات والتراكيب اللغوية.|- Enrichir son vocabulaire et construire des phrases.|- Expand vocabulary and learn sentence patterns.
كما يمكن أن يشمل البرنامج دروس القرآن الكريم والتربية الإسلامية وفق احتياجات المتعلم.|Selon les besoins de l’élève, le parcours peut aussi inclure des cours de Coran et d’éducation islamique.|The program can also include Quran and Islamic education lessons according to the learner’s needs.""",
    "book-open": """برنامج موجه للأطفال والبالغين، ويشمل:|Ce parcours s’adresse aux enfants et aux adultes.|This program is open to children and adults.
- حفظ القرآن الكريم بالتدرج.|- Mémoriser progressivement le Coran.|- Memorize the Quran gradually.
- مراجعة السور المحفوظة وتثبيتها.|- Réviser les sourates apprises pour les retenir durablement.|- Review memorized surahs to strengthen recall.
- تعلم القراءة القرآنية.|- Apprendre à lire le Coran.|- Learn to read the Quran.
- تحسين التلاوة والنطق.|- Affiner la récitation et la prononciation.|- Improve recitation and pronunciation.
يتم تحديد مستوى الانطلاق وفق قدرات المتعلم ومستواه.|Le point de départ dépend des capacités et des acquis de l’élève.|The starting point depends on the learner’s abilities and prior knowledge.""",
    "mosque": """يهدف إلى تعريف الأطفال بدينهم وتعزيز معارفهم الإسلامية بأسلوب تربوي مبسط يناسب أعمارهم.|Les enfants découvrent leur religion et approfondissent leurs connaissances de l’islam grâce à des explications simples adaptées à leur âge.|Children explore their faith and deepen their understanding of Islam through clear, age-appropriate lessons.
- العقيدة الإسلامية.|- Les fondements de la foi musulmane.|- Islamic beliefs.
- العبادات وأحكامها الأساسية.|- Les pratiques religieuses et leurs règles essentielles.|- Acts of worship and their basic rules.
- السيرة النبوية.|- La vie du prophète Mohammed.|- The life of the Prophet Muhammad.
- الأخلاق والآداب الإسلامية.|- L’éthique et les bonnes manières en islam.|- Islamic ethics and manners.
- القيم والمبادئ الإسلامية.|- Les valeurs et principes de l’islam.|- Islamic values and principles.
يمكن تقديم الدروس بالعربية أو الفرنسية أو الإنجليزية أو الدارجة، حسب احتياجات المتعلم.|Les cours peuvent être dispensés en arabe, en français, en anglais ou en darija marocaine selon les besoins de l’élève.|Lessons can be taught in Arabic, French, English or Moroccan Darija depending on the learner’s needs.""",
    "earth": """برنامج موجه للأطفال والبالغين ابتداءً من سن الرابعة، ويشمل:|Ce parcours accueille les enfants dès quatre ans et les adultes.|This program welcomes children aged four and up and adults.
- تعلم المفردات الأساسية.|- Acquérir le vocabulaire de base.|- Learn everyday vocabulary.
- الاستماع والنطق.|- Travailler l’écoute et la prononciation.|- Practice listening and pronunciation.
- المحادثة والتواصل.|- Converser et communiquer.|- Build conversation and communication skills.
- القراءة والكتابة.|- Lire et écrire.|- Read and write.
- تطوير المهارات حسب المستوى.|- Développer ses compétences à son niveau.|- Develop skills at an appropriate level.
تعتمد الأكاديمية حصصاً فردية مع أساتذة مؤهلين.|Les cours sont individuels et assurés par des enseignants qualifiés.|Qualified teachers deliver one-to-one lessons.""",
}


def populate(apps, schema_editor):
    db = schema_editor.connection.alias
    content = apps.get_model("school", "Content").objects.using(db)
    programs = apps.get_model("school", "Program").objects.using(db)
    for line in COPY.splitlines():
        key, ar, fr, en = line.split("|")
        content.get_or_create(key=key, defaults=dict(ar=ar, fr=fr, en=en))
    for line in PROGRAMS.splitlines():
        icon, ar, fr, en, *originals = line.split("|")
        translations = zip(*(row.split("|") for row in LESSONS[icon].splitlines()))
        for lang, old, lines in zip(("ar", "fr", "en"), originals, translations):
            field = "description_" + lang
            programs.filter(icon=icon, **{field: old}).update(
                **{field: "\n".join(lines)}
            )


class Migration(migrations.Migration):
    dependencies = [("school", "0007_hero")]
    operations = [migrations.RunPython(populate)]
