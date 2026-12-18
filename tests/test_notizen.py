"""Notizen: persönliche Notizen nur für die eigene Person, Gruppenordner nur für Freigegebene."""

import pytest

from kern.hilfen import TEXT_MAX_ZEICHEN
from notizen import markdown
from notizen.markdown import als_html, als_text
from notizen.models import Notiz, Ordner

from .conftest import BL, A, L, M, P, angemeldet

pytestmark = pytest.mark.django_db



@pytest.fixture
def ordner(konten):
    o = Ordner.objects.create(name="Bereich A intern", erstellt_von=konten[P].person)
    o.mitglieder.add(konten[P], konten[M], konten[L])
    return o


def speichern(client, **daten):
    return client.post("/notizen/speichern/", {"notiz": "", "ordner": "", "version": "", **daten}, HTTP_HX_REQUEST="true")


def test_persoenliche_notiz_sieht_nur_besitzer(konten):
    c = angemeldet(konten[M])
    antwort = speichern(c, titel="Einkauf", text="- Schrauben\n- **Kleber**")
    notiz = Notiz.objects.get()
    assert antwort.status_code == 200 and notiz.besitzer == konten[M].person and notiz.ordner is None
    assert antwort["HX-Replace-Url"] == f"/notizen/{notiz.pk}/"
    seite = c.get(f"/notizen/{notiz.pk}/").content.decode()
    assert "- **Kleber**</textarea>" in seite and 'data-format="markdown"' in seite  # im Editor als Markdown
    for rolle in (A, BL, P, L):
        assert angemeldet(konten[rolle]).get(f"/notizen/{notiz.pk}/").status_code == 403
        assert "Einkauf" not in angemeldet(konten[rolle]).get("/notizen/").content.decode()


def test_gruppenordner_nur_fuer_freigegebene(konten, ordner):
    notiz = Notiz.objects.create(ordner=ordner, titel="Aufzugsprüfung", text="Termin offen")
    for rolle in (P, M, L):
        assert angemeldet(konten[rolle]).get(f"/notizen/ordner/{ordner.pk}/").status_code == 200
        assert angemeldet(konten[rolle]).get(f"/notizen/{notiz.pk}/").status_code == 200
    # nicht freigegeben – die Bereichsleitung sieht ihn nicht
    assert angemeldet(konten[BL]).get(f"/notizen/ordner/{ordner.pk}/").status_code == 403
    assert angemeldet(konten[BL]).get(f"/notizen/{notiz.pk}/").status_code == 403
    # Admins sehen alle Gruppenordner (als Systemkonto stehen sie in keiner Mitgliederauswahl)
    assert angemeldet(konten[A]).get(f"/notizen/ordner/{ordner.pk}/").status_code == 200
    assert "Bereich A intern" in angemeldet(konten[A]).get("/notizen/").content.decode()


def test_schreiben_ab_mitarbeiter(konten, ordner):
    assert speichern(angemeldet(konten[M]), ordner=ordner.pk, titel="A", text="").status_code == 200
    assert speichern(angemeldet(konten[L]), ordner=ordner.pk, titel="B", text="").status_code == 403
    assert list(ordner.notizen.values_list("titel", flat=True)) == ["A"]
    notiz = ordner.notizen.get()
    antwort = speichern(angemeldet(konten[L]), notiz=notiz.pk, version=notiz.version, titel="A", text="geändert")
    assert antwort.status_code == 403
    # Lesend sieht nur die Anzeige, ohne Eingabefelder; der Editor dient nur der Live-Anzeige
    seite = angemeldet(konten[L]).get(f"/notizen/{notiz.pk}/").content.decode()
    assert 'id="notiz-titel-eingabe"' not in seite and 'id="notiz-html"' in seite
    assert '<textarea id="notiz-text" hidden readonly' in seite
    assert angemeldet(konten[L]).get(f"/notizen/neu/?ordner={ordner.pk}").status_code == 403



# --- Rechte als Funktion (notizen.rechte) ---

