import React, { useLayoutEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { PhoneField, type PhoneState } from "./phone-field";
import { internationalRegion, isPhoneRegion, normalizeWhatsApp } from "./phone";

type Place = { id: string; city: string; minutes: number };
type Program = {
  id: number;
  name: string;
  age: number;
  levels: { name: string; id: number }[];
};
type Choice = { id: number; level: string; experience: string; goals: string };
const {
  lang,
  text: t,
  programs,
  countries,
  communication,
}: {
  communication: Record<string, string>;
  countries: Record<string, { label: string; zones: Place[] }>;
  lang: string;
  text: Record<string, string>;
  programs: Program[];
} = JSON.parse(document.getElementById("data")!.textContent!);
const tr = (ar: string, fr: string, en: string) => ({ ar, fr, en })[lang]!;
const steps = tr(
  "ولي الأمر|الأطفال|البرامج|المواعيد|المراجعة",
  "Responsable|Enfants|Programmes|Disponibilités|Vérification",
  "Parent|Children|Programs|Availability|Review",
).split("|");
const days = tr(
  "الاثنين الثلاثاء الأربعاء الخميس الجمعة السبت الأحد",
  "Lundi Mardi Mercredi Jeudi Vendredi Samedi Dimanche",
  "Monday Tuesday Wednesday Thursday Friday Saturday Sunday",
).split(" ");
const zone = tr("المنطقة الزمنية", "Fuseau horaire", "Time zone");
const childLabel = tr("الطفل", "Enfant", "Child");
const add = tr("إضافة طفل", "Ajouter un enfant", "Add child");
const remove = tr("حذف", "Retirer", "Remove");
const notes = tr("ملاحظات", "Remarques", "Notes");
const gender = tr("الجنس (اختياري)", "Genre (facultatif)", "Gender (optional)");
const birth = tr("تاريخ الميلاد", "Date de naissance", "Date of birth");
const language = tr(
  "لغة التواصل مع الأستاذ",
  "Langue de communication avec l’enseignant",
  "Language for communicating with the teacher",
);
const experience = tr(
  "الخبرة السابقة",
  "Expérience préalable",
  "Previous experience",
);
const goals = tr("أهداف التعلم", "Objectifs", "Learning goals");
const consent = tr(
  "أوافق على معالجة البيانات وأؤكد أنني مخوّل بالتسجيل وفق",
  "Je consens au traitement des données et confirme être habilité à inscrire les élèves conformément à la",
  "I consent to data processing and confirm I am authorized to register these students under the",
);
const deviceZone = Intl.DateTimeFormat().resolvedOptions().timeZone;
const allowedPhoneRegions = new Set(Object.keys(countries));
const countryOptions = Object.entries(countries).sort(([, a], [, b]) =>
  a.label.localeCompare(b.label, lang),
);
const pad = (n: number) => String(n).padStart(2, "0");
function gmt(minutes: number) {
  const abs = Math.abs(minutes);
  return (
    "GMT" +
    (minutes < 0 ? "-" : "+") +
    pad(Math.floor(abs / 60)) +
    ":" +
    pad(abs % 60)
  );
}
function chooseZone(code: string) {
  const zones = countries[code]?.zones ?? [];
  return (
    (
      zones.find((z) => z.id === deviceZone) ??
      zones.find((z) => {
        try {
          return (
            new Intl.DateTimeFormat("en", { timeZone: z.id }).resolvedOptions()
              .timeZone === deviceZone
          );
        } catch {
          return false;
        }
      }) ??
      zones[0]
    )?.id ?? ""
  );
}
function LocalClock({ location }: { location: Place }) {
  const [now, tick] = useState(Date.now);
  React.useEffect(() => {
    const timer = window.setInterval(() => tick(Date.now()), 10000);
    return () => window.clearInterval(timer);
  }, []);
  const local = new Date(now + location.minutes * 60000);
  return (
    <div className="local-clock">
      <i aria-hidden="true" />
      <div>
        {tr("الوقت المحلي الآن", "Heure locale", "Local time")}
        <strong dir="ltr">
          {pad(local.getUTCHours())}:{pad(local.getUTCMinutes())} ·{" "}
          {gmt(location.minutes)}
        </strong>
      </div>
    </div>
  );
}
const choice = (id: number): Choice => ({
  id,
  level: "",
  experience: "",
  goals: "",
});
const student = () => ({
  name: "",
  birth: "",
  gender: "",
  language: "",
  information: "",
  courses: programs
    .filter(
      (p) =>
        p.id === Number(new URLSearchParams(location.search).get("program")),
    )
    .map((p) => choice(p.id)),
});
const init = () => ({
  name: "",
  email: "",
  whatsapp: "",
  country: "",
  timezone: "",
  children: [student()],
  hours: [] as number[],
  days: [] as number[],
  notes: "",
  consent: false,
  token:
    crypto.randomUUID?.() ??
    Array.from(crypto.getRandomValues(new Uint8Array(16)), (x) =>
      x.toString(16).padStart(2, "0"),
    ).join(""),
});
const labels = {
  name: t.name,
  email: t.email,
  country: tr("بلد الإقامة", "Pays de résidence", "Country of residence"),
  timezone: zone,
};
const hour = (h: number) => String(h).padStart(2, "0") + ":00";
function ReviewList({ rows }: { rows: [string, React.ReactNode][] }) {
  return (
    <dl>
      {rows.map(([key, value]) =>
        value ? (
          <div key={key}>
            <dt>{key}</dt>
            <dd>{typeof value === "string" ? <bdi>{value}</bdi> : value}</dd>
          </div>
        ) : null,
      )}
    </dl>
  );
}
function App() {
  const [data, set] = useState(init),
    [step, go] = useState(0),
    [error, warn] = useState(""),
    [loading, busy] = useState(false),
    [ref, done] = useState("");
  const [phone, setPhone] = useState<PhoneState>({ region: "", raw: "", manual: false });
  const heading = useRef<HTMLHeadingElement>(null);
  const moved = useRef(false);
  const form = useRef<HTMLFormElement>(null);
  const added = useRef(false);
  const problem = useRef<HTMLElement | null>(null);
  useLayoutEffect(() => {
    const target = problem.current;
    if (!target || !error) return;
    target.setAttribute("aria-invalid", "true");
    const described = target.getAttribute("aria-describedby");
    target.setAttribute("aria-describedby", [described, "form-error"].filter(Boolean).join(" "));
    const hint = document.createElement("span");
    hint.className = "field-warning";
    hint.textContent = error;
    hint.setAttribute("aria-hidden", "true");
    const phoneGroup = target.closest(".whatsapp-field");
    if (phoneGroup) phoneGroup.append(hint);
    else target.closest("label")?.after(hint);
    return () => {
      target.removeAttribute("aria-invalid");
      if (described) target.setAttribute("aria-describedby", described);
      else target.removeAttribute("aria-describedby");
      hint.remove();
      problem.current = null;
    };
  }, [error]);
  useLayoutEffect(() => {
    if (!added.current) return;
    added.current = false;
    const first = form.current?.querySelector<HTMLInputElement>("fieldset:last-of-type input");
    first?.focus({ preventScroll: true });
    first?.scrollIntoView({ block: "center" });
  }, [data.children.length]);
  useLayoutEffect(() => {
    if (!moved.current || !heading.current) return;
    moved.current = false;
    heading.current.focus({ preventScroll: true });
    heading.current.scrollIntoView({ block: "start" });
  }, [step, ref]);

  const country = countries[data.country];
  const location = country?.zones.find((z) => z.id === data.timezone);
  function residence(schedule = false) {
    return (
      <div className="residence">
        {schedule ? (
          <strong>{country.label}</strong>
        ) : (
          <label>
            {labels.country}
            <select
              name="country"
              autoComplete="country"
              required
              value={data.country}
              onChange={(e) => {
                data.country = e.target.value;
                data.timezone = chooseZone(data.country);
                const residenceCode = data.country;
                setPhone((p) => !p.manual && (!p.raw.trim() || !p.region) && isPhoneRegion(residenceCode)
                  ? { ...p, region: residenceCode } : p);
                update();
              }}
            >
              <option value="">
                {tr("اختر بلد الإقامة", "Choisir un pays", "Select a country")}
              </option>
              {countryOptions.map(([code, c]) => (
                <option key={code} value={code}>
                  {c.label}
                </option>
              ))}
            </select>
          </label>
        )}
        {location && <LocalClock location={location} />}
        {country?.zones.length > 1 && (
          <label>
            {tr(
              "تأكّد من توقيت منطقتك",
              "Vérifiez votre fuseau horaire",
              "Check your local time zone",
            )}
            <select
              name="timezone"
              required
              value={data.timezone}
              onChange={(e) => {
                data.timezone = e.target.value;
                update();
              }}
            >
              {country.zones.map((z) => (
                <option key={z.id} value={z.id}>
                  {z.city} · {"\u2066" + gmt(z.minutes) + "\u2069"}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
    );
  }
  function update() {
    set({ ...data });
    warn("");
  }
  function move(s: number) {
    moved.current = true;
    go(s);
    warn("");
  }
  function reviewHeading(index: number, title = steps[index]) {
    return (
      <div className="review-heading">
        <h3>{title}</h3>
        <button type="button" disabled={loading} onClick={() => move(index)}>
          {tr("تعديل", "Modifier", "Edit")}
        </button>
      </div>
    );
  }
  function field<T extends object>(
    obj: T,
    k: keyof T,
    label: React.ReactNode,
    type = "text",
    options?: string[],
  ) {
    const props = {
      value: String(obj[k]),
      onChange: (
        e: React.ChangeEvent<
          HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement
        >,
      ) => {
        Object.assign(obj, { [k]: e.target.value });
        update();
      },
    };
    return (
      <label key={String(k)}>
        {label}
        {options ? (
          <select {...props} required={k !== "gender"}>
            {options.map((x) => (
              <option key={x} value={x}>
                {x || "—"}
              </option>
            ))}
          </select>
        ) : type === "area" ? (
          <textarea {...props} maxLength={1500} />
        ) : (
          <input
            {...props}
            type={type}
            dir={type === "tel" || type === "email" ? "ltr" : undefined}
            required
            maxLength={150}
            pattern={
              type === "tel"
                ? "[+][1-9][0-9]{6,14}"
                : type === "text"
                  ? ".*\\S.*"
                  : undefined
            }
            max={
              type === "date"
                ? new Date().toISOString().slice(0, 10)
                : undefined
            }
          />
        )}
      </label>
    );
  }
  function multi(key: "hours" | "days", list: string[]) {
    return (
      <div className="slots">
        {list.map((x, i) => (
          <label key={x}>
            <input
              type="checkbox"
              checked={data[key].includes(i)}
              onChange={(e) => {
                data[key] = e.target.checked
                  ? [...data[key], i].sort((a, b) => a - b)
                  : data[key].filter((n) => n !== i);
                update();
              }}
            />
            {x}
          </label>
        ))}
      </div>
    );
  }
  const missing = data.children.findIndex((s) => !s.courses.length);
  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (loading) return;
    if (!e.currentTarget.checkValidity()) {
      const invalid = e.currentTarget.querySelector<HTMLInputElement>(
        "input:invalid, select:invalid, textarea:invalid",
      );
      problem.current = invalid;
      invalid?.focus({ preventScroll: true });
      invalid?.scrollIntoView({ block: "center" });
      const message =
        invalid?.type === "tel"
          ? tr(
              "يرجى إدخال رقم واتساب صحيح",
              "Saisissez un numéro WhatsApp valide",
              "Enter a valid WhatsApp number",
            )
          : invalid?.type === "email"
            ? tr(
                "أدخل بريدًا إلكترونيًا صحيحًا",
                "Adresse e-mail invalide",
                "Enter a valid email address",
              )
            : tr(
                "يرجى إكمال الحقول المطلوبة",
                "Veuillez compléter les champs obligatoires",
                "Please complete the required fields",
              );
      return warn(message);
    }
    if (step === 0) {
      const normalized = normalizeWhatsApp(phone.raw, phone.region, allowedPhoneRegions);
      if ("error" in normalized) {
        const target = e.currentTarget.querySelector<HTMLInputElement>("#whatsapp-national");
        problem.current = target;
        target?.focus({ preventScroll: true });
        target?.scrollIntoView({ block: "center" });
        const messages = {
          country: tr("اختر رمز دولة رقمك", "Choisissez l’indicatif de votre numéro", "Choose the calling code for your number"),
          number: tr("أدخل رقم واتساب صحيحًا", "Saisissez un numéro WhatsApp valide", "Enter a valid WhatsApp number"),
          mismatch: tr("الرمز الدولي لا يطابق الدولة المختارة", "L’indicatif international ne correspond pas au pays choisi", "The international code does not match the selected country"),
          unsupported: tr("رمز هذا الرقم غير متاح. يرجى اختيار رقم من إحدى الدول الموجودة في القائمة.", "L’indicatif de ce numéro n’est pas proposé. Utilisez un numéro d’un pays de la liste.", "This number is from a country not offered in the list. Use a number from one of the listed countries."),
        };
        return warn(messages[normalized.error]);
      }
      data.whatsapp = normalized.number;
    }
    if (
      step === 1 &&
      new Set(data.children.map((s) => s.name.trim().toLowerCase() + s.birth))
        .size !== data.children.length
    )
      return warn(
        tr(
          "تم إدخال بيانات الطفل مرتين",
          "Enfant en double",
          "Duplicate child",
        ),
      );
    if (step === 2 && missing !== -1) {
      const group = e.currentTarget.querySelectorAll("fieldset")[missing];
      group.querySelector("input")?.focus({ preventScroll: true });
      group.scrollIntoView({ block: "start" });
      return warn(
        tr(
          "اختر برنامجًا لكل طفل",
          "Choisissez un programme par enfant",
          "Select a program for each child",
        ) + " · " + data.children[missing].name,
      );
    }
    if (step === 2)
      for (const s of data.children)
        for (const c of s.courses) {
          const p = programs.find((p) => p.id === c.id)!;
          const d = new Date(s.birth + "T00:00:00");
          d.setFullYear(d.getFullYear() + p.age);
          if (d > new Date())
            return warn(
              p.name +
                " · " +
                tr("السن الأدنى", "Âge minimum", "Minimum age") +
                " " +
                p.age,
            );
        }
    if (step === 3 && (!data.days.length || !data.hours.length))
      return warn(
        tr(
          "حدد الأيام والساعات",
          "Choisissez jours et heures",
          "Choose days and hours",
        ),
      );
    if (step < 4) return move(step + 1);
    busy(true);
    try {
      const response = await fetch("/" + lang + "/apply/", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": document.querySelector<HTMLInputElement>(
            "[name=csrfmiddlewaretoken]",
          )!.value,
        },
        body: JSON.stringify(data),
      });
      const result = await response.json();
      if (response.ok) {
        moved.current = true;
        done(result.reference);
      } else warn(t[result.error] || t.error);
    } catch {
      warn(t.error);
    } finally {
      busy(false);
    }
  }
  if (ref)
    return (
      <div className="panel all" role="status">
        <h2 tabIndex={-1} ref={heading}>
          <svg className="success-mark" viewBox="0 0 80 80" aria-hidden="true">
            <circle cx="40" cy="40" r="36" fill="#e8f7f1" stroke="#d4af37" strokeWidth="2"/>
            <path d="M22 41l12 12 24-27" stroke="#087f73" fill="none" strokeWidth="6" strokeLinecap="round" strokeLinejoin="round"/>
          </svg>
          {tr("استلمنا طلبك", "Demande reçue", "Request received")}
        </h2>
        <p>{tr("رقم التسجيل", "Référence", "Registration reference")}</p>
        <b dir="ltr">{ref}</b>
        <a href={"/" + lang + "/"}>{t.home}</a>
      </div>
    );
  if (!programs.length) return <p>{t.none}</p>;
  return (
    <form ref={form} noValidate onSubmit={submit} onInput={() => warn("")}>
      <div className="enrollment-steps">
        <strong>
          <i className="cap" />
          {t.trial}
        </strong>
        <small>
          {t.duration} <bdi>Google Meet</bdi>
        </small>
        <div className="step-meter" aria-hidden="true">
          <div style={{transform: `scaleX(${(step + 1) / steps.length})`}} />
        </div>
        <div className="milestones">
          {steps.map((label, i) => (
            <div
              key={i}
              aria-current={step === i ? "step" : undefined}
              className={i < step ? "complete" : ""}
            >
              <span>{i < step ? "✓" : i + 1}</span>
              <b>{label}</b>
            </div>
          ))}
        </div>
        <p>{t.rule}</p>
      </div>
      <h2 key={step} tabIndex={-1} ref={heading}>
        <bdi dir="ltr">{step + 1} / 5</bdi> · {steps[step]}
      </h2>
      {step === 0 && (
        <div className="panel">
          {field(data, "name", t.name)}
          {field(data, "email", t.email, "email")}
          <PhoneField value={phone} lang={lang} countryLabels={countries} tr={tr}
            onRegion={(region) => {
              setPhone((p) => ({ ...p, region, manual: true }));
              warn("");
            }}
            onRaw={(raw) => {
              const suggested = internationalRegion(raw);
              setPhone((p) => ({ ...p, raw, region: !p.manual && suggested && allowedPhoneRegions.has(suggested) ? suggested : p.region }));
              warn("");
            }} />
          {residence()}
        </div>
      )}
      {step === 1 && (
        <>
          {data.children.map((s, i) => (
            <fieldset key={i}>
              <legend>
                {childLabel} {i + 1}
              </legend>
              {field(s, "name", t.name)}
              {field(s, "birth", birth, "date")}
              {field(s, "gender", gender, "", [
                "",
                tr("أنثى", "Féminin", "Female"),
                tr("ذكر", "Masculin", "Male"),
              ])}
              <label>
                {language}
                <select
                  name="language"
                  required
                  value={s.language}
                  onChange={(e) => {
                    s.language = e.target.value;
                    update();
                  }}
                >
                  <option value="">
                    {tr(
                      "اختر اللغة المفضلة",
                      "Choisir la langue souhaitée",
                      "Choose a preferred language",
                    )}
                  </option>
                  {Object.entries(communication).map(([key, label]) => (
                    <option value={key} key={key}>
                      {label}
                    </option>
                  ))}
                </select>
                <small className="language-note">
                  {tr(
                    "حسب توفّر الأستاذ المناسب.",
                    "Selon la disponibilité des enseignants.",
                    "Subject to teacher availability.",
                  )}
                </small>
              </label>
              {field(s, "information", notes, "area")}
              {data.children.length > 1 && (
                <button
                  type="button"
                  onClick={() => {
                    data.children.splice(i, 1);
                    update();
                  }}
                >
                  {remove}
                </button>
              )}
            </fieldset>
          ))}
          {data.children.length < 12 && (
            <button
              type="button"
              className="btn outline"
              onClick={() => {
                added.current = true;
                data.children.push(student());
                update();
              }}
            >
              + {add}
            </button>
          )}
        </>
      )}
      {step === 2 &&
        data.children.map((s, i) => (
          <fieldset key={i}>
            <legend>{s.name}</legend>
            {error && i === missing && <span className="field-warning">{error}</span>}
            {programs.map((p) => {
              const c = s.courses.find((c) => c.id === p.id);
              return (
                <div key={p.id}>
                  <label>
                    <input
                      type="checkbox"
                      checked={!!c}
                      onChange={() => {
                        s.courses = c
                          ? s.courses.filter((x) => x !== c)
                          : [...s.courses, choice(p.id)];
                        update();
                      }}
                    />
                    {p.name}
                  </label>
                  {c && (
                    <div className="panel">
                      <label>
                        {t.levels}
                        <select
                          required
                          value={c.level}
                          onChange={(e) => {
                            c.level = e.target.value;
                            update();
                          }}
                        >
                          <option value="" disabled hidden>{tr("اختر المستوى", "Choisir un niveau", "Select a level")}</option>
                          {p.levels.map((l) => (
                            <option key={l.id} value={l.id}>
                              {l.name}
                            </option>
                          ))}
                        </select>
                      </label>
                      {field(c, "experience", experience, "area")}
                      {field(c, "goals", goals, "area")}
                    </div>
                  )}
                </div>
              );
            })}
          </fieldset>
        ))}
      {step === 3 && (
        <div className="panel">
          {residence(true)}
          <h3>{tr("الأيام المفضلة", "Jours préférés", "Preferred days")}</h3>
          {multi("days", days)}
          <h3>
            {tr("الساعات المفضلة", "Heures préférées", "Preferred hours")}
          </h3>
          {multi(
            "hours",
            Array.from({ length: 24 }, (_, i) => hour(i)),
          )}
          {field(data, "notes", notes, "area")}
        </div>
      )}
      {step === 4 && (
        <>
          <div className="review">
            <div className="review-block">
              {reviewHeading(0)}
              <ReviewList
                rows={[
                  [t.name, data.name],
                  [t.email, data.email],
                  ["WhatsApp", <bdi dir="ltr">{data.whatsapp}</bdi>],
                  [labels.country, country.label],
                  [
                    zone,
                    location && (
                      <>
                        {location.city}{" "}
                        <bdi dir="ltr">{gmt(location.minutes)}</bdi>
                      </>
                    ),
                  ],
                ]}
              />
            </div>
            {data.children.map((s, i) => (
              <div key={i} className="review-block review-student">
                {reviewHeading(1, childLabel + " " + (i + 1))}
                <ReviewList
                  rows={[
                    [t.name, s.name],
                    [birth, <bdi dir="ltr">{s.birth}</bdi>],
                    [tr("الجنس", "Genre", "Gender"), s.gender],
                    [language, communication[s.language]],
                    [notes, s.information],
                  ]}
                />
                {reviewHeading(2)}
                {s.courses.map((c) => {
                  const program = programs.find((p) => p.id === c.id)!;
                  return (
                    <div className="review-course" key={c.id}>
                      <h4>{program.name}</h4>
                      <ReviewList
                        rows={[
                          [
                            tr("المستوى", "Niveau", "Level"),
                            program.levels.find((l) => String(l.id) === c.level)
                              ?.name,
                          ],
                          [experience, c.experience],
                          [goals, c.goals],
                        ]}
                      />
                    </div>
                  );
                })}
              </div>
            ))}
            <div className="review-block">
              {reviewHeading(3)}
              <ReviewList
                rows={[
                  [
                    tr("الأيام المفضلة", "Jours préférés", "Preferred days"),
                    <div className="review-tags">
                      {data.days.map((d) => (
                        <span key={d}>{days[d]}</span>
                      ))}
                    </div>,
                  ],
                  [
                    tr(
                      "الساعات المفضلة",
                      "Heures préférées",
                      "Preferred hours",
                    ),
                    <div className="review-tags">
                      {data.hours.map((h) => (
                        <span dir="ltr" key={h}>
                          {hour(h)}
                        </span>
                      ))}
                    </div>,
                  ],
                  [notes, data.notes],
                ]}
              />
            </div>
          </div>
          <label className="review-consent">
            <input
              type="checkbox"
              required
              checked={data.consent}
              onChange={(e) => {
                data.consent = e.target.checked;
                update();
              }}
            />
            {consent}{" "}
            <a target="_blank" href={"/" + lang + "/privacy/"}>
              {t.privacy}
            </a>
          </label>
        </>
      )}
      {error && <p role="alert" id="form-error">{error}</p>}
      <div className="buttons">
        {step > 0 && (
          <button
            type="button"
            className="btn outline"
            disabled={loading}
            onClick={() => move(step - 1)}
          >
            {tr("السابق", "Retour", "Back")}
          </button>
        )}
        <button className="btn" type="submit" disabled={loading}>
          {loading
            ? "…"
            : step === 4
              ? t.send
              : tr("التالي", "Suivant", "Next")}{" "}
          <i className="arrow" />
        </button>
      </div>
    </form>
  );
}
createRoot(document.getElementById("app")!).render(<App />);
