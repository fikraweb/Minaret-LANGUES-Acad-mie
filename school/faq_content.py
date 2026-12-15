"""Initial multilingual FAQ for migration 0006. Each entry has AR, FR and EN rows."""

HEADINGS = """أولاً: طريقة الدراسة|1. Déroulement des cours|1. How lessons work
ثانياً: البرامج التعليمية|2. Programmes éducatifs|2. Educational programs
ثالثاً: الأساتذة ولغات التواصل|3. Enseignants et langues de communication|3. Teachers and languages
رابعاً: التوقيت وتنظيم الحصص|4. Horaires et organisation|4. Scheduling lessons
خامساً: الأسعار والعروض|5. Tarifs et formules|5. Fees and plans
سادساً: الحصة التجريبية والتسجيل|6. Cours d’essai et inscription|6. Trial lesson and registration
سابعاً: الأداء وطرق الدفع|7. Moyens de paiement|7. Payment methods
ثامناً: الغياب والتعويض|8. Absences et rattrapages|8. Absences and make-up lessons
تاسعاً: المتابعة والتواصل مع الإدارة|9. Suivi et échanges avec l’administration|9. Progress and communication with the academy"""

INTRO = "مرحباً بكم في أكاديمية Minaret LANGUES، يسعدنا أن نجيب عن أبرز الأسئلة التي يطرحها أولياء الأمور حول برامجنا التعليمية وطريقة الدراسة والتسجيل.|Bienvenue à l’académie Minaret LANGUES. Retrouvez ici les réponses aux questions que les parents nous posent le plus souvent sur nos programmes, le déroulement des cours et les inscriptions.|Welcome to Minaret LANGUES. Here are answers to the questions parents often ask about our programs, how lessons work and how to register."

SLOGAN = "أطفال مغاربة، انفتاح على العالم.|Des enfants marocains, une ouverture sur le monde.|Moroccan children, open to the world."