@pytest.mark.parametrize("rolle, lesen, schreiben, verwalten", [
    (A, True, True, True),      # Admin: alle Gruppenordner, auch ohne Mitgliedschaft
    (BL, False, False, False),  # nicht Mitglied: sieht den Ordner nicht, darf ihn also auch nicht ändern
    (P, True, True, True),
    (M, True, True, True),      # Mitarbeiter:in: alle Ordner, die ihr freigegeben sind
    (L, True, False, False),
])
def test_ordnerrechte_je_rolle(konten, ordner, rolle, lesen, schreiben, verwalten):
    from notizen import rechte

    konto = konten[rolle]
    assert rechte.darf_ordner_lesen(konto, ordner) is lesen
    assert rechte.darf_ordner_schreiben(konto, ordner) is schreiben
    assert rechte.darf_ordner_verwalten(konto, ordner) is verwalten
    assert (ordner in rechte.sichtbare_ordner(konto)) is lesen
    notiz = Notiz.objects.create(ordner=ordner, titel="Gruppe", text="")
    assert rechte.darf_notiz_lesen(konto, notiz) is lesen
    assert rechte.darf_notiz_schreiben(konto, notiz) is schreiben


def test_ordnerrechte_ohne_mitgliedschaft_und_inaktiv(konten, ordner):
    from notizen import rechte

    ordner.mitglieder.remove(konten[P])
    assert not rechte.darf_ordner_verwalten(konten[P], ordner)
    assert not rechte.darf_ordner_lesen(konten[P], ordner)
    assert rechte.darf_ordner_anlegen(konten[P]) and rechte.darf_ordner_anlegen(konten[M])
    assert not rechte.darf_ordner_anlegen(konten[L])
    # Deaktiviert: nichts mehr, auch nicht im eigenen Ordner
    konten[M].person.archivieren()
    konten[M].refresh_from_db()
    assert not rechte.darf_ordner_lesen(konten[M], ordner)
    assert not rechte.sichtbare_ordner(konten[M]).exists()


@pytest.mark.parametrize("rolle", [A, BL, P, M, L])
def test_persoenliche_notiz_nur_fuer_besitzer_als_funktion(konten, rolle):
    from notizen import rechte

    notiz = Notiz.objects.create(besitzer=konten[M].person, titel="Meine", text="")
    eigen = rolle == M
    assert rechte.darf_notiz_lesen(konten[rolle], notiz) is eigen
    assert rechte.darf_notiz_schreiben(konten[rolle], notiz) is eigen


# --- Schreibzugriffe auf Fremdes über HTTP: 403 und nichts geändert ---

@pytest.fixture
def fremde_notiz(konten):
    return Notiz.objects.create(besitzer=konten[M].person, titel="Einkauf", text="Schrauben")


@pytest.mark.parametrize("rolle", [A, BL, P, L])
def test_fremde_persoenliche_notiz_nicht_aenderbar(konten, fremde_notiz, rolle, settings, tmp_path):
    from django.core.files.uploadedfile import SimpleUploadedFile

    from notizen.models import NotizAnhang

    settings.MEDIA_ROOT = tmp_path
    c = angemeldet(konten[rolle])
    antwort = speichern(c, notiz=fremde_notiz.pk, version=fremde_notiz.version, titel="Übernommen", text="weg")
    assert antwort.status_code == 403
    assert c.post(f"/notizen/{fremde_notiz.pk}/loeschen/").status_code == 403
    datei = SimpleUploadedFile("liste.txt", b"x", content_type="text/plain")
    assert c.post(f"/notizen/{fremde_notiz.pk}/anhaenge/", {"datei": datei}).status_code == 403
    fremde_notiz.refresh_from_db()
    assert (fremde_notiz.titel, fremde_notiz.text, fremde_notiz.version) == ("Einkauf", "Schrauben", 1)
    assert not NotizAnhang.objects.exists() and not list(tmp_path.rglob("*"))


def test_neue_notiz_in_nicht_freigegebenem_ordner_abgewiesen(konten, ordner):
    # Bereichsleitung ist nicht Mitglied, Lesend darf nicht schreiben
    for rolle in (BL, L):
        assert speichern(angemeldet(konten[rolle]), ordner=ordner.pk, titel="Hinein", text="").status_code == 403
        assert angemeldet(konten[rolle]).get(f"/notizen/neu/?ordner={ordner.pk}").status_code == 403
    assert not Notiz.objects.exists()


