import {
  DndContext,
  DragOverlay,
  PointerSensor,
  pointerWithin,
  useSensor,
  useSensors,
  type DragEndEvent,
  type DragOverEvent,
  type DragStartEvent,
} from "@dnd-kit/core";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { toast } from "../lib/toast";
import { ohnePaletteVorgabe, paletteAusAdresse } from "./adresse";
import { api, ApiFehler, CLIENT_ID } from "./api";
import { BearbeitenDialog, FreigabeDialog, useBestaetigung } from "./Dialoge";
import { Druckansicht } from "./Druckansicht";
import { useEntprellt, useGespeichert, useMediaQuery } from "./hooks";
import {
  doppelbelegungen,
  duplikat,
  istKopierbar,
  kalenderwoche,
  kurzDatum,
  kurzTag,
  langDatum,
  montagVon,
  plusTage,
  position,
  reihenfolgeVerschieben,
  verschieben,
  type Position,
} from "./logik";
import { Palette } from "./Palette";
import { RasterAnsicht, type Vorschau } from "./Raster";
import { Tagesansicht } from "./Tagesansicht";
import { t } from "./texte";
import type { Aufgabe, FreigabeTag, Eintrag, EintragArt, Optionen, PaletteDaten, Person, PersonenSortierung, Projekt, Raster } from "./typen";
import { beiRueckkehr } from "../lib/rueckkehr";

interface Einstellungen {
  ansicht: string;
  wochen: number;
  bereich: number | null;
  gewerk: number | null;
  projekt: number | null;
  archivierte: boolean;
  paletteModus: "offen" | "projekt";
  paletteProjekt: number | null;
}

type Ziehdaten =
  | { typ: "neu-einteilung"; aufgabe: Aufgabe; projekt?: Projekt }
  | { typ: "neu-abwesenheit" }
  | { typ: "neu-freitext" }
  | { typ: EintragArt; eintrag: Eintrag; position: Position; griff: { current: number } };

type DialogZustand =
  | { art: "bearbeiten"; eintrag: Eintrag }
  | { art: "neu-einteilung"; aufgabe: Aufgabe; projekt?: Projekt }
  // Nach dem Ziehen des Chips „Freitext“: Text fehlt noch, Person und Tag sind vorgegeben
  | { art: "neu-freitext"; personId: number; datum: string }
  | { art: "freigabe-zeitraum" };

type Werte = { person_id?: number; von?: string; bis?: string; text?: string };

