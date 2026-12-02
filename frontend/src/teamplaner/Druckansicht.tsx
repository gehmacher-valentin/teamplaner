import { memo, useEffect, useState } from "react";
import { flushSync } from "react-dom";
import { konfliktTageDerWoche, spaltenVorlage, wochenBloecke, wochenSpuren } from "./druck";
import { istWochenende, kalenderwoche, kurzDatum, kurzTag, langDatum, type Frei } from "./logik";
import { t } from "./texte";
import type { Aufgabe, Eintrag, FreigabeTag, Person, Projekt } from "./typen";

interface Props {
  /** Seitentitel, z. B. „Teamplaner · Werkstatt“ */
  titel: string;
  spalten: string[];
  frei: Frei;
  infos: Map<string, string>;
  /** Tagesfreigabe je Tag, null = Zeile ausgeblendet */
  tagesfreigaben: Map<string, FreigabeTag> | null;
  freigabeName: string;
  /** Dieselbe Liste wie im Raster am Bildschirm (Reihenfolge der Personen) */
  gruppen: { id: number; name: string; personen: Person[] }[];
  eintraegeJePerson: Map<number, Eintrag[]>;
  konflikte: Set<string>;
  aufgaben: Record<string, Aufgabe>;
  projekte: Record<string, Projekt>;
  gedimmt: (e: Eintrag) => boolean;
}

const LEER: Eintrag[] = [];

/** Name des angemeldeten Kontos aus dem Template (data-nutzer am Wurzelelement). */
function druckenderName(): string {
  return document.getElementById("teamplaner")?.dataset.nutzer ?? "";
}

function zeitpunkt(d: Date) {
  const zwei = (n: number) => String(n).padStart(2, "0");
  return {
    datum: langDatum(`${d.getFullYear()}-${zwei(d.getMonth() + 1)}-${zwei(d.getDate())}`),
    zeit: `${zwei(d.getHours())}:${zwei(d.getMinutes())}`,
  };
}

/**
 * Druckansicht (#118): nur im Druck sichtbar und ersetzt dort das Raster. Eine Tabelle je Woche
 * (eine Seite, A4 quer); passen nicht alle Personen auf die Seite, wiederholt der Browser den
 * Tabellenkopf (Seitenkopf, Tage, Tagesinfo) auf der Folgeseite.
 */
export const Druckansicht = memo(function Druckansicht(props: Props) {
  const { spalten, gruppen } = props;
  const [jetzt, setJetzt] = useState(() => new Date());
  useEffect(() => {
    // Zeitpunkt beim Drucken, nicht beim Laden der Seite
    const vorDemDruck = () => flushSync(() => setJetzt(new Date()));
    window.addEventListener("beforeprint", vorDemDruck);
    return () => window.removeEventListener("beforeprint", vorDemDruck);
  }, []);
  const name = druckenderName();
  const { datum, zeit } = zeitpunkt(jetzt);
  const gedruckt = name ? t("druck_gedruckt_von", { datum, zeit, name }) : t("druck_gedruckt", { datum, zeit });

  return (
    <div className="tp-druck">
      {wochenBloecke(spalten).map((tage) => (
        <Woche key={tage[0]} {...props} tage={tage} gedruckt={gedruckt} mitGruppen={gruppen.length > 1} />
      ))}
    </div>
  );
});

function Woche({ titel, tage, frei, infos, tagesfreigaben, freigabeName, gruppen, eintraegeJePerson, konflikte, aufgaben, projekte, gedimmt, gedruckt, mitGruppen }:
  Props & { tage: string[]; gedruckt: string; mitGruppen: boolean }) {
  const vorlage = { "--druck-spalten": spaltenVorlage(tage) } as React.CSSProperties;
  const art = (d: string) => (istWochenende(d) ? " tp-druck--we" : frei.has(d) ? " tp-druck--ft" : "");
  const kopfTage = (zelle: (d: string) => React.ReactNode) => (
    <th className="tp-druck__tage"><div className="tp-druck__raster" style={vorlage}>{tage.map(zelle)}</div></th>
  );

  return (
    <table className="tp-druck__woche">
      <colgroup><col className="tp-druck__personspalte" /><col /></colgroup>
      <thead>
        <tr>
          <th colSpan={2} className="tp-druck__seitenkopf">
            <div>
              <div>
                <div className="tp-druck__titel">{titel}</div>
                <div className="tp-druck__zeitraum">
                  {t("druck_woche", { kw: t("kw", { n: kalenderwoche(tage[0]) }), von: kurzDatum(tage[0]), bis: langDatum(tage[tage.length - 1]) })}
                </div>
              </div>
              <div className="tp-druck__meta">{gedruckt}</div>
            </div>
          </th>
        </tr>
        <tr className="tp-druck__kopfzeile">
          <th className="tp-druck__person tp-druck__person--kopf">{t("person_gewerk")}</th>
          {kopfTage((d) => {
            const feiertag = frei.get(d);
            return (
              <div key={d} className={`tp-druck__tag${art(d)}`}>
                <b>{kurzTag(d)}</b> {kurzDatum(d)}
                {feiertag && feiertag !== t("wochenende") && <span className="tp-druck__feiertag">{feiertag}</span>}
              </div>
            );
          })}
        </tr>
        <tr className="tp-druck__infozeile">
          <th className="tp-druck__person tp-druck__person--kopf">{t("druck_tagesinfo")}</th>
          {kopfTage((d) => <div key={d} className={`tp-druck__info${art(d)}`}>{infos.get(d) ?? ""}</div>)}
        </tr>
        {tagesfreigaben && (
          <tr className="tp-druck__infozeile">
            <th className="tp-druck__person tp-druck__person--kopf">{freigabeName}</th>
            {kopfTage((d) => {
              const f = tagesfreigaben.get(d);
              return (
                <div key={d} className={`tp-druck__info${art(d)}`}>
                  {f?.name || t("freigabe_keine")}{f?.name && f.von ? ` · ${f.von}` : ""}
                </div>
              );
            })}
          </tr>
        )}
      </thead>
      <tfoot>
        <tr><td colSpan={2}><Legende /></td></tr>
      </tfoot>
      <tbody>
        {gruppen.flatMap((g) => [
          mitGruppen ? <tr key={`g${g.id}`} className="tp-druck__gruppe"><th colSpan={2}>{g.name}</th></tr> : null,
          ...g.personen.map((p) => (
            <Zeile key={p.id} person={p} tage={tage} vorlage={vorlage} art={art}
              eintraege={eintraegeJePerson.get(p.id) ?? LEER} konfliktTage={konfliktTageDerWoche(konflikte, p.id, tage)}
              aufgaben={aufgaben} projekte={projekte} gedimmt={gedimmt} />
          )),
        ])}
      </tbody>
    </table>
  );
}