@pytest.mark.parametrize("rolle", [BL, P, M])
def test_ordner_verwalten_ohne_mitgliedschaft_abgewiesen(konten, ordner, rolle):
    """Bereichsleitung, Planer:in und Mitarbeiter:in dürfen Ordner anlegen, fremde aber weder ändern noch löschen."""
    ordner.mitglieder.remove(konten[P], konten[M])
    c = angemeldet(konten[rolle])
    assert c.get(f"/notizen/ordner/{ordner.pk}/bearbeiten/").status_code == 403
    antwort = c.post(f"/notizen/ordner/{ordner.pk}/bearbeiten/", {"name": "Übernommen", "mitglieder": [konten[rolle].pk]})
    assert antwort.status_code == 403
    assert c.post(f"/notizen/ordner/{ordner.pk}/loeschen/").status_code == 403
    ordner.refresh_from_db()
    assert ordner.name == "Bereich A intern"
    assert set(ordner.mitglieder.all()) == {konten[L]}


def ordnerspalte(client, adresse):
    return client.get(adresse).content.decode().split("data-notizbaum", 1)[1].split("</nav>", 1)[0]


def test_ordnerspalte_als_baum_nur_mit_sichtbaren_notizen(konten, ordner):
    """Die Spalte zeigt die Titel aller Notizen je Ordner – aber nur, was man öffnen darf."""
    Notiz.objects.create(besitzer=konten[A].person, titel="Zettel Admin")
    Notiz.objects.create(besitzer=konten[M].person, titel="Geheim Mitarbeiter")
    gruppe_b = Notiz.objects.create(ordner=ordner, titel="b Bericht")
    Notiz.objects.create(ordner=ordner, titel="A Ablage")
    gesperrt = Ordner.objects.create(name="Nur Bereichsleitung", erstellt_von=konten[BL].person)
    gesperrt.mitglieder.add(konten[BL])
    Notiz.objects.create(ordner=gesperrt, titel="Personalplanung")

    spalte = ordnerspalte(angemeldet(konten[P]), f"/notizen/{gruppe_b.pk}/")
    assert "Geheim Mitarbeiter" not in spalte and "Zettel Admin" not in spalte and "Personalplanung" not in spalte
    assert spalte.index("A Ablage") < spalte.index("b Bericht")  # alphabetisch, unabhängig von Groß/klein
    assert f'href="/notizen/{gruppe_b.pk}/" aria-current="page"' in spalte
    assert f'aria-controls="notizbaum-{ordner.pk}"' in spalte
    # aufgeklappt ist der Ordner der geöffneten Notiz, nicht die persönlichen Notizen
    assert f'aria-expanded="true" aria-controls="notizbaum-{ordner.pk}"' in spalte
    assert 'aria-expanded="false" aria-controls="notizbaum-persoenlich"' in spalte

    # Admin sieht alle Gruppenordner, aber keine fremden persönlichen Notizen
    spalte = ordnerspalte(angemeldet(konten[A]), "/notizen/")
    assert "Zettel Admin" in spalte and "Personalplanung" in spalte and "A Ablage" in spalte
    assert "Geheim Mitarbeiter" not in spalte
    # leerer Ordner
    leer = ordnerspalte(angemeldet(konten[BL]), "/notizen/")
    assert "Noch keine Notizen." in leer.split('id="notizbaum-persoenlich"', 1)[1].split("</ul>", 1)[0]


def test_ordnerspalte_nach_dem_speichern_aktuell(konten, ordner):
    """Neuer oder geänderter Titel erscheint nach dem Speichern in der Spalte (hx-swap-oob)."""
    c = angemeldet(konten[M])
    antwort = speichern(c, ordner=ordner.pk, titel="Neue Notiz im Ordner", text="").content.decode()
    notiz = ordner.notizen.get()
    assert f'id="notizbaum-{ordner.pk}" class="notiz-ordner__notizen" hx-swap-oob="true"' in antwort
    assert f'href="/notizen/{notiz.pk}/" aria-current="page"><span class="zelle-text">Neue Notiz im Ordner' in antwort
    antwort = speichern(c, notiz=notiz.pk, version=notiz.version, titel="Umbenannt", text="").content.decode()
    assert "Umbenannt" in antwort and 'id="notizbaum-persoenlich"' not in antwort


