import React, { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { callingCode, flag, isPhoneRegion, type CountryCode } from "./phone";

type CountryOption = { region: CountryCode; label: string; code: string; flag: string };
type Translate = (ar: string, fr: string, en: string) => string;
export type PhoneState = { region: CountryCode | ""; raw: string; manual: boolean };

function searchText(text: string) {
  return text.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase().trim()
    .replace(/[\u0660-\u0669\u06f0-\u06f9]/g, (c) =>
      String(c.charCodeAt(0) - (c.charCodeAt(0) < 0x06f0 ? 0x0660 : 0x06f0)),
    );
}

export function PhoneField({ value, lang, countryLabels, tr, onRegion, onRaw }: {
  value: PhoneState;
  lang: string;
  countryLabels: Record<string, { label: string }>;
  tr: Translate;
  onRegion: (region: CountryCode) => void;
  onRaw: (raw: string) => void;
}) {
  const [open, toggle] = useState(false), [query, search] = useState(""), [index, highlight] = useState(0);
  const wrap = useRef<HTMLDivElement>(null), button = useRef<HTMLButtonElement>(null);
  const searchBox = useRef<HTMLInputElement>(null), active = useRef<HTMLLIElement>(null);
  const options = useMemo<CountryOption[]>(() => {
    // Exactly the countries offered by the residence dropdown; no extra territories.
    return Object.entries(countryLabels).flatMap(([region, { label }]) =>
      isPhoneRegion(region) ? [{ region, label, code: callingCode(region), flag: flag(region) }] : [],
    ).sort((a, b) => a.label.localeCompare(b.label, lang));
  }, [lang, countryLabels]);
  const results = useMemo(() => {
    const term = searchText(query);
    return options.filter((o) => !term || searchText(o.label).includes(term)
      || o.region.toLowerCase().includes(term) || o.code.includes(term));
  }, [options, query]);
  const selected = options.find((o) => o.region === value.region);
  const chooseLabel = tr("اختر رمز الدولة", "Choisir l’indicatif", "Choose calling code");
  const searchLabel = tr("ابحث عن دولة أو رمز", "Rechercher un pays ou un indicatif", "Search country or code");
  function close(focus = false) {
    toggle(false);
    if (focus) button.current?.focus();
  }
  function choose(region: CountryCode) {
    onRegion(region);
    close(true);
  }
  useLayoutEffect(() => {
    if (open) searchBox.current?.focus({ preventScroll: true });
  }, [open]);
  useLayoutEffect(() => {
    if (open) active.current?.scrollIntoView({ block: "nearest" });
  }, [index, open]);
  useEffect(() => {
    if (!open) return;
    function outside(event: PointerEvent) {
      if (!wrap.current?.contains(event.target as Node)) toggle(false);
    }
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, [open]);
  function show() {
    search("");
    highlight(Math.max(0, options.findIndex((o) => o.region === value.region)));
    toggle(true);
  }
  function key(event: React.KeyboardEvent) {
    if (event.key === "Escape") { event.preventDefault(); event.stopPropagation(); close(true); }
    else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      highlight((i) => Math.max(0, Math.min(results.length - 1, i + (event.key === "ArrowDown" ? 1 : -1))));
    } else if (event.key === "Enter") {
      event.preventDefault();
      if (results[index]) choose(results[index].region);
    }
  }

  return <div className="whatsapp-field">
    <span className="phone-heading">WhatsApp</span>
    <div className="phone-row">
      <div className="phone-code-wrap" ref={wrap} onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) close();
      }}>
        <button type="button" className="phone-code-button" ref={button}
          aria-label={selected ? chooseLabel + " · " + selected.label + " " + selected.code : chooseLabel}
          aria-haspopup="listbox" aria-expanded={open} aria-controls={open ? "phone-country-list" : undefined}
          onClick={() => open ? close() : show()}
          onKeyDown={(e) => { if (e.key === "ArrowDown" && !open) { e.preventDefault(); show(); } }}>
          {selected ? <>
            <span aria-hidden="true" className="phone-flag">{selected.flag}</span>
            <span className="phone-selected-name">{selected.label}</span>
            <bdi dir="ltr" className="phone-code-value">{selected.code}</bdi>
          </> : <span className="phone-selected-name">{chooseLabel}</span>}
          <span className="phone-chevron" aria-hidden="true">▾</span>
        </button>
        {open && <div className="phone-country-popover">
          <input ref={searchBox} type="search" role="combobox" aria-expanded="true"
            aria-autocomplete="list" aria-label={searchLabel}
            aria-controls="phone-country-list"
            aria-activedescendant={results[index] ? "phone-region-" + results[index].region : undefined}
            placeholder={searchLabel} value={query} onKeyDown={key}
            dir={query ? (/^[+0-9\u0660-\u0669\u06f0-\u06f9]/.test(query.trim()) ? "ltr" : "auto") : undefined}
            onChange={(e) => { search(e.target.value); highlight(0); }}
            autoComplete="off" />
          <ul id="phone-country-list" className="phone-country-list" role="listbox" aria-label={chooseLabel}>
            {results.map((option, i) => <li key={option.region} id={"phone-region-" + option.region}
              role="option" aria-selected={option.region === value.region}
              className={i === index ? "active" : ""} ref={i === index ? active : undefined}
              onMouseDown={(e) => e.preventDefault()} onClick={() => choose(option.region)}>
              <span aria-hidden="true" className="phone-flag">{option.flag}</span>
              <span>{option.label}</span>
              <bdi dir="ltr">{option.code}</bdi>
            </li>)}
          </ul>
          {!results.length && <p role="status" className="phone-no-results">{tr("لا توجد نتائج", "Aucun résultat", "No results")}</p>}
        </div>}
      </div>
      <label className="phone-national-label">
        <span className="phone-visually-hidden">{tr("رقم واتساب", "Numéro WhatsApp", "WhatsApp number")}</span>
        <input id="whatsapp-national" name="whatsapp-national" type="tel" dir="ltr"
          inputMode="tel" autoComplete="tel-national" required maxLength={50}
          aria-describedby="whatsapp-help" value={value.raw}
          placeholder={tr("رقم الهاتف", "Numéro de téléphone", "Phone number")}
          onChange={(e) => onRaw(e.target.value)} />
      </label>
    </div>
    <small id="whatsapp-help" className="phone-help">{tr(
      "اختر رمز الدولة وأدخل رقمك، أو الصق الرقم الدولي كاملاً. نقترح الرمز حسب بلد الإقامة.",
      "Choisissez l’indicatif et saisissez votre numéro, ou collez le numéro international complet. L’indicatif est proposé selon votre pays de résidence.",
      "Choose a calling code and enter your number, or paste the full international number. Your country of residence suggests a code.",
    )}</small>
  </div>;
}