QUESTIONS = [
    {
        "ar": "كيف تتم الدراسة في أكاديميتكم؟",
        "description_ar": "تتم الدراسة عن بُعد عبر تطبيق Google Meet، حيث يحصل كل تلميذ على رابط خاص بحصته "
        "التعليمية، سواء تعلق الأمر ببرنامج اللغة العربية أو اللغة الإنجليزية.\n"
        "\n"
        "نحرص على توفير بيئة تعليمية تفاعلية ومنظمة، تتيح للتلميذ التواصل المباشر مع "
        "الأستاذ والاستفادة من الدروس بكل سهولة.",
        "fr": "Comment se déroulent les cours à l’académie ?",
        "description_fr": "Les cours ont lieu à distance sur Google Meet. En arabe comme en anglais, chaque "
        "élève reçoit un lien personnel pour sa séance.\n"
        "\n"
        "Le cadre structuré et interactif permet à l’élève d’échanger directement avec son "
        "enseignant et de suivre le cours facilement.",
        "en": "How do lessons work at the academy?",
        "description_en": "Lessons take place online through Google Meet. Whether studying Arabic or "
        "English, each student receives a private link for their lesson.\n"
        "\n"
        "We provide a structured, interactive setting where students can talk directly "
        "with their teacher and follow the lesson easily.",
        "topic": 1,
        "position": 1,
    },
    {
        "ar": "هل الدراسة فردية أم ضمن مجموعات؟",
        "description_ar": "نوفر حصصاً تعليمية مباشرة، مع تخصيص رابط لكل تلميذ حسب حصته وتوقيته، مما يتيح له "
        "الاستفادة من الدرس والتفاعل مع الأستاذ.",
        "fr": "Les cours sont-ils individuels ou collectifs ?",
        "description_fr": "Les cours sont dispensés en direct. Chaque élève dispose de son propre lien pour "
        "le créneau qui lui est réservé et peut interagir avec son enseignant.",
        "en": "Are lessons individual or in groups?",
        "description_en": "Lessons are live. Each student receives a personal link for their scheduled "
        "session so they can participate and interact with their teacher.",
        "topic": 1,
        "position": 2,
    },
    {
        "ar": "كم تبلغ مدة الحصة التعليمية؟",
        "description_ar": "تبلغ مدة الحصة التعليمية 60 دقيقة، أي ساعة كاملة.",
        "fr": "Combien de temps dure un cours ?",
        "description_fr": "Une séance dure 60 minutes, soit une heure complète.",
        "en": "How long is a lesson?",
        "description_en": "A lesson lasts 60 minutes, one full hour.",
        "topic": 1,
        "position": 3,
    },
    {
        "ar": "هل يمكن تقسيم الساعة إلى حصتين؟",
        "description_ar": "نعم، نراعي الفئة العمرية والقدرة الاستيعابية لكل طفل. وبالنسبة للأطفال الصغار "
        "الذين يجدون صعوبة في التركيز لمدة ساعة كاملة، يمكن تقسيم الحصة إلى نصفين، مدة كل "
        "منهما 30 دقيقة، في يومين مختلفين.",
        "fr": "Peut-on répartir l’heure sur deux séances ?",
        "description_fr": "Oui. Nous tenons compte de l’âge et de la capacité de concentration de chaque "
        "enfant. Pour les plus jeunes qui ont du mal à rester attentifs une heure entière, "
        "nous pouvons proposer deux séances de 30 minutes sur deux jours différents.",
        "en": "Can the hour be split into two sessions?",
        "description_en": "Yes. We consider each child’s age and attention span. For younger children who "
        "find it hard to focus for an hour, we can arrange two 30-minute sessions on "
        "different days.",
        "topic": 1,
        "position": 4,
    },
    {
        "ar": "كيف تتم طريقة الشرح داخل الحصة؟",
        "description_ar": "يعتمد أساتذتنا على الشرح المباشر والتفاعلي باستخدام السبورة التعليمية، مع تقديم "
        "الأمثلة والتطبيقات والتمارين المناسبة لمستوى كل تلميذ.\n"
        "\n"
        "كما يحرص الأستاذ على إشراك الطفل في الدرس وتشجيعه على التفاعل وطرح الأسئلة.",
        "fr": "Comment les enseignants expliquent-ils les notions en cours ?",
        "description_fr": "Nos enseignants utilisent un tableau pour expliquer les notions en direct, avec "
        "des exemples, des mises en pratique et des exercices adaptés au niveau de "
        "l’élève.\n"
        "\n"
        "Ils invitent chaque enfant à participer, à échanger et à poser des questions.",
        "en": "How do teachers explain things during a lesson?",
        "description_en": "Teachers use a whiteboard to explain concepts live, with examples, practical "
        "activities and exercises suited to each student’s level.\n"
        "\n"
        "They encourage children to participate, interact and ask questions.",
        "topic": 1,
        "position": 5,
    },
    {
        "ar": "ما المواد التي تقدمها الأكاديمية؟",
        "description_ar": "توفر الأكاديمية البرامج التعليمية التالية:\n"
        "\n"
        "* اللغة العربية.\n"
        "* القرآن الكريم وحفظه.\n"
        "* التربية الإسلامية.\n"
        "* اللغة الإنجليزية.",
        "fr": "Quelles matières proposez-vous ?",
        "description_fr": "Nos programmes couvrent les matières suivantes.\n"
        "\n"
        "* Langue arabe.\n"
        "* Étude et mémorisation du Coran.\n"
        "* Éducation islamique.\n"
        "* Langue anglaise.",
        "en": "What subjects does the academy offer?",
        "description_en": "Our programs cover the following subjects.\n"
        "\n"
        "* Arabic.\n"
        "* Quran study and memorization.\n"
        "* Islamic education.\n"
        "* English.",
        "topic": 2,
        "position": 6,
    },
    {
        "ar": "ماذا يتضمن برنامج اللغة العربية؟",
        "description_ar": "يتضمن برنامج اللغة العربية مساراً تعليمياً يجمع بين تعلم اللغة العربية والقرآن "
        "الكريم والتربية الإسلامية.\n"
        "\n"
        "ويشمل تعلم الحروف والقراءة والكتابة والتعبير، إلى جانب حفظ القرآن الكريم والتعرف "
        "على المبادئ والقيم الإسلامية.",
        "fr": "Que comprend le programme d’arabe ?",
        "description_fr": "Le parcours complet associe l’apprentissage de l’arabe, l’étude du Coran et "
        "l’éducation islamique.\n"
        "\n"
        "Les élèves apprennent les lettres, la lecture, l’écriture et l’expression. Ils "
        "mémorisent aussi des passages du Coran et découvrent les principes et les valeurs "
        "de l’islam.",
        "en": "What does the Arabic program include?",
        "description_en": "The full program combines Arabic language learning, Quran study and Islamic "
        "education.\n"
        "\n"
        "Students learn the alphabet, reading, writing and self-expression alongside Quran "
        "memorization and an introduction to Islamic principles and values.",
        "topic": 2,
        "position": 7,
    },
    {
        "ar": "هل يمكن التسجيل في مادة واحدة فقط؟",
        "description_ar": "نعم، يمكن لولي الأمر اختيار البرنامج الذي يناسب احتياجات طفله، سواء كان:\n"
        "\n"
        "* اللغة العربية فقط.\n"
        "* القرآن الكريم والحفظ فقط.\n"
        "* التربية الإسلامية فقط.\n"
        "* برنامج اللغة العربية المتكامل.\n"
        "\n"
        "وتُعتمد التعريفة نفسها الخاصة ببرنامج اللغة العربية، حتى عند اختيار مادة واحدة من "
        "مكوناته.",
        "fr": "Peut-on choisir une seule matière ?",
        "description_fr": "Oui. Vous pouvez choisir le parcours adapté à votre enfant.\n"
        "\n"
        "* Arabe seul.\n"
        "* Coran et mémorisation uniquement.\n"
        "* Éducation islamique seule.\n"
        "* Programme complet d’arabe.\n"
        "\n"
        "Le tarif du programme d’arabe reste le même si vous choisissez une seule de ses "
        "composantes.",
        "en": "Can my child take just one subject?",
        "description_en": "Yes. Choose the option that suits your child.\n"
        "\n"
        "* Arabic only.\n"
        "* Quran study and memorization only.\n"
        "* Islamic education only.\n"
        "* The complete Arabic program.\n"
        "\n"
        "The same Arabic program fee applies even if you select just one component.",
        "topic": 2,
        "position": 8,
    },
    {
        "ar": "هل يوجد برنامج دراسي موحد لجميع التلاميذ؟",
        "description_ar": "لا نعتمد برنامجاً موحداً لجميع التلاميذ، بل نحرص على تحديد المستوى التعليمي لكل "
        "طفل، ثم يختار الأستاذ الطريقة والاستراتيجية المناسبة وفقاً لعمره ومستواه وقدرته "
        "على الاستيعاب وسرعة تعلمه.",
        "fr": "Tous les élèves suivent-ils le même programme ?",
        "description_fr": "Non. Nous évaluons le niveau de chaque enfant. L’enseignant adapte ensuite sa "
        "méthode à son âge, à ses acquis, à sa compréhension et à son rythme "
        "d’apprentissage.",
        "en": "Does everyone follow the same curriculum?",
        "description_en": "No. We assess each child’s level first. The teacher then chooses an approach "
        "based on the child’s age, current skills, understanding and pace of learning.",
        "topic": 2,
        "position": 9,
    },
    {
        "ar": "ما الفئات العمرية التي تستقبلها الأكاديمية؟",
        "description_ar": "نستقبل الأطفال ابتداءً من عمر أربع سنوات، كما نوفر برامج تناسب مختلف الأعمار "
        "والمستويات التعليمية.",
        "fr": "À partir de quel âge peut-on s’inscrire ?",
        "description_fr": "Nous accueillons les enfants dès quatre ans et proposons des programmes adaptés à "
        "différents âges et niveaux.",
        "en": "What age groups do you welcome?",
        "description_en": "We welcome children from age four and offer programs for a range of ages and "
        "learning levels.",
        "topic": 2,
        "position": 10,
    },
    {
        "ar": "هل تتوفر الأكاديمية على أساتذة مؤهلين للتدريس؟",
        "description_ar": "نعم، يتوفر فريقنا على أساتذة وأستاذات في مختلف المواد التي نقدمها، ويحرصون على "
        "تقديم الدروس بأساليب تعليمية مناسبة لكل فئة عمرية ومستوى دراسي.",
        "fr": "Les enseignants sont-ils qualifiés ?",
        "description_fr": "Oui. Notre équipe réunit des enseignants qualifiés dans toutes les matières "
        "proposées. Ils adaptent leurs méthodes à l’âge et au niveau des élèves.",
        "en": "Are the academy’s teachers qualified?",
        "description_en": "Yes. Our team includes qualified teachers in every subject we offer. They adapt "
        "their teaching to each age group and level.",
        "topic": 3,
        "position": 11,
    },
    {
        "ar": "هل يتوفر لديكم أساتذة وأستاذات؟",
        "description_ar": "نعم، يتوفر لدينا أساتذة رجال وأستاذات، ويمكن تنسيق ذلك وفق احتياجات الأسرة ومدى "
        "توفر الأستاذ المناسب.",
        "fr": "Peut-on demander un enseignant ou une enseignante ?",
        "description_fr": "Oui. Notre équipe compte des hommes et des femmes. Nous tenons compte de vos "
        "préférences selon les besoins de votre famille et les disponibilités.",
        "en": "Do you have both male and female teachers?",
        "description_en": "Yes. We have both male and female teachers and can accommodate family preferences "
        "depending on the availability of a suitable teacher.",
        "topic": 3,
        "position": 12,
    },
    {
        "ar": "ما لغات التواصل التي يمكن اعتمادها أثناء التدريس؟",
        "description_ar": "نراعي اختلاف اللغات التي يتحدث بها الأطفال وأسرهم، ولذلك نوفر أساتذة يتواصلون "
        "بعدة لغات، من بينها:\n"
        "\n"
        "* اللغة العربية والدارجة المغربية.\n"
        "* اللغة الفرنسية.\n"
        "* اللغة الإنجليزية.\n"
        "* اللغة الإسبانية حسب توفر الأستاذ المناسب.\n"
        "\n"
        "وذلك لتسهيل التواصل ومساعدة الطفل على فهم الدروس.",
        "fr": "Dans quelles langues peut-on communiquer en cours ?",
        "description_fr": "Nos enseignants tiennent compte des langues parlées à la maison et peuvent "
        "communiquer dans plusieurs langues.\n"
        "\n"
        "* Arabe et darija marocaine.\n"
        "* Français.\n"
        "* Anglais.\n"
        "* Espagnol, selon les disponibilités.\n"
        "\n"
        "L’objectif est de faciliter les échanges et d’aider votre enfant à comprendre le "
        "cours.",
        "en": "Which languages can teachers use during lessons?",
        "description_en": "We consider the languages spoken by children and their families. Our teachers can "
        "communicate in several languages.\n"
        "\n"
        "* Arabic and Moroccan Darija.\n"
        "* French.\n"
        "* English.\n"
        "* Spanish, subject to teacher availability.\n"
        "\n"
        "This helps children communicate easily and understand the lesson.",
        "topic": 3,
        "position": 13,
    },
    {
        "ar": "هل يمكن تغيير الأستاذ إذا لم يتناسب مع الطفل؟",
        "description_ar": "نعم، بالطبع. نحرص على توفير تجربة تعليمية مريحة ومناسبة لكل طفل، وفي حال شعر ولي "
        "الأمر بأن الأستاذ لا يتناسب مع احتياجات طفله أو طريقة تعلمه، يمكنه التواصل مع "
        "الإدارة لطلب تغييره، وسنعمل على توفير أستاذ آخر مناسب حسب الإمكانيات المتاحة.",
        "fr": "Peut-on changer d’enseignant si le courant ne passe pas ?",
        "description_fr": "Oui. Nous souhaitons que chaque enfant se sente à l’aise. Si la méthode ne "
        "correspond pas à ses besoins ou à sa façon d’apprendre, contactez "
        "l’administration. Nous chercherons un autre enseignant selon les disponibilités.",
        "en": "Can we change teachers if the match does not suit our child?",
        "description_en": "Yes. We want every child to feel comfortable. If the teacher’s approach does not "
        "suit your child’s needs or learning style, contact the administration. We will "
        "look for a better match, subject to availability.",
        "topic": 3,
        "position": 14,
    },
    {
        "ar": "من يختار توقيت الحصص؟",
        "description_ar": "يختار ولي الأمر الأيام والتوقيتات المناسبة لطفله، بالتنسيق مع إدارة الأكاديمية، "
        "حتى نتمكن من توفير الأستاذ المناسب والوقت الملائم.",
        "fr": "Qui choisit les horaires ?",
        "description_fr": "Vous indiquez les jours et les heures qui conviennent à votre enfant. "
        "L’administration coordonne ensuite le choix du créneau et de l’enseignant avec "
        "vous.",
        "en": "Who chooses lesson times?",
        "description_en": "Parents choose days and times that work for their child in coordination with the "
        "academy so we can find a suitable teacher and time slot.",
        "topic": 4,
        "position": 15,
    },
    {
        "ar": "هل يمكن اختيار عدد ساعات الدراسة أسبوعياً؟",
        "description_ar": "نعم، نوفر مرونة في عدد ساعات الدراسة، ابتداءً من ساعة واحدة أسبوعياً، ويمكن لولي "
        "الأمر اختيار عدد الساعات التي تناسب طفله، مثل:\n"
        "\n"
        "* ساعة واحدة أسبوعياً.\n"
        "* ساعتان أسبوعياً.\n"
        "* ثلاث ساعات أسبوعياً.\n"
        "* أربع ساعات أسبوعياً.\n"
        "* خمس ساعات أسبوعياً.\n"
        "* أو حصص يومية حسب الاتفاق والتوفر.",
        "fr": "Peut-on choisir le nombre d’heures par semaine ?",
        "description_fr": "Oui. À partir d’une heure par semaine, choisissez le rythme adapté à votre "
        "enfant.\n"
        "\n"
        "* Une heure par semaine.\n"
        "* Deux heures par semaine.\n"
        "* Trois heures par semaine.\n"
        "* Quatre heures par semaine.\n"
        "* Cinq heures par semaine.\n"
        "* Des cours quotidiens, sur accord et selon les disponibilités.",
        "en": "Can we choose the number of hours per week?",
        "description_en": "Yes. Starting at one hour a week, you can choose a schedule that fits your "
        "child.\n"
        "\n"
        "* One hour a week.\n"
        "* Two hours a week.\n"
        "* Three hours a week.\n"
        "* Four hours a week.\n"
        "* Five hours a week.\n"
        "* Daily lessons by agreement and subject to availability.",
        "topic": 4,
        "position": 16,
    },
    {
        "ar": "نحن نقيم في بلد آخر، هل يمكنكم مراعاة فارق التوقيت؟",
        "description_ar": "بالتأكيد! نتعامل مع أسر من بلدان مختلفة، ونراعي فروق التوقيت بين المغرب وباقي "
        "الدول.\n"
        "\n"
        "نعمل على التنسيق مع كل أسرة لإيجاد التوقيت الأنسب لها ولأبنائها.",
        "fr": "Nous vivons à l’étranger. Tenez-vous compte du décalage horaire ?",
        "description_fr": "Bien sûr. Nous travaillons avec des familles de nombreux pays et tenons compte du "
        "décalage horaire avec le Maroc.\n"
        "\n"
        "Nous cherchons avec chaque famille le créneau qui lui convient le mieux.",
        "en": "We live abroad. Can you accommodate our time zone?",
        "description_en": "Of course. We work with families in many countries and account for time "
        "differences with Morocco.\n"
        "\n"
        "We coordinate with each family to find the best time for them and their children.",
        "topic": 4,
        "position": 17,
    },
    {
        "ar": "هل تقدمون الدروس خلال عطلة نهاية الأسبوع؟",
        "description_ar": "نعم، نوفر حصصاً خلال أيام الأسبوع، وكذلك يومي السبت والأحد، حسب المواعيد المتاحة.",
        "fr": "Proposez-vous des cours le week-end ?",
        "description_fr": "Oui. Les cours sont proposés en semaine ainsi que le samedi et le dimanche, selon "
        "les disponibilités.",
        "en": "Do you teach on weekends?",
        "description_en": "Yes. We offer weekday lessons as well as Saturday and Sunday sessions, subject to "
        "availability.",
        "topic": 4,
        "position": 18,
    },
    {
        "ar": "هل تستمر الدراسة خلال العطل المدرسية؟",
        "description_ar": "نعم، تستمر خدماتنا التعليمية على مدار السنة، بما في ذلك العطل المدرسية، مع "
        "إمكانية تنسيق المواعيد بما يناسب الأسر.",
        "fr": "Les cours continuent-ils pendant les vacances scolaires ?",
        "description_fr": "Oui. Les cours se poursuivent toute l’année, vacances scolaires comprises. Nous "
        "pouvons adapter les horaires avec les familles.",
        "en": "Do lessons continue during school holidays?",
        "description_en": "Yes. Lessons run year-round, including school holidays. We can adjust times in "
        "consultation with families.",
        "topic": 4,
        "position": 19,
    },
    {
        "ar": "هل يمكن تغيير عدد الساعات بعد التسجيل؟",
        "description_ar": "نعم، بالطبع. تتميز الأكاديمية بالمرونة في تنظيم الحصص، ويمكن لولي الأمر طلب زيادة "
        "عدد الساعات أو تقليصها بعد التسجيل، وذلك بالتنسيق مع الإدارة ووفقاً للمواعيد "
        "المتاحة.",
        "fr": "Peut-on modifier le nombre d’heures après l’inscription ?",
        "description_fr": "Oui. Vous pouvez demander à l’administration d’augmenter ou de réduire le nombre "
        "d’heures après l’inscription, selon les créneaux disponibles.",
        "en": "Can we change the number of hours after registration?",
        "description_en": "Yes. Parents can ask the administration to increase or decrease weekly hours "
        "after registration, subject to availability.",
        "topic": 4,
        "position": 20,
    },
    {
        "ar": "ما أسعار الحصص التعليمية؟",
        "description_ar": "تختلف الأسعار حسب البرنامج التعليمي المختار وعدد الساعات الأسبوعية.\n"
        "\n"
        "كما تختلف تعريفة برنامج اللغة العربية عن تعريفة برنامج اللغة الإنجليزية.\n"
        "\n"
        "نحرص على تقديم أسعار مناسبة وعروض متنوعة تراعي احتياجات الأسر وعدد الحصص التي "
        "ترغب في الاستفادة منها.",
        "fr": "Combien coûtent les cours ?",
        "description_fr": "Les tarifs dépendent du programme et du nombre d’heures par semaine.\n"
        "\n"
        "Les cours d’arabe et d’anglais ont des tarifs distincts.\n"
        "\n"
        "Nos différentes formules tiennent compte du budget des familles et du nombre de "
        "séances souhaité.",
        "en": "How much do lessons cost?",
        "description_en": "Fees depend on the program and weekly hours.\n"
        "\n"
        "Arabic and English programs have different rates.\n"
        "\n"
        "We aim to offer affordable options that suit each family’s needs and preferred "
        "number of lessons.",
        "topic": 5,
        "position": 21,
    },
    {
        "ar": "هل تقدمون عروضاً خاصة؟",
        "description_ar": "نعم، نوفر مجموعة من العروض التعليمية التي يمكن لولي الأمر الاختيار من بينها، "
        "ومنها:\n"
        "\n"
        "* عروض شهرية.\n"
        "* عروض لمدة أربعة أشهر.\n"
        "* عروض لمدة خمسة أشهر.\n"
        "* عروض لمدة ستة أشهر.\n"
        "* عروض سنوية.\n"
        "\n"
        "وتختلف قيمة العرض حسب البرنامج وعدد الساعات الأسبوعية.\n"
        "\n"
        "يمكنكم التواصل مع الإدارة للحصول على تفاصيل الأسعار والعروض المتاحة.",
        "fr": "Proposez-vous des formules spéciales ?",
        "description_fr": "Oui. Les familles peuvent choisir parmi plusieurs durées.\n"
        "\n"
        "* Un mois.\n"
        "* Quatre mois.\n"
        "* Cinq mois.\n"
        "* Six mois.\n"
        "* Un an.\n"
        "\n"
        "Le tarif dépend du programme et du nombre d’heures par semaine.\n"
        "\n"
        "Contactez l’administration pour connaître les tarifs et les formules disponibles.",
        "en": "Do you offer special plans?",
        "description_en": "Yes. Families can choose from several options.\n"
        "\n"
        "* Monthly plans.\n"
        "* Four-month plans.\n"
        "* Five-month plans.\n"
        "* Six-month plans.\n"
        "* Annual plans.\n"
        "\n"
        "Fees vary by program and weekly hours.\n"
        "\n"
        "Contact the administration for details of current fees and plans.",
        "topic": 5,
        "position": 22,
    },
    {
        "ar": "هل يمكن تسجيل أكثر من طفل من الأسرة نفسها؟",
        "description_ar": "نعم، بكل سرور! يمكننا تسجيل أكثر من طفل من الأسرة نفسها، ونحرص على مراعاة "
        "احتياجات كل طفل من حيث البرنامج التعليمي والتوقيت وعدد الساعات.\n"
        "\n"
        "كما يمكنكم التواصل مع الإدارة للاستفسار عن العروض المناسبة للعائلات التي ترغب في "
        "تسجيل أكثر من طفل.",
        "fr": "Peut-on inscrire plusieurs enfants de la même famille ?",
        "description_fr": "Oui, avec plaisir ! Nous adaptons le programme, les horaires et le nombre "
        "d’heures à chaque enfant.\n"
        "\n"
        "L’administration peut vous renseigner sur les formules pour les familles "
        "inscrivant plusieurs enfants.",
        "en": "Can I register more than one child from my family?",
        "description_en": "Absolutely! We consider each child’s program, schedule and weekly hours "
        "individually.\n"
        "\n"
        "Contact the administration about plans for families enrolling more than one "
        "child.",
        "topic": 5,
        "position": 23,
    },
    {
        "ar": "هل توفر الأكاديمية حصة تجريبية؟",
        "description_ar": "نعم، نقدم حصة تجريبية مجانية بنسبة 100%، حتى يتمكن الطفل من التعرف على طريقة "
        "التدريس والتفاعل مع الأستاذ.\n"
        "\n"
        "بعد الحصة، يقدم الأستاذ تقييماً أولياً لمستوى التلميذ، كما يمكن لولي الأمر مشاركة "
        "ملاحظاته حول التجربة، وبعد ذلك يمكن إتمام التسجيل.",
        "fr": "Proposez-vous un cours d’essai ?",
        "description_fr": "Oui. Le cours d’essai est entièrement gratuit. Votre enfant découvre la méthode "
        "pédagogique et échange avec l’enseignant.\n"
        "\n"
        "Après la séance, l’enseignant donne une première appréciation du niveau de "
        "l’élève. Vous pouvez partager vos impressions avant de finaliser l’inscription.",
        "en": "Does the academy offer a trial lesson?",
        "description_en": "Yes. We offer a completely free trial so your child can experience the teaching "
        "approach and interact with the teacher.\n"
        "\n"
        "After the lesson, the teacher provides an initial assessment. Parents can share "
        "their feedback before completing enrollment.",
        "topic": 6,
        "position": 24,
    },
    {
        "ar": "كيف يمكن تسجيل طفلي في الأكاديمية؟",
        "description_ar": "يمكنكم التواصل مع إدارة الأكاديمية، وتحديد البرنامج الذي ترغبون في تسجيل طفلكم "
        "فيه، ثم اختيار عدد الساعات والتوقيت المناسب.\n"
        "\n"
        "تتولى الإدارة توجيهكم خلال جميع مراحل التسجيل والتنسيق مع الأستاذ المناسب.",
        "fr": "Comment inscrire mon enfant ?",
        "description_fr": "Contactez l’administration, indiquez le programme souhaité et choisissez le "
        "nombre d’heures et les créneaux qui vous conviennent.\n"
        "\n"
        "L’équipe vous accompagne à chaque étape et se coordonne avec l’enseignant adapté "
        "à votre enfant.",
        "en": "How do I enroll my child?",
        "description_en": "Contact the academy to select a program, weekly hours and suitable lesson times.\n"
        "\n"
        "The administration will guide you through registration and coordinate with a "
        "suitable teacher.",
        "topic": 6,
        "position": 25,
    },
    {
        "ar": "ما طرق الدفع المعتمدة لديكم؟",
        "description_ar": "نوفر عدة وسائل للأداء لتسهيل عملية التسجيل على الأسر، من بينها:\n"
        "\n"
        "* Wafacash.\n"
        "* Cash Plus.\n"
        "* Ria.\n"
        "* التحويل البنكي.\n"
        "* TapTap Send.\n"
        "\n"
        "كما يمكنكم التواصل مع الإدارة لاختيار طريقة الأداء الأنسب والأكثر ملاءمة لكم.",
        "fr": "Quels moyens de paiement acceptez-vous ?",
        "description_fr": "Pour faciliter l’inscription des familles, nous proposons plusieurs moyens de "
        "paiement.\n"
        "\n"
        "* Wafacash.\n"
        "* Cash Plus.\n"
        "* Ria.\n"
        "* Virement bancaire.\n"
        "* TapTap Send.\n"
        "\n"
        "Contactez l’administration pour choisir la solution qui vous convient le mieux.",
        "en": "Which payment methods do you accept?",
        "description_en": "Families can choose from several payment methods.\n"
        "\n"
        "* Wafacash.\n"
        "* Cash Plus.\n"
        "* Ria.\n"
        "* Bank transfer.\n"
        "* TapTap Send.\n"
        "\n"
        "Contact the administration to choose the most convenient option for you.",
        "topic": 7,
        "position": 26,
    },
    {
        "ar": "ماذا يحدث إذا تغيب التلميذ عن الحصة؟",
        "description_ar": "نحرص على احترام حق كل تلميذ في الاستفادة من حصصه التعليمية. وفي حالة غيابه، يتم "
        "التنسيق مع الأسرة والأستاذ لتنظيم حصة تعويضية عن الحصة الفائتة.",
        "fr": "Que se passe-t-il si mon enfant manque un cours ?",
        "description_fr": "Nous tenons à ce que chaque élève bénéficie de toutes ses séances. En cas "
        "d’absence, nous organisons un cours de rattrapage avec la famille et "
        "l’enseignant.",
        "en": "What happens if my child misses a lesson?",
        "description_en": "We want each student to benefit from all their lessons. If a student is absent, "
        "we coordinate with the family and teacher to arrange a make-up lesson.",
        "topic": 8,
        "position": 27,
    },
    {
        "ar": "هل يتم تعويض الحصص في حالة غياب الأستاذ؟",
        "description_ar": "نعم، في حالة تعذر حضور الأستاذ بسبب ظرف طارئ، مثل المرض أو الظروف العائلية، يتم "
        "التنسيق مع ولي الأمر لتحديد موعد بديل وتعويض الحصة.",
        "fr": "Le cours est-il rattrapé si l’enseignant est absent ?",
        "description_fr": "Oui. En cas d’imprévu, comme une maladie ou une urgence familiale, nous convenons "
        "avec vous d’un nouveau créneau pour remplacer la séance.",
        "en": "Is a lesson made up if the teacher is absent?",
        "description_en": "Yes. If a teacher cannot attend because of illness, a family emergency or another "
        "unexpected event, we arrange a replacement session with the parent.",
        "topic": 8,
        "position": 28,
    },
    {
        "ar": "كيف يتم تنظيم الحصص التعويضية؟",
        "description_ar": "تعتمد الأكاديمية نظام الحصص التعويضية، حيث يتم تسجيل الحصص الفائتة والتنسيق بشأن "
        "تعويضها بين الإدارة والأستاذ وولي الأمر، وفق جدول زمني مناسب.",
        "fr": "Comment organisez-vous les rattrapages ?",
        "description_fr": "L’académie enregistre les séances manquées. L’administration, l’enseignant et la "
        "famille conviennent ensuite d’un horaire adapté pour les rattraper.",
        "en": "How are make-up lessons organized?",
        "description_en": "The academy records missed lessons. The administration, teacher and parent then "
        "agree on a suitable time to make them up.",
        "topic": 8,
        "position": 29,
    },
    {
        "ar": "هل يمكن لولي الأمر التواصل مباشرة مع الأستاذ؟",
        "description_ar": "تعتمد الأكاديمية نظام تواصل منظم عبر الإدارة، حيث تكون الإدارة حلقة الوصل "
        "الأساسية بين الأسرة والأستاذ، وذلك لضمان جودة المتابعة والحفاظ على المهنية في "
        "تنظيم العملية التعليمية.",
        "fr": "Puis-je contacter directement l’enseignant ?",
        "description_fr": "Les échanges passent par l’administration, qui assure le lien entre la famille et "
        "l’enseignant. Ce fonctionnement garantit un suivi de qualité dans un cadre "
        "professionnel.",
        "en": "Can parents contact the teacher directly?",
        "description_en": "Communication goes through the administration, which serves as the main point of "
        "contact between families and teachers. This helps us provide consistent follow-up "
        "and maintain professional communication.",
        "topic": 9,
        "position": 30,
    },
    {
        "ar": "هل تقدمون تمارين وواجبات منزلية؟",
        "description_ar": "نعم، وبشكل منتظم. يحرص الأستاذ على تقديم واجبات منزلية وتمارين تطبيقية مناسبة "
        "لمستوى التلميذ بعد الحصص التعليمية، بهدف ترسيخ المكتسبات ومساعدته على مواصلة "
        "التعلم خارج وقت الحصة.\n"
        "\n"
        "وتتولى الإدارة تنظيم وإرسال التمارين إلى أولياء الأمور ومتابعة سير العملية "
        "التعليمية.",
        "fr": "Donnez-vous des exercices et des devoirs ?",
        "description_fr": "Oui, régulièrement. Après les cours, l’enseignant propose des devoirs et des "
        "exercices adaptés au niveau de l’élève pour consolider ses acquis et prolonger "
        "son apprentissage.\n"
        "\n"
        "L’administration organise les envois aux parents et assure le suivi pédagogique.",
        "en": "Do you assign exercises and homework?",
        "description_en": "Yes, regularly. After lessons, teachers assign homework and practice exercises "
        "matched to each student’s level to reinforce learning and encourage practice "
        "outside class.\n"
        "\n"
        "The administration organizes the exercises, sends them to parents and follows up "
        "on learning.",
        "topic": 9,
        "position": 31,
    },
    {
        "ar": "هل توجد متابعة لمستوى التلميذ؟",
        "description_ar": "نعم، تحرص الأكاديمية على متابعة تقدم كل تلميذ بالتنسيق بين الأستاذ والإدارة "
        "والأسرة.\n"
        "\n"
        "كما نشجع أولياء الأمور على التواصل مع الإدارة لمشاركة ملاحظاتهم وطرح استفساراتهم "
        "حول مستوى أبنائهم وتقدمهم الدراسي.",
        "fr": "Suivez-vous les progrès de chaque élève ?",
        "description_fr": "Oui. L’enseignant, l’administration et la famille suivent ensemble les progrès de "
        "chaque élève.\n"
        "\n"
        "Nous invitons les parents à transmettre leurs observations à l’administration et "
        "à poser leurs questions sur le niveau et la progression de leur enfant.",
        "en": "Do you monitor each student’s progress?",
        "description_en": "Yes. Teachers, the administration and families work together to track each "
        "student’s progress.\n"
        "\n"
        "We encourage parents to contact the administration with observations or questions "
        "about their child’s level and development.",
        "topic": 9,
        "position": 32,
    },
    {
        "ar": "كيف يمكنني التواصل مع إدارة الأكاديمية عند وجود استفسار؟",
        "description_ar": "إدارة الأكاديمية رهن إشارتكم للإجابة عن استفساراتكم ومساعدتكم في كل ما يتعلق "
        "بالتسجيل والبرامج التعليمية والتوقيتات والأسعار والمتابعة.\n"
        "\n"
        "نسعد دائماً بالتواصل معكم ومرافقتكم في رحلة أبنائكم التعليمية.",
        "fr": "Comment joindre l’administration si j’ai une question ?",
        "description_fr": "Notre équipe est à votre disposition pour toute question sur les inscriptions, "
        "les programmes, les horaires, les tarifs et le suivi pédagogique.\n"
        "\n"
        "Nous sommes toujours heureux d’échanger avec vous et d’accompagner vos enfants "
        "dans leur apprentissage.",
        "en": "How can I reach the administration with a question?",
        "description_en": "The academy’s administration is available to help with registration, programs, "
        "scheduling, fees and progress updates.\n"
        "\n"
        "We are always happy to hear from you and support your children throughout their "
        "learning journey.",
        "topic": 9,
        "position": 33,
    },
]