def test_ordner_verwalten_ab_mitarbeiter(konten, ordner):
    c = angemeldet(konten[L])
    assert c.get("/notizen/ordner/neu/").status_code == 403
    assert c.post("/notizen/ordner/neu/", {"name": "Lesend", "mitglieder": [konten[L].pk]}).status_code == 403
    assert c.get(f"/notizen/ordner/{ordner.pk}/bearbeiten/").status_code == 403
    assert c.post(f"/notizen/ordner/{ordner.pk}/loeschen/").status_code == 403
    assert not Ordner.objects.filter(name="Lesend").exists() and Ordner.objects.filter(pk=ordner.pk).exists()
    assert "/notizen/ordner/neu/" not in c.get("/notizen/").content.decode()
    # Mitarbeiter:in legt an; das eigene Konto ist vorausgewählt
    c = angemeldet(konten[M])
    assert 'href="/notizen/ordner/neu/"' in c.get("/notizen/").content.decode()
    assert c.get("/notizen/ordner/neu/").status_code == 200
    antwort = c.post("/notizen/ordner/neu/", {"name": "Firma", "mitglieder": [konten[M].pk, konten[BL].pk]})
    neu = Ordner.objects.get(name="Firma")
    assert antwort.status_code == 302 and set(neu.mitglieder.all()) == {konten[M], konten[BL]}
    assert neu.erstellt_von == konten[M].person
    # ... und verwaltet jeden Ordner, der ihr freigegeben ist, auch einen von Planer:in angelegten
    assert c.get(f"/notizen/ordner/{ordner.pk}/bearbeiten/").status_code == 200
    antwort = c.post(f"/notizen/ordner/{ordner.pk}/bearbeiten/",
                     {"name": "Umbenannt", "mitglieder": [konten[M].pk, konten[BL].pk]})
    ordner.refresh_from_db()
    assert antwort.status_code == 302 and ordner.name == "Umbenannt"
    assert set(ordner.mitglieder.all()) == {konten[M], konten[BL]}
    assert c.post(f"/notizen/ordner/{ordner.pk}/loeschen/").status_code == 302
    assert not Ordner.objects.filter(pk=ordner.pk).exists()


@pytest.mark.parametrize("rolle", [M, P])
def test_wer_anlegt_ist_immer_mitglied(konten, rolle):
    """Auch ohne Häkchen beim eigenen Konto sperrt sich niemand aus dem neuen Ordner aus."""
    c = angemeldet(konten[rolle])
    antwort = c.post("/notizen/ordner/neu/", {"name": "Ohne mich", "mitglieder": [konten[BL].pk]})
    neu = Ordner.objects.get(name="Ohne mich")
    assert antwort.status_code == 302 and antwort["Location"] == f"/notizen/ordner/{neu.pk}/"
    assert set(neu.mitglieder.all()) == {konten[rolle], konten[BL]}
    # Beim Bearbeiten darf man sich dagegen selbst austragen, nach einer Rückfrage (#140)
    antwort = c.post(f"/notizen/ordner/{neu.pk}/bearbeiten/", {"name": "Ohne mich", "mitglieder": [konten[BL].pk]})
    assert antwort.status_code == 200 and "Sie sehen den Ordner danach nicht mehr." in antwort.content.decode()
    assert set(neu.mitglieder.all()) == {konten[rolle], konten[BL]}  # noch nichts gespeichert
    antwort = c.post(f"/notizen/ordner/{neu.pk}/bearbeiten/",
                     {"name": "Ohne mich", "mitglieder": [konten[BL].pk], "ohne_mich": "1"})
    assert antwort["Location"] == "/notizen/" and set(neu.mitglieder.all()) == {konten[BL]}


# --- Freigabe nicht auf niemanden reduzieren (#140) ---

MELDUNG = "Mindestens eine Person, die den Ordner verwalten darf, muss Zugriff behalten."


def ordner_speichern(konto, ordner, **daten):
    return angemeldet(konto).post(f"/notizen/ordner/{ordner.pk}/bearbeiten/", {"name": ordner.name, **daten})