function heuteLokal() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export function Teamplaner({ planen }: { planen: boolean }) {
  const heute = heuteLokal();
  const [e, setE] = useGespeichert<Einstellungen>("teamplaner-einstellungen", {
    ansicht: "", wochen: 2, bereich: null, gewerk: null, projekt: null, archivierte: false,
    paletteModus: "offen", paletteProjekt: null,
  });
  const [start, setStart] = useState(() => montagVon(heute));
  const [optionen, setOptionen] = useState<Optionen | null>(null);
  const [raster, setRaster] = useState<Raster | null>(null);
  const [ladefehler, setLadefehler] = useState<string | null>(null);
  const [palette, setPalette] = useState<PaletteDaten | null>(null);
  const [suche, setSuche] = useState("");
  const [vorschau, setVorschau] = useState<Vorschau | null>(null);
  const [ziehen, setZiehen] = useState<{ daten: Ziehdaten; griffSpalte: number } | null>(null);
  // Umschalttaste während des Ziehens: Einteilung oder Freitext kopieren statt verschieben
  const umschalt = useRef(false);
  const [kopieren, setKopieren] = useState(false);
  const [dialog, setDialog] = useState<DialogZustand | null>(null);
  const [filterOffen, setFilterOffen] = useState(false);
  const bestaetigung = useBestaetigung();
  const mobil = useMediaQuery("(max-width: 760px)");
  const darfPlanen = planen && !mobil;

  // Am Handy immer 4 Wochen – man blättert dort ohnehin Tag für Tag
  const wochen = mobil ? 4 : [1, 2, 4].includes(e.wochen) ? e.wochen : 2;
  const bis = plusTage(start, 7 * wochen - 1);
  const ansicht = optionen?.ansichten.find((a) => a.id === e.ansicht) ?? optionen?.ansichten[0];

  // Rückmeldungen als Toast über dem Raster, damit nichts springt
  const zeige = useCallback((text: string, art: "info" | "fehler" = "fehler", rueckgaengig?: () => void) => {
    toast(text, { art, aktion: rueckgaengig && { text: t("rueckgaengig"), ausfuehren: rueckgaengig } });
  }, []);

  // ---------- Laden ----------
  useEffect(() => {
    api.optionen().then(setOptionen).catch((f) => setLadefehler(f.message));
  }, []);

  // Vom Link „Im Teamplaner einteilen“: Palette auf die Aufgabe einstellen und alle Filter zurücksetzen,
  // damit nichts sie ausblendet (gilt danach weiter, wie jede Auswahl hier). Am Handy gibt es keine Palette.
  useEffect(() => {
    const vorgabe = paletteAusAdresse(window.location.search);
    if (!vorgabe) return;
    window.history.replaceState(window.history.state, "", ohnePaletteVorgabe(window.location.href));
    if (mobil) return;
    setE({
      paletteModus: "projekt", paletteProjekt: vorgabe.projekt,
      bereich: null, gewerk: null, projekt: null, archivierte: false,
    });
    setSuche(vorgabe.suche);
  }, []); // nur einmal beim Öffnen der Seite

  const rasterNr = useRef(0);
  const ladeRaster = useCallback(async (hintergrund = false) => {
    if (!ansicht) return;
    const nr = ++rasterNr.current;
    try {
      const daten = await api.raster(ansicht.id, start, bis, e.archivierte, hintergrund);
      if (nr === rasterNr.current) {
        setRaster(daten);
        setLadefehler(null);
      }
    } catch (f) {
      if (nr === rasterNr.current) setLadefehler(f instanceof Error ? f.message : t("laden_fehlgeschlagen"));
    }
  }, [ansicht, start, bis, e.archivierte]);
  useEffect(() => {
    ladeRaster();
  }, [ladeRaster]);

  const paletteNr = useRef(0);
  const ladePalette = useCallback(async (hintergrund = false) => {
    if (!darfPlanen) return;
    if (e.paletteModus === "projekt" && !e.paletteProjekt) {
      setPalette({ aufgaben: [], projekte: {} });
      return;
    }
    const nr = ++paletteNr.current;
    try {
      const daten = await api.palette({
        modus: e.paletteModus,
        projekt: e.paletteModus === "projekt" ? e.paletteProjekt : e.projekt,
        gewerk: e.gewerk,
        q: suche,
      }, hintergrund);
      if (nr === paletteNr.current) setPalette(daten);
    } catch {
      /* Palette ist nicht kritisch */
    }
  }, [darfPlanen, e.paletteModus, e.paletteProjekt, e.projekt, e.gewerk, suche]);
  useEffect(() => {
    const t = window.setTimeout(() => ladePalette(), 200);
    return () => window.clearTimeout(t);
  }, [ladePalette]);

  // ---------- Live-Aktualisierung ----------
  const neuLaden = useEntprellt(() => {
    ladeRaster(true);
    ladePalette(true);
  }, 300);
  useEffect(() => {
    let quelle: EventSource | null = null;
    let timer = 0;
    let wartezeit = 2000;
    let getrennt = false;
    const verbinden = () => {
      quelle = new EventSource("/api/planung/stream");
      quelle.addEventListener("open", () => {
        // Nach einer Unterbrechung (Neustart, Update) verpasste Änderungen nachladen
        if (getrennt) neuLaden();
        getrennt = false;
        wartezeit = 2000;
      });
      quelle.addEventListener("planung", (ev) => {
        const daten = JSON.parse((ev as MessageEvent).data);
        if (daten.client !== CLIENT_ID) neuLaden();
      });
      quelle.addEventListener("error", () => {
        getrennt = true;
        // Bei einer HTTP-Fehlerantwort (z. B. Wartungsseite während eines Updates) gibt der
        // Browser endgültig auf – dann selbst mit wachsendem Abstand neu verbinden
        if (quelle?.readyState === EventSource.CLOSED) {
          quelle.close();
          timer = window.setTimeout(verbinden, wartezeit);
          wartezeit = Math.min(wartezeit * 2, 30000);
        }
      });
    };
    verbinden();
    // Nach längerer Zeit im Hintergrund (Handy, App auf dem Home-Bildschirm) frisch verbinden und nachladen
    const abmelden = beiRueckkehr(() => {
      window.clearTimeout(timer);
      quelle?.close();
      getrennt = true;
      wartezeit = 2000;
      verbinden();
    });
    return () => {
      abmelden();
      window.clearTimeout(timer);
      quelle?.close();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // ---------- Abgeleitete Daten ----------
  const spalten = useMemo(() => raster?.tage.map((t) => t.datum) ?? [], [raster]);
  const frei = useMemo(
    () => new Map((raster?.tage ?? []).filter((t) => t.frei).map((t) => [t.datum, t.frei as string])),
    [raster],
  );
  const infos = useMemo(
    () => new Map((raster?.tage ?? []).filter((t) => t.info).map((t) => [t.datum, t.info])),
    [raster],
  );
  // Tagesfreigabe je Tag (alle Tage, auch ohne Freigabe); null = Zeile ausgeblendet (Admin-Einstellung)
  const tagesfreigaben = useMemo(() => {
    if (!raster?.freigabe_zeile) return null;
    const namen = new Map(raster.freigabe_stufen.map((s) => [s.wert, s.name]));
    return new Map<string, FreigabeTag>(raster.tage.map((t) => [
      t.datum, { stufe: t.freigabe, name: t.freigabe ? namen.get(t.freigabe) ?? t.freigabe : "", von: t.freigabe ? t.freigabe_von : "" },
    ]));
  }, [raster]);
  // Reihenfolge kommt vom Server (je Ansicht manuell oder nach Gruppe), ohne Gruppierung nach Bereich
  const personen = useMemo(
    () =>
      (raster?.personen ?? []).filter(
        (p) => (!e.bereich || p.bereich_id === e.bereich) && (!e.gewerk || p.gewerk_ids.includes(e.gewerk)),
      ),
    [raster, e.bereich, e.gewerk],
  );
  const eintraegeJePerson = useMemo(() => {
    const karte = new Map<number, Eintrag[]>();
    const hinzu = (pid: number, eintrag: Eintrag) => {
      const liste = karte.get(pid) ?? [];
      liste.push(eintrag);
      karte.set(pid, liste);
    };
    raster?.einteilungen.forEach((x) => hinzu(x.person_id, { art: "einteilung", ...x }));
    raster?.abwesenheiten.forEach((x) => hinzu(x.person_id, { art: "abwesenheit", ...x }));
    raster?.freitexte.forEach((x) => hinzu(x.person_id, { art: "freitext", ...x }));
    return karte;
  }, [raster]);
  const konflikte = useMemo(
    () => doppelbelegungen(raster?.einteilungen ?? [], raster?.abwesenheiten ?? [], frei),
    [raster, frei],
  );
  const gedimmt = useCallback(
    (eintrag: Eintrag) => {
      if (eintrag.art !== "einteilung" || !raster) return false;
      const a = raster.aufgaben[eintrag.aufgabe_id];
      if (!a) return false;
      if (e.projekt && a.projekt_id !== e.projekt) return true;
      return false;
    },
    [raster, e.projekt],
  );
  // Systemkonten (auswaehlbar = false) behalten ihre Balken, bekommen aber keine neuen
  const einteilbar = useMemo(() => (raster?.personen ?? []).filter((p) => p.einteilbar && p.auswaehlbar), [raster]);

  // ---------- Speichern ----------
  const lokal = (fn: (r: Raster) => Raster) => setRaster((r) => (r ? fn(r) : r));

  const mitFeiertag = async <T,>(aufruf: (bestaetigt: boolean) => Promise<T>, von: string, bis_: string, pruefen: boolean) => {
    let bestaetigt = false;
    if (pruefen && von === bis_ && frei.has(von)) {
      const ok = await bestaetigung.fragen(
        t("feiertag_frage", { datum: `${kurzTag(von)} ${langDatum(von)}`, name: frei.get(von) ?? "" }),
      );
      if (!ok) return null;
      bestaetigt = true;
    }
    try {
      return await aufruf(bestaetigt);
    } catch (f) {
      if (f instanceof ApiFehler && f.code === "feiertag_bestaetigung" && !bestaetigt) {
        if (await bestaetigung.fragen(f.message)) return aufruf(true);
        return null;
      }
      throw f;
    }
  };

  const speichern = async (aktion: () => Promise<unknown>) => {
    try {
      await aktion();
    } catch (f) {
      zeige(f instanceof ApiFehler ? f.message : t("speichern_fehlgeschlagen"));
    } finally {
      ladeRaster();
      ladePalette();
    }
  };

  const einteilen = (aufgabe: Aufgabe, projekt: Projekt | undefined, personId: number, von: string, bis_: string, bestaetigt = false) =>
    speichern(async () => {
      lokal((r) => ({
        ...r,
        einteilungen: [...r.einteilungen, { id: -Date.now(), aufgabe_id: aufgabe.id, person_id: personId, von, bis: bis_, version: 0 }],
        aufgaben: { ...r.aufgaben, [aufgabe.id]: r.aufgaben[aufgabe.id] ?? aufgabe },
        projekte: projekt ? { ...r.projekte, [projekt.id]: r.projekte[projekt.id] ?? projekt } : r.projekte,
      }));
      await mitFeiertag(
        (b) => api.einteilungAnlegen({ aufgabe_id: aufgabe.id, person_id: personId, von, bis: bis_, feiertag_bestaetigt: b || bestaetigt }),
        von, bis_, !bestaetigt,
      );
    });

  const abwesenheitAnlegen = (personId: number, von: string, bis_: string) =>
    speichern(async () => {
      lokal((r) => ({ ...r, abwesenheiten: [...r.abwesenheiten, { id: -Date.now(), person_id: personId, von, bis: bis_, version: 0 }] }));
      await api.abwesenheitAnlegen({ person_id: personId, von, bis: bis_ });
    });

  const freitextAnlegen = (personId: number, von: string, bis_: string, text: string) =>
    speichern(async () => {
      lokal((r) => ({ ...r, freitexte: [...r.freitexte, { id: -Date.now(), person_id: personId, von, bis: bis_, text, version: 0 }] }));
      await api.freitextAnlegen({ person_id: personId, von, bis: bis_, text });
    });

  const aendern = (eintrag: Eintrag, werte: Werte) =>
    speichern(async () => {
      const { text, ...zeitraum } = werte;
      lokal((r) =>
        eintrag.art === "einteilung"
          ? { ...r, einteilungen: r.einteilungen.map((x) => (x.id === eintrag.id ? { ...x, ...zeitraum } : x)) }
          : eintrag.art === "abwesenheit"
            ? { ...r, abwesenheiten: r.abwesenheiten.map((x) => (x.id === eintrag.id ? { ...x, ...zeitraum } : x)) }
            : { ...r, freitexte: r.freitexte.map((x) => (x.id === eintrag.id ? { ...x, ...werte } : x)) },
      );
      if (eintrag.art === "einteilung") {
        const von = zeitraum.von ?? eintrag.von;
        const bis_ = zeitraum.bis ?? eintrag.bis;
        const datumGeaendert = von !== eintrag.von || bis_ !== eintrag.bis;
        await mitFeiertag((b) => api.einteilungAendern(eintrag.id, { version: eintrag.version, ...zeitraum, feiertag_bestaetigt: b }), von, bis_, datumGeaendert);
      } else if (eintrag.art === "abwesenheit") {
        await api.abwesenheitAendern(eintrag.id, { version: eintrag.version, ...zeitraum });
      } else {
        await api.freitextAendern(eintrag.id, { version: eintrag.version, ...zeitraum, ...(text !== undefined ? { text } : {}) });
      }
    });

  // Kopie per Umschalttaste + Ziehen: direkt anlegen (Freitext ohne Dialog), Rückgängig löscht die Kopie wieder
  const duplizieren = (eintrag: Eintrag, personId: number, von: string, bis_: string) => {
    const ziel = duplikat(eintrag, personId, von, bis_);
    if (!ziel) return;
    return speichern(async () => {
      let kopie: Eintrag | null = null;
      if (ziel.art === "einteilung") {
        const { art: _art, ...werte } = ziel;
        lokal((r) => ({ ...r, einteilungen: [...r.einteilungen, { id: -Date.now(), ...werte, version: 0 }] }));
        const neu = await mitFeiertag((b) => api.einteilungAnlegen({ ...werte, feiertag_bestaetigt: b }), von, bis_, true);
        if (neu) kopie = { art: "einteilung", ...neu };
      } else {
        const { art: _art, ...werte } = ziel;
        lokal((r) => ({ ...r, freitexte: [...r.freitexte, { id: -Date.now(), ...werte, version: 0 }] }));
        kopie = { art: "freitext", ...(await api.freitextAnlegen(werte)) };
      }
      const geloescht = kopie;
      if (geloescht) zeige(t("kopiert"), "info", () => loeschen(geloescht));
    });
  };

  const loeschen = useCallback(
    (eintrag: Eintrag) =>
      speichern(async () => {
        lokal((r) =>
          eintrag.art === "einteilung"
            ? { ...r, einteilungen: r.einteilungen.filter((x) => x.id !== eintrag.id) }
            : eintrag.art === "abwesenheit"
              ? { ...r, abwesenheiten: r.abwesenheiten.filter((x) => x.id !== eintrag.id) }
              : { ...r, freitexte: r.freitexte.filter((x) => x.id !== eintrag.id) },
        );
        if (eintrag.art === "einteilung") {
          const aufgabe = raster?.aufgaben[eintrag.aufgabe_id];
          const projekt = aufgabe ? raster?.projekte[aufgabe.projekt_id] : undefined;
          await api.einteilungLoeschen(eintrag.id, eintrag.version);
          if (aufgabe) {
            zeige(t("entfernt", { titel: aufgabe.titel }), "info", () => einteilen(aufgabe, projekt, eintrag.person_id, eintrag.von, eintrag.bis, true));
          }
        } else if (eintrag.art === "abwesenheit") {
          await api.abwesenheitLoeschen(eintrag.id, eintrag.version);
          zeige(t("abwesenheit_entfernt"), "info", () => abwesenheitAnlegen(eintrag.person_id, eintrag.von, eintrag.bis));
        } else {
          await api.freitextLoeschen(eintrag.id, eintrag.version);
          zeige(t("freitext_entfernt"), "info", () => freitextAnlegen(eintrag.person_id, eintrag.von, eintrag.bis, eintrag.text));
        }
      }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [raster],
  );

  const groesse = useCallback(
    (eintrag: Eintrag, von: string, bis_: string) => aendern(eintrag, { von, bis: bis_ }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [raster, frei],
  );
  const oeffnen = useCallback((eintrag: Eintrag) => setDialog({ art: "bearbeiten", eintrag }), []);

  // ---------- Reihenfolge der Personen (gilt für alle mit dieser Ansicht) ----------
  const reihenfolgeAendern = (personId: number, ziel: number) => {
    if (!raster || !ansicht) return;
    const ids = reihenfolgeVerschieben(raster.personen.map((p) => p.id), personen.map((p) => p.id), personId, ziel);
    return speichern(async () => {
      lokal((r) => {
        const nachId = new Map(r.personen.map((p) => [p.id, p]));
        return { ...r, personen: ids.map((id) => nachId.get(id)).filter((p): p is Person => !!p) };
      });
      await api.personenReihenfolge(ansicht.id, { ids });
    });
  };

  const sortierungSetzen = (modus: PersonenSortierung) => {
    if (!ansicht) return;
    return speichern(async () => {
      lokal((r) => ({ ...r, personen_sortierung: modus }));
      await api.personenReihenfolge(ansicht.id, { modus });
    });
  };

  const infoSetzen = (datum: string, text: string) =>
    speichern(async () => {
      lokal((r) => ({ ...r, tage: r.tage.map((x) => (x.datum === datum ? { ...x, info: text } : x)) }));
      await api.tagesinfo(datum, text);
    });

  const freigabeSetzen = (datum: string, stufe: string) =>
    speichern(async () => {
      // Der Name kommt mit dem Neuladen danach; bei „keine Freigabe“ gibt es keinen
      lokal((r) => ({ ...r, tage: r.tage.map((x) => (x.datum === datum ? { ...x, freigabe: stufe, freigabe_von: stufe ? x.freigabe_von : "" } : x)) }));
      await api.tagesfreigabe(datum, stufe);
    });

  const freigabeZeitraumSetzen = (von: string, bis: string, stufe: string) =>
    speichern(async () => {
      lokal((r) => ({ ...r, tage: r.tage.map((x) => (x.datum >= von && x.datum <= bis ? { ...x, freigabe: stufe, freigabe_von: stufe ? x.freigabe_von : "" } : x)) }));
      await api.tagesfreigabeZeitraum(von, bis, stufe);
    });

  // ---------- Drag-and-drop ----------
  const sensoren = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 5 } }));

  const zielBereich = (daten: Ziehdaten, griffSpalte: number, spalte: number) => {
    if (!("eintrag" in daten)) {
      return { von: spalten[spalte], bis: spalten[spalte] };
    }
    return verschieben(daten.eintrag.von, daten.eintrag.bis, spalte - griffSpalte);
  };

  const beimStart = (ev: DragStartEvent) => {
    const daten = ev.active.data.current as Ziehdaten;
    let griffSpalte = 0;
    if ("eintrag" in daten) {
      griffSpalte = daten.position.start + daten.griff.current;
    }
    umschalt.current = (ev.activatorEvent as PointerEvent | null)?.shiftKey ?? false;
    setKopieren(umschalt.current && "eintrag" in daten && istKopierbar(daten.eintrag));
    setZiehen({ daten, griffSpalte });
  };

  // DragEndEvent kennt nur den Zustand beim Start; die Umschalttaste kann auch während des Ziehens wechseln
  useEffect(() => {
    if (!ziehen || !("eintrag" in ziehen.daten) || !istKopierbar(ziehen.daten.eintrag)) return;
    const merken = (ev: KeyboardEvent | PointerEvent) => {
      umschalt.current = ev.shiftKey;
      setKopieren(ev.shiftKey);
    };
    window.addEventListener("keydown", merken);
    window.addEventListener("keyup", merken);
    window.addEventListener("pointermove", merken);
    return () => {
      window.removeEventListener("keydown", merken);
      window.removeEventListener("keyup", merken);
      window.removeEventListener("pointermove", merken);
      setKopieren(false);
    };
  }, [ziehen]);

  const beimUeber = (ev: DragOverEvent) => {
    if (!ev.over || !ziehen) {
      setVorschau(null);
      return;
    }
    const { personId, spalte } = ev.over.data.current as { personId: number; spalte: number };
    const { von, bis: b } = zielBereich(ziehen.daten, ziehen.griffSpalte, spalte);
    const pos = position(von, b, spalten);
    const typ = ziehen.daten.typ;
    const art: EintragArt = typ === "neu-abwesenheit" ? "abwesenheit" : typ === "neu-freitext" ? "freitext"
      : typ === "neu-einteilung" ? "einteilung" : typ;
    setVorschau(pos ? { personId, start: pos.start, ende: pos.ende, art } : null);
  };

  const beimEnde = (ev: DragEndEvent) => {
    const z = ziehen;
    setVorschau(null);
    setZiehen(null);
    if (!ev.over || !z) return;
    const { personId, spalte } = ev.over.data.current as { personId: number; spalte: number };
    const { von, bis: b } = zielBereich(z.daten, z.griffSpalte, spalte);
    if (z.daten.typ === "neu-einteilung") {
      einteilen(z.daten.aufgabe, z.daten.projekt, personId, von, b);
    } else if (z.daten.typ === "neu-abwesenheit") {
      abwesenheitAnlegen(personId, von, b);
    } else if (z.daten.typ === "neu-freitext") {
      setDialog({ art: "neu-freitext", personId, datum: von });
    } else {
      const eintrag = z.daten.eintrag;
      if (umschalt.current && istKopierbar(eintrag)) {
        duplizieren(eintrag, personId, von, b);
        return;
      }
      const werte: Werte = {};
      if (personId !== eintrag.person_id) werte.person_id = personId;
      if (von !== eintrag.von || b !== eintrag.bis) Object.assign(werte, { von, bis: b });
      if (Object.keys(werte).length) aendern(eintrag, werte);
    }
  };

  // ---------- Darstellung ----------
  const ansichtWaehlen = (id: string) => {
    const a = optionen?.ansichten.find((x) => x.id === id);
    const f = (a?.filter ?? {}) as Record<string, number | null | undefined>;
    setE({
      ansicht: id,
      wochen: f.wochen ?? e.wochen,
      gewerk: f.gewerk ?? null,
      projekt: f.projekt ?? null,
      bereich: null,
    });
  };

  const aktiveFilter = [e.bereich, e.gewerk, e.projekt].filter(Boolean).length + (e.archivierte ? 1 : 0);
  const kwText = wochen > 1 ? `${kalenderwoche(start)}–${kalenderwoche(bis)}` : String(kalenderwoche(start));
  const zeitraum = mobil ? t("kw", { n: kwText }) : `${t("kw", { n: kwText })} · ${kurzDatum(start)}–${langDatum(bis)}`;
  const ziehTitel = (() => {
    const d = ziehen?.daten;
    if (!d) return "";
    if (d.typ === "neu-einteilung") return d.aufgabe.titel;
    if (d.typ === "neu-abwesenheit") return t("abwesend");
    if (d.typ === "neu-freitext") return t("freitext");
    if (d.eintrag.art === "abwesenheit") return t("abwesend");
    if (d.eintrag.art === "freitext") return d.eintrag.text;
    return raster?.aufgaben[d.eintrag.aufgabe_id]?.titel ?? "";
  })();

  const bearbeitenEintrag = dialog?.art === "bearbeiten" ? dialog.eintrag : null;
  const dialogAufgabe =
    dialog?.art === "neu-einteilung" ? dialog.aufgabe
      : bearbeitenEintrag?.art === "einteilung" ? raster?.aufgaben[bearbeitenEintrag.aufgabe_id] : undefined;

  // Ansicht: am Desktop ganz rechts in der Werkzeugzeile, am Handy neben der Überschrift
  const ansichtWahl = optionen && (
    <label className="feld tp-ansichtwahl">
      <span className="sr-only">{t("ansicht")}</span>
      <select value={ansicht?.id ?? ""} onChange={(ev) => ansichtWaehlen(ev.target.value)}>
        {optionen.ansichten.map((a) => (
          <option key={a.id} value={a.id}>{a.name}{planen && a.recht === "sehen" && a.id !== "ich" ? t("nur_sehen") : ""}</option>
        ))}
      </select>
    </label>
  );

  return (
    <div className={`tp${kopieren ? " tp--kopieren" : ""}`}>
      <div className="seitenkopf">
        <div className="seitenkopf__titel">
          <h1>{darfPlanen ? t("titel_planen") : t("titel_lesen")}</h1>
          {ansicht && <div className="nur-drucken">{ansicht.name} · {kurzDatum(start)}–{langDatum(bis)}</div>}
        </div>
        {mobil && ansichtWahl}
      </div>

      <div className="tp-werkzeuge nicht-drucken">
        <button type="button" className={`knopf tp-filter-knopf${aktiveFilter ? " tp-filter-knopf--aktiv" : ""}`}
          aria-expanded={filterOffen} aria-controls="tp-filter-optionen" aria-label={t("filter")} title={t("filter")}
          onClick={() => setFilterOffen(!filterOffen)}>
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="M3 5h18l-7 9v5l-4 2v-7z" /></svg>
          <span className="tp-filter-text">{t("filter")}</span>{aktiveFilter ? <span className="tp-filter-anzahl">{aktiveFilter}</span> : null}
        </button>
        <button type="button" className="knopf tp-drucken" onClick={() => window.print()}>
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" aria-hidden="true"><path d="M6 9V3h12v6M6 18H4a1 1 0 0 1-1-1v-6a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v6a1 1 0 0 1-1 1h-2" /><path d="M6 14h12v7H6z" /></svg>
          {t("drucken")}
        </button>
        <div id="tp-filter-optionen" className={`tp-filter-optionen${filterOffen ? " offen" : ""}`}>
        {optionen && (
          <>
            <label className="feld">
              {t("bereich")}
              <select value={e.bereich ?? ""} onChange={(ev) => setE({ bereich: ev.target.value ? Number(ev.target.value) : null })}>
                <option value="">{t("alle_bereiche")}</option>
                {optionen.bereiche.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
              </select>
            </label>
            <label className="feld">
              {t("gewerk")}
              <select value={e.gewerk ?? ""} onChange={(ev) => setE({ gewerk: ev.target.value ? Number(ev.target.value) : null })}>
                <option value="">{t("alle_gewerke")}</option>
                {optionen.gewerke.map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}
              </select>
            </label>
            <label className="feld">
              {t("projekt")}
              <select value={e.projekt ?? ""} onChange={(ev) => setE({ projekt: ev.target.value ? Number(ev.target.value) : null })}>
                <option value="">{t("alle_projekte")}</option>
                {optionen.projekte.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
            </label>
          </>
        )}
        {darfPlanen && raster?.reihenfolge_bearbeitbar && (
          <label className="feld" title={t("reihenfolge_hinweis")}>
            {t("reihenfolge")}
            <select value={raster.personen_sortierung} aria-description={t("reihenfolge_hinweis")}
              onChange={(ev) => sortierungSetzen(ev.target.value as PersonenSortierung)}>
              <option value="manuell">{t("reihenfolge_manuell")}</option>
              <option value="gruppe">{t("reihenfolge_gruppe")}</option>
            </select>
          </label>
        )}
        <label className="feld feld--zeile">
          <input type="checkbox" checked={e.archivierte} onChange={(ev) => setE({ archivierte: ev.target.checked })} />
          {t("archivierte_anzeigen")}
        </label>
        </div>
        <span className="luecke" />
        <div className="tp-werkzeuge__rechts">
        <div className="zeile">
          <button type="button" className="knopf knopf--icon" aria-label={t("zeitraum_vorher")} onClick={() => setStart(plusTage(start, -7 * wochen))}>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="M15 18l-6-6 6-6" /></svg>
          </button>
          <button type="button" className="knopf" onClick={() => setStart(montagVon(heute))}>{t("heute")}</button>
          <button type="button" className="knopf knopf--icon" aria-label={t("zeitraum_nachher")} onClick={() => setStart(plusTage(start, 7 * wochen))}>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="M9 18l6-6-6-6" /></svg>
          </button>
          <span className="mono tp-zeitraum" aria-live="polite">{zeitraum}</span>
        </div>
        {!mobil && (
          <div className="knopfgruppe" role="group" aria-label={t("zeitraum")}>
            {[1, 2, 4].map((w) => (
              <button key={w} type="button" aria-pressed={wochen === w} onClick={() => setE({ wochen: w })}>
                {t(w === 1 ? "woche" : "wochen", { n: w })}
              </button>
            ))}
          </div>
        )}
        {!mobil && ansichtWahl}
        </div>
      </div>

      {ladefehler && <div className="meldung meldung--error" role="alert">{ladefehler}</div>}
      {planen && mobil && <div className="meldung">{t("nur_desktop")}</div>}

      {!raster ? (
        <div className="karte leer">{t("laedt")}</div>
      ) : mobil ? (
        <Tagesansicht spalten={spalten} frei={frei} infos={infos} tagesfreigaben={tagesfreigaben} freigabeName={raster?.freigabe_name ?? ""} heute={heute} personen={personen} eintraegeJePerson={eintraegeJePerson}
          aufgaben={raster.aufgaben} projekte={raster.projekte} />
      ) : (
        <DndContext sensors={sensoren} collisionDetection={pointerWithin} onDragStart={beimStart} onDragOver={beimUeber}
          onDragEnd={beimEnde} onDragCancel={() => { setVorschau(null); setZiehen(null); }}>
          <div className="tp-haupt">
            <section className="tp-rahmen karte">
              {personen.length === 0 ? (
                <div className="leer">{t("keine_personen")}</div>
              ) : (
                <RasterAnsicht
                  spalten={spalten} frei={frei} heute={heute} personen={personen} eintraegeJePerson={eintraegeJePerson}
                  sortierbar={darfPlanen && raster.reihenfolge_bearbeitbar && raster.personen_sortierung === "manuell"}
                  onReihenfolge={reihenfolgeAendern}
                  konflikte={konflikte} aufgaben={raster.aufgaben} projekte={raster.projekte} planen={darfPlanen}
                  gedimmt={gedimmt} vorschau={vorschau} onOeffnen={oeffnen} onLoeschen={loeschen} onGroesse={groesse}
                  infos={infos} infoBearbeitbar={darfPlanen && raster.info_bearbeitbar} onInfo={infoSetzen}
                  tagesfreigaben={tagesfreigaben} freigabeBearbeitbar={darfPlanen && raster.freigabe_bearbeitbar}
                  freigabeName={raster.freigabe_name}
                  freigabeStufen={raster.freigabe_stufen} onFreigabe={freigabeSetzen}
                  onFreigabeZeitraum={() => setDialog({ art: "freigabe-zeitraum" })}
                />
              )}
              <Legende projekte={Object.values(raster.projekte)} />
            </section>
            {darfPlanen && (
              <Palette
                daten={palette} heute={heute} modus={e.paletteModus} projektId={e.paletteProjekt} suche={suche}
                projekte={optionen?.projekte ?? []}
                onModus={(m) => setE({ paletteModus: m })}
                onProjekt={(id) => setE({ paletteProjekt: id })}
                onSuche={setSuche}
                onEinteilen={(aufgabe) => setDialog({ art: "neu-einteilung", aufgabe, projekt: palette?.projekte[aufgabe.projekt_id] })}
              />
            )}
          </div>
          <DragOverlay dropAnimation={null}>
            {ziehen ? <div className="tp-ziehbild">{ziehTitel}</div> : null}
          </DragOverlay>
        </DndContext>
      )}

      {raster && personen.length > 0 && (
        <Druckansicht
          titel={`${darfPlanen ? t("titel_planen") : t("titel_lesen")}${ansicht ? ` · ${ansicht.name}` : ""}`}
          spalten={spalten} frei={frei} infos={infos} tagesfreigaben={tagesfreigaben} freigabeName={raster.freigabe_name}
          personen={personen} eintraegeJePerson={eintraegeJePerson} konflikte={konflikte}
          aufgaben={raster.aufgaben} projekte={raster.projekte} gedimmt={gedimmt}
        />
      )}

      {dialog?.art === "freigabe-zeitraum" && raster && (
        <FreigabeDialog
          name={raster.freigabe_name}
          stufen={raster.freigabe_stufen}
          vorgabeDatum={spalten.includes(heute) ? heute : spalten[0]}
          onSchliessen={() => setDialog(null)}
          onSpeichern={(werte) => { setDialog(null); freigabeZeitraumSetzen(werte.von, werte.bis, werte.stufe); }}
        />
      )}
      {dialog && dialog.art !== "freigabe-zeitraum" && raster && (
        <BearbeitenDialog
          eintrag={bearbeitenEintrag}
          aufgabe={dialogAufgabe}
          freitext={dialog.art === "neu-freitext"}
          personen={einteilbarePersonen(einteilbar, bearbeitenEintrag, raster.personen)}
          vorgabePerson={dialog.art === "neu-freitext" ? dialog.personId : undefined}
          vorgabeDatum={dialog.art === "neu-freitext" ? dialog.datum : spalten.includes(heute) ? heute : spalten[0]}
          onSchliessen={() => setDialog(null)}
          onLoeschen={bearbeitenEintrag ? () => { loeschen(bearbeitenEintrag); setDialog(null); } : undefined}
          onSpeichern={(werte) => {
            setDialog(null);
            if (dialog.art === "bearbeiten") {
              const x = dialog.eintrag;
              const aenderung: Werte = {};
              if (werte.person_id !== x.person_id) aenderung.person_id = werte.person_id;
              if (werte.von !== x.von || werte.bis !== x.bis) Object.assign(aenderung, { von: werte.von, bis: werte.bis });
              if (x.art === "freitext" && werte.text !== x.text) aenderung.text = werte.text;
              if (Object.keys(aenderung).length) aendern(x, aenderung);
            } else if (dialog.art === "neu-einteilung") {
              einteilen(dialog.aufgabe, dialog.projekt, werte.person_id, werte.von, werte.bis);
            } else {
              freitextAnlegen(werte.person_id, werte.von, werte.bis, werte.text);
            }
          }}
        />
      )}
      {bestaetigung.dialog}
    </div>
  );
}

function einteilbarePersonen(einteilbar: Person[], eintrag: Eintrag | null, alle: Person[]) {
  if (!eintrag || einteilbar.some((p) => p.id === eintrag.person_id)) return einteilbar;
  const eigene = alle.find((p) => p.id === eintrag.person_id);
  return eigene ? [eigene, ...einteilbar] : einteilbar;
}

function Legende({ projekte }: { projekte: Projekt[] }) {
  return (
    <div className="tp-legende legende">
      {projekte.map((p) => (
        <span key={p.id} className={`pf-${p.farbe}`}><i className="tp-legende__projekt" />{p.name}</span>
      ))}
      <span><i className="tp-legende__abwesend" />{t("abwesend")}</span>
      <span><i className="tp-legende__freitext" />{t("freitext")}</span>
      <span><i style={{ background: "var(--feiertag)" }} />{t("feiertag")}</span>
      <span><i className="tp-legende__frei" />{t("feiertag_im_balken")}</span>
      <span><i className="tp-legende__konflikt" />{t("doppelt_belegt")}</span>
      <span><i className="tp-legende__platzhalter" />{t("platzhalter_ohne_konto")}</span>
    </div>
  );
}
