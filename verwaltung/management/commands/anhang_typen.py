"""Inhaltstyp von Anhängen neu bestimmen, die als Download gespeichert sind (``application/octet-stream``),
etwa JPEG-Fotos mit Multi-Picture-Segment, die ältere Versionen nicht als Bild erkannt haben. Der Typ kommt
wie beim Hochladen aus den Dateibytes (``zusammenarbeit.anhaenge.dateityp``); ist es ein PDF, wird die
Vorschau der ersten Seite gleich miterzeugt. Lässt sich gefahrlos mehrfach ausführen.

    sudo teamplaner verwalten anhang_typen
"""

from django.core.management.base import BaseCommand

from notizen.models import NotizAnhang
from zusammenarbeit import pdf_vorschau
from zusammenarbeit.anhaenge import dateityp
from zusammenarbeit.models import Anhang

UNBEKANNT = "application/octet-stream"


class Command(BaseCommand):
    help = "Bestimmt den Inhaltstyp von Anhängen ohne Vorschau neu (Aufgaben und Notizen)."

    def handle(self, *args, **o):
        for bereich, modell in (("Aufgaben", Anhang), ("Notizen", NotizAnhang)):
            korrigiert = vorschauen = fehlt = 0
            for anhang in modell.objects.filter(content_type=UNBEKANNT).order_by("pk").iterator():
                try:
                    with anhang.datei.open("rb") as datei:
                        typ = dateityp(datei, angabe=UNBEKANNT)
                except OSError:
                    fehlt += 1
                    continue
                if typ == UNBEKANNT:
                    continue
                anhang.content_type = typ
                anhang.save(update_fields=["content_type"])
                korrigiert += 1
                if not anhang.vorschau and pdf_vorschau.nachtragen(anhang):
                    vorschauen += 1
            self.stdout.write(f"{bereich}: {korrigiert} Anhänge korrigiert, {vorschauen} PDF-Vorschauen erzeugt, "
                              f"{fehlt} Dateien fehlen")