@pytest.mark.parametrize("daten", [
    {},  # niemand mehr
    {"mitglieder_nur_lesend": True},  # nur Lesende
    {"leerer_bereich": True},  # nur ein Bereich ohne Personen
])
def test_freigabe_ohne_verwaltende_abgewiesen(konten, ordner, bereich_b, daten):
    from .conftest import nichts_geaendert

    post = {}
    if daten.get("mitglieder_nur_lesend"):
        post["mitglieder"] = [konten[L].pk]
    if daten.get("leerer_bereich"):
        post["bereiche"] = [bereich_b.pk]
    vorher = set(ordner.mitglieder.all())
    with nichts_geaendert(ordner):
        antwort = ordner_speichern(konten[M], ordner, **post)
    assert antwort.status_code == 200 and MELDUNG in antwort.content.decode()
    assert set(ordner.mitglieder.all()) == vorher and not ordner.bereiche.exists()


def test_admin_zaehlt_nicht_als_verwaltend(konten, ordner):
    antwort = ordner_speichern(konten[M], ordner, mitglieder=[konten[A].pk])
    assert antwort.status_code == 200 and MELDUNG in antwort.content.decode()


def test_archivierte_person_zaehlt_nicht(konten, ordner):
    ordner.mitglieder.add(konten[BL])
    konten[BL].person.archivieren()
    antwort = ordner_speichern(konten[M], ordner, mitglieder=[konten[BL].pk, konten[L].pk])
    assert antwort.status_code == 200 and MELDUNG in antwort.content.decode()


def test_bereich_mit_mitarbeiterin_reicht(konten, ordner, bereich_a):
    """Alle Konten der Fixture sind im Bereich A; die Mitarbeiter:in bleibt über den Bereich, auch ohne Häkchen."""
    antwort = ordner_speichern(konten[M], ordner, bereiche=[bereich_a.pk])
    assert antwort.status_code == 302 and set(ordner.bereiche.all()) == {bereich_a}
    assert not ordner.mitglieder.exists()


def test_bereich_nur_mit_lesenden_reicht_nicht(konten, ordner, bereich_b):
    from .conftest import konto_anlegen

    konto_anlegen("Person 12", bereich_b, "lesend")
    antwort = ordner_speichern(konten[M], ordner, bereiche=[bereich_b.pk])
    assert antwort.status_code == 200 and MELDUNG in antwort.content.decode()


def test_sich_selbst_austragen_andere_bleiben(konten, ordner):
    antwort = ordner_speichern(konten[M], ordner, mitglieder=[konten[P].pk], ohne_mich="1")
    assert antwort.status_code == 302 and antwort["Location"] == "/notizen/"
    assert set(ordner.mitglieder.all()) == {konten[P]}


def test_ohne_rueckfrage_wenn_der_bereich_bleibt(konten, ordner, bereich_a):
    antwort = ordner_speichern(konten[M], ordner, mitglieder=[konten[P].pk], bereiche=[bereich_a.pk])
    assert antwort.status_code == 302 and antwort["Location"] == f"/notizen/ordner/{ordner.pk}/"


def test_gleichzeitig_bearbeitet(konten, ordner):
    notiz = Notiz.objects.create(ordner=ordner, titel="Liste", text="alt")
    c = angemeldet(konten[M])
    # Mehrmals hintereinander mit der jeweils neuen Version: kein falscher Konflikt
    assert speichern(c, notiz=notiz.pk, version=1, titel="Liste", text="neu").status_code == 200
    antwort = speichern(c, notiz=notiz.pk, version=2, titel="Liste", text="neuer")
    assert 'name="version" value="3"' in antwort.content.decode()  # Version für das nächste Speichern
    # Die andere Person speichert mit veralteter Version: nichts wird überschrieben, Hinweis mit aktueller Fassung
    antwort = speichern(angemeldet(konten[P]), notiz=notiz.pk, version=1, titel="Liste", text="veraltet")
    inhalt = antwort.content.decode()
    assert antwort.status_code == 200 and antwort["HX-Retarget"] == "#notiz-konflikt" and "inzwischen" in inhalt
    assert "neuer" in inhalt and 'hx-vals=\'{"version": "3"}\'' in inhalt  # „Meine Fassung speichern“
    notiz.refresh_from_db()
    assert notiz.text == "neuer" and notiz.version == 3