function Zeile({ person, tage, vorlage, art, eintraege, konfliktTage, aufgaben, projekte, gedimmt }: {
  person: Person; tage: string[]; vorlage: React.CSSProperties; art: (d: string) => string; eintraege: Eintrag[];
  konfliktTage: Set<string>; aufgaben: Record<string, Aufgabe>; projekte: Record<string, Projekt>; gedimmt: (e: Eintrag) => boolean;
}) {
  const spuren = wochenSpuren(eintraege, tage);
  return (
    <tr className="tp-druck__zeile">
      <th className="tp-druck__person">
        <b>{person.name}</b>
        <span>
          {person.platzhalter ? t("platzhalter_kein_konto") : person.gewerke.join(" · ")}
          {person.archiviert ? ` · ${t("archiviert")}` : ""}
        </span>
      </th>
      <td className="tp-druck__tage">
        <div className="tp-druck__flaeche" style={vorlage}>
          <div className="tp-druck__zellen">
            {tage.map((d) => <div key={d} className={`tp-druck__zelle${art(d)}${konfliktTage.has(d) ? " tp-druck--konflikt" : ""}`} />)}
          </div>
          <div className="tp-druck__spuren">
            {spuren.map((spur, i) => spur.map(({ eintrag, position: pos }) => {
              const aufgabe = eintrag.art === "einteilung" ? aufgaben[eintrag.aufgabe_id] : undefined;
              const projekt = aufgabe ? projekte[aufgabe.projekt_id] : undefined;
              const titel = eintrag.art === "abwesenheit" ? t("abwesend") : eintrag.art === "freitext" ? eintrag.text : aufgabe?.titel ?? "…";
              const unter = aufgabe ? [projekt?.name, aufgabe.eltern].filter(Boolean).join(" › ") : "";
              const klassen = [
                "tp-druck__balken",
                eintrag.art === "abwesenheit" ? "tp-druck__balken--abwesend" : eintrag.art === "freitext" ? "tp-druck__balken--freitext" : `pf-${projekt?.farbe ?? "grau"}`,
                pos.linksAbgeschnitten ? "tp-druck__balken--links-offen" : "",
                pos.rechtsAbgeschnitten ? "tp-druck__balken--rechts-offen" : "",
                gedimmt(eintrag) ? "tp-druck__balken--gedimmt" : "",
              ].filter(Boolean).join(" ");
              return (
                <div key={`${eintrag.art}:${eintrag.id}`} className={klassen}
                  style={{ gridColumn: `${pos.start + 1} / ${pos.ende + 2}`, gridRow: i + 1 }}>
                  <span className="tp-druck__balkentitel">{titel}</span>
                  {unter && <span className="tp-druck__balkenunter">{unter}</span>}
                </div>
              );
            }))}
          </div>
        </div>
      </td>
    </tr>
  );
}

function Legende() {
  return (
    <div className="tp-druck__legende">
      <span><i className="tp-druck__muster--aufgabe pf-blau" />{t("druck_aufgabe")}</span>
      <span><i className="tp-druck__muster--abwesend" />{t("abwesend")}</span>
      <span><i className="tp-druck__muster--freitext" />{t("freitext")}</span>
      <span><i className="tp-druck__muster--frei" />{t("feiertag")}</span>
      <span><i className="tp-druck__muster--konflikt" />{t("doppelt_belegt")}</span>
    </div>
  );
}