def test_titel_ist_pflicht_und_alte_bearbeiten_seite_leitet_weiter(konten, ordner):
    notiz = Notiz.objects.create(ordner=ordner, titel="Liste", text="alt")
    c = angemeldet(konten[M])
    antwort = speichern(c, notiz=notiz.pk, version=1, titel="  ", text="neu")
    assert antwort["HX-Retarget"] == "#notiz-titel" and "Titel" in antwort.content.decode()
    notiz.refresh_from_db()
    assert (notiz.titel, notiz.text, notiz.version) == ("Liste", "alt", 1)
    # Neue Notiz ohne Titel: es bleibt keine leere Notiz zurück
    speichern(c, ordner=ordner.pk, titel="", text="nur Text")
    assert ordner.notizen.count() == 1
    assert c.get(f"/notizen/neu/?ordner={ordner.pk}").status_code == 200


def test_markdown_ohne_html_und_skripte():
    html = als_html("# Titel\n<script>alert(1)</script>\n[x](javascript:alert(1)) *k* <b onclick=\"x()\">b</b>")
    assert "<h1>Titel</h1>" in html and "<em>k</em>" in html
    assert "<script" not in html and "javascript:" not in html and "onclick" not in html


def test_markdown_aus_dem_editor():
    """So schreibt der Editor: Umbruch als „  \\n“, Tilde maskiert, Tabellen als Pipes."""
    html = als_html("## Messung\n\nca. \\~5 cm  \nzweite Zeile\n\n| A   | B   |\n| --- | --- |\n| 1   | 2   |")
    assert "<h2>Messung</h2>" in html and "ca. ~5 cm<br" in html and "\\" not in html
    assert html.count("<br") == 1 and "<table>" in html and "<td>1</td>" in html


def test_vorschau_ohne_markdown_zeichen():
    assert als_text("## Themen\n1. Boden **fertig**\n2. Material\n\n> Montag 8:00") == \
        "Themen · Boden fertig · Material · Montag 8:00"
    assert als_text("| Person | Termin |\n| --- | --- |\n| Person 01 | Di 9:00 |") == "Person Termin · Person 01 Di 9:00"
    assert als_text("A & B <script>x</script>") == "A & B"


def test_anhaenge_an_notizen(konten, ordner, settings, tmp_path, django_capture_on_commit_callbacks):
    from django.core.files.uploadedfile import SimpleUploadedFile

    from notizen.models import NotizAnhang

    settings.MEDIA_ROOT = tmp_path
    notiz = Notiz.objects.create(ordner=ordner, titel="Fotos Halle", text="")
    from io import BytesIO

    from PIL import Image

    puffer = BytesIO()
    Image.new("RGB", (4, 4)).save(puffer, "JPEG")  # echtes Bild: die Vorschau prüft die Dateibytes
    bild = SimpleUploadedFile("halle.jpg", puffer.getvalue(), content_type="image/jpeg")
    assert angemeldet(konten[L]).post(f"/notizen/{notiz.pk}/anhaenge/", {"datei": bild}).status_code == 403  # nur lesen
    bild.seek(0)
    assert angemeldet(konten[M]).post(f"/notizen/{notiz.pk}/anhaenge/", {"datei": bild}).status_code == 302
    anhang = NotizAnhang.objects.get()
    seite = angemeldet(konten[L]).get(f"/notizen/{notiz.pk}/").content.decode()
    assert f'<img src="/notizen/anhaenge/{anhang.pk}/"' in seite and 'target="_blank"' in seite
    assert angemeldet(konten[L]).get(f"/notizen/anhaenge/{anhang.pk}/").status_code == 200
    assert angemeldet(konten[BL]).get(f"/notizen/anhaenge/{anhang.pk}/").status_code == 403  # Ordner nicht freigegeben
    assert angemeldet(konten[A]).get(f"/notizen/anhaenge/{anhang.pk}/").status_code == 200  # Admin sieht alle Gruppenordner
    assert angemeldet(konten[L]).post(f"/notizen/anhaenge/{anhang.pk}/loeschen/").status_code == 403
    with django_capture_on_commit_callbacks(execute=True):  # Dateien erst nach dem Löschen in der Datenbank
        assert angemeldet(konten[M]).post(f"/notizen/{notiz.pk}/loeschen/").status_code == 302
    assert not NotizAnhang.objects.exists() and not list(tmp_path.rglob("*.jpg"))


def test_beispiel_notizen(konten, settings):
    from django.core.management import call_command

    settings.TEAMPLANER_DEMO = True
    call_command("demodaten", "--notizen", verbosity=0)
    assert Notiz.objects.filter(besitzer=konten[P].person).exists()  # Person 05
    assert Ordner.objects.filter(mitglieder=konten[A]).exists()  # Person 90 in der Leitungsrunde


def test_zu_langer_text_wird_abgelehnt(konten):
    c = angemeldet(konten[M])
    assert speichern(c, titel="Lang", text="a" * (TEXT_MAX_ZEICHEN + 1)).status_code == 400
    assert not Notiz.objects.exists()
    assert speichern(c, titel="Lang", text="a" * TEXT_MAX_ZEICHEN).status_code == 200


AUFWENDIG = ["[" * 30000, "`" * 30000, "<a " * 20000, "-\n" * 40000, "a\n: b\n" * 1000]


@pytest.mark.parametrize("muster", AUFWENDIG)
def test_aufwendiges_markdown_bricht_nach_frist_ab(muster, monkeypatch):
    """Python-Markdown braucht für solche Texte viele Sekunden bis Minuten; dann erscheint der Text unformatiert.
    Mit kurzer Frist, damit der Test nicht an der Wanduhr eines ausgelasteten Rechners hängt."""
    import time

    monkeypatch.setattr(markdown, "FRIST_ANZEIGE", 0.05)
    monkeypatch.setattr(markdown, "FRIST_AUSZUG", 0.05)
    beginn = time.monotonic()
    ausgabe = als_html(muster)
    assert time.monotonic() - beginn < 2  # ohne Abbruch: viele Sekunden
    assert ausgabe.startswith("<p>") and "<a " not in ausgabe
    als_text(muster)  # Vorschau ebenfalls befristet


def test_aufwendiges_markdown_mit_echter_frist():
    """Einmal mit der Frist des Betriebs, großzügiger Puffer für langsame Runner."""
    import time

    beginn = time.monotonic()
    assert als_html(AUFWENDIG[0]).startswith("<p>[[[")
    assert time.monotonic() - beginn < markdown.FRIST_ANZEIGE + 5


def test_frist_stoert_gewoehnliche_notizen_nicht():
    text = "# Titel\n\nAbsatz mit **fett** und [Link](https://example.org).\n\n- eins\n- zwei\n\n" * 300
    assert als_html(text).count("<h1>") == 300
    assert als_text(text).startswith("Titel · Absatz mit fett und Link. · eins · zwei")


def test_ordneransicht_freigabe_als_avatare_und_liste_mit_kopf(konten, ordner):
    Notiz.objects.create(ordner=ordner, titel="Prüfplan", text="Hydraulik", erstellt_von=konten[P].person)
    seite = angemeldet(konten[P]).get(f"/notizen/ordner/{ordner.pk}/").content.decode()
    assert 'role="group" aria-label="Freigegeben für"' in seite
    for konto in (konten[P], konten[M], konten[L]):
        name = konto.person.anzeigename
        assert f'class="anwesend" tabindex="0" role="img" aria-label="{name}" data-name="{name}"' in seite
    assert 'class="liste__kopf notizliste__kopf"' in seite and ">Geändert<" in seite
    assert 'aria-label="Ordner bearbeiten"' in seite and 'aria-label="Neue Notiz"' in seite
    # Schmale Bildschirme: Personen hinter dem Symbol mit Anzahl, beim Antippen als Liste mit Namen
    assert '<details class="notizen__freigabe--schmal aufklappfeld">' in seite
    assert '<span class="mono">3</span></summary>' in seite


def test_avatarstapel_fasst_ab_sechs_personen_zusammen(bereich_a):
    from kern.models import Person
    from kern.templatetags.teamplaner import avatarstapel

    personen = [Person.objects.create(anzeigename=f"Person 3{i}", bereich=bereich_a) for i in range(6)]
    html = avatarstapel(personen)
    assert html.count('class="anwesend"') == 5 and ">+2</span>" in html
    assert 'data-name="Person 34, Person 35"' in html and "title=" not in html
    assert avatarstapel(personen[:5]).count('class="anwesend"') == 5 and "+" not in avatarstapel(personen[:5])
