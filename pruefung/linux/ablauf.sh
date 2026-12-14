#!/usr/bin/env bash
# Läuft als root im Probeserver (pruefen.sh): die Schritte aus docs/installation-linux.md,
# danach Proben für Webserver, Live-Verbindung, Update, Rücksprung, defektes Update, Wiederherstellung,
# Wechsel der Python-Version durch ein Upgrade der Distribution (neu-aufbauen).
# Beide auf Ubuntu 24.04: ubuntu-nginx mit den Standardpfaden, ubuntu-apache mit eigenen Pfaden für
# Konfiguration, Programm, Daten, Sicherungen.
#   ablauf.sh ubuntu-nginx|ubuntu-apache [nach-neustart]
#   ablauf.sh ubuntu-nginx von-release   frischer Server: letztes Release installieren, mit Daten auf den
#                                        aktuellen Stand (99.0.0) aktualisieren, zurück, wieder aktualisieren
set -euo pipefail
ART=$1
PHASE=${2:-voll}
DOMAIN=teamplaner.test
P=/root/pakete
DBPASS=probe-db-passwort-2026
DEMO=Teamplaner-Demo-2026  # wie DEMO_PASSWORT in verwaltung/management/commands/demodaten.py
# Gehärteter Server (CIS): root arbeitet mit umask 0077, das Archiv wird wie von einem Benutzer mit
# dieser umask entpackt (Dateien 600, Verzeichnisse 700)
umask 0077
# Python vor dem Upgrade der Distribution (Schritt 12) und danach. Ubuntu 24.04 hat nur 3.12 im
# Paketarchiv: für die alte Version steht eine Kopie des Interpreters unter /usr/local/bin.
ALT_PYTHON=/usr/local/bin/python3.12 NEU_PYTHON=/usr/bin/python3.12
if [[ $ART == ubuntu-apache ]]; then
  KONF=/srv/tp/konfig/teamplaner.env PROG=/srv/tp/programm DAT=/srv/tp/daten SICH=/srv/tp/sicherungen
else
  KONF=/etc/teamplaner/teamplaner.env PROG=/opt/teamplaner DAT=/var/lib/teamplaner SICH=/var/backups/teamplaner
fi

schritt() { printf '\n######## %s: %s\n' "$ART" "$*"; }
pruefe() { if eval "$2" >/dev/null 2>&1; then echo "  OK      $1"; else echo "  FEHLER  $1"; exit 1; fi; }
https() { curl -sk --resolve "$DOMAIN:443:127.0.0.1" "$@"; }
code() { https -o /dev/null -w '%{http_code}' "https://$DOMAIN$1"; }
sql() { runuser -u postgres -- psql -X -At -d teamplaner -c "$1"; }
version() { basename "$(readlink "$PROG/aktuell")"; }
pfad_in_konfig() { sed -i "s|^$1=.*|$1=$2|" "$KONF"; }
spalte_probe() { sql "select count(*) from information_schema.columns where table_name='kern_bereich' and column_name='probe'"; }
probebereich() { sql "select count(*) from kern_bereich where name='Probebereich'"; }
aufgaben() { sql "select count(*) from projekte_aufgabe"; }
python_von() { readlink -f "$PROG/versionen/$1/venv/bin/python"; }
lesbar() {  # alles unter der aktuellen Version für den Dienstbenutzer lesbar, Verzeichnisse betretbar
  local f
  f="$(cd / && runuser -u teamplaner -- find "$PROG/aktuell/" ! -readable -print -quit)" && [[ -z $f ]]
}

datenbank_anlegen() {
  runuser -u postgres -- psql -q -c "CREATE ROLE teamplaner LOGIN PASSWORD '$DBPASS'"
  runuser -u postgres -- psql -q -c "CREATE DATABASE teamplaner OWNER teamplaner ENCODING 'UTF8' TEMPLATE template0"
}
konfig_eintragen() {
  sed -i -e "s|^DJANGO_ALLOWED_HOSTS=.*|DJANGO_ALLOWED_HOSTS=$DOMAIN|" \
    -e "s|^DJANGO_CSRF_TRUSTED_ORIGINS=.*|DJANGO_CSRF_TRUSTED_ORIGINS=https://$DOMAIN|" \
    -e "s|^TEAMPLANER_ADRESSE=.*|TEAMPLANER_ADRESSE=https://$DOMAIN|" \
    -e "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$DBPASS|" "$KONF"
}
zertifikat_anlegen() {
  mkdir -p /etc/ssl/teamplaner
  openssl req -x509 -newkey rsa:2048 -nodes -days 30 -subj "/CN=$DOMAIN" \
    -keyout /etc/ssl/teamplaner/schluessel.pem -out /etc/ssl/teamplaner/zertifikat.pem 2>/dev/null
}
nginx_einrichten() {
  sed -e "s/teamplaner.example.org/$DOMAIN/g" -e "s|/opt/teamplaner/wartung|$PROG/wartung|g" "$PROG"/aktuell/betrieb/linux/nginx/teamplaner.conf \
    > /etc/nginx/sites-available/teamplaner.conf
  # Docker-Host ohne IPv6 (Kernel mit ipv6.disable=1): wie installation-linux.md die listen [::]-Zeilen entfernen
  if [[ ! -e /proc/net/if_inet6 ]]; then
    sed -i '/^[[:space:]]*listen \[::\]/d' /etc/nginx/sites-available/teamplaner.conf
    echo "  Hinweis ohne IPv6: listen [::] entfernt"
  fi
  ln -sf /etc/nginx/sites-available/teamplaner.conf /etc/nginx/sites-enabled/
  nginx -t 2>&1 | tail -n 1
  systemctl reload nginx
}
demodaten() {  # nur mit TEAMPLANER_DEMO=1; verwalten liest die Konfiguration, danach wieder wie im Betrieb
  echo TEAMPLANER_DEMO=1 >> "$KONF"
  teamplaner verwalten demodaten | tail -n 1
  sed -i '/^TEAMPLANER_DEMO=/d' "$KONF"
}
csrf() { awk '$6 == "csrftoken" { print $7 }' /tmp/jar; }
anmelden() {
  rm -f /tmp/jar
  https -c /tmp/jar -b /tmp/jar -o /dev/null "https://$DOMAIN/anmelden/"
  https -c /tmp/jar -b /tmp/jar -o /dev/null -e "https://$DOMAIN/anmelden/" \
    --data-urlencode "username=planer@example.test" --data-urlencode "password=$DEMO" \
    --data-urlencode "csrfmiddlewaretoken=$(csrf)" "https://$DOMAIN/anmelden/"
}
angemeldet() { grep -q sessionid /tmp/jar && [[ $(https -b /tmp/jar -o /dev/null -w "%{http_code}" "https://$DOMAIN/meine-aufgaben/") == 200 ]]; }
pdf_hochladen() {  # kleines PDF an eine Aufgabe anhängen, setzt ANHANG auf dessen ID
  local aufgabe
  aufgabe="$(sql "select min(id) from projekte_aufgabe")"
  cat > /tmp/probe.pdf <<'PDF'
%PDF-1.4
1 0 obj
<< /Type /Catalog /Pages 2 0 R >>
endobj
2 0 obj
<< /Type /Pages /Kids [3 0 R] /Count 1 >>
endobj
3 0 obj
<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> >>
endobj
4 0 obj
<< /Length 44 >>
stream
BT /F1 36 Tf 60 740 Td (Probe-Anhang) Tj ET 
endstream
endobj
trailer
<< /Root 1 0 R /Size 5 >>
%%EOF
PDF
  https -c /tmp/jar -b /tmp/jar -o /dev/null -e "https://$DOMAIN/projekte/" -F "datei=@/tmp/probe.pdf;type=application/pdf" \
    -F "csrfmiddlewaretoken=$(csrf)" "https://$DOMAIN/aufgaben/$aufgabe/anhaenge/"
  ANHANG="$(sql "select max(id) from zusammenarbeit_anhang where dateiname='probe.pdf'")"
}
anhang_unveraendert() { https -b /tmp/jar "https://$DOMAIN/anhaenge/$ANHANG/" | cmp -s - /tmp/probe.pdf; }
vorschau_da() {  # WebP über HTTPS ausgeliefert
  [[ $(https -b /tmp/jar -o /tmp/vorschau -w '%{http_code} %{content_type}' "https://$DOMAIN/anhaenge/$ANHANG/vorschau/") == "200 image/webp" ]] \
    && [[ $(head -c 4 /tmp/vorschau) == RIFF ]]
}

# Inhalt aller Tabellen in den Spalten, die das Release kennt: je Tabelle Zeilenzahl und Prüfsumme.
# Ohne Tabellen und Spalten, die sich im Betrieb, durch Migrationen oder durch die Probe selbst ändern.
datenspalten() {
  sql "select table_name || '|' || string_agg(quote_ident(column_name), ',' order by column_name)
       from information_schema.columns join information_schema.tables using (table_schema, table_name)
       where table_schema = 'public' and table_type = 'BASE TABLE'
         and table_name not in ('django_migrations', 'django_content_type', 'django_session', 'auth_permission', 'kern_protokolleintrag')
         and table_name not like 'axes\\_%'
         and (table_name, column_name) not in (('kern_konto', 'rolle'), ('kern_konto', 'last_login'),
                                               ('kern_konto', 'feier_animation'))
       group by table_name order by table_name"
}
datenstand() {
  local tabelle spalten
  while IFS='|' read -r tabelle spalten; do
    echo "$tabelle $(sql "select count(*), md5(coalesce(string_agg(z, E'\n' order by z), '')) from (select row($spalten)::text as z from $tabelle) as t" < /dev/null)"
  done < /tmp/datenspalten
}
daten_gleich() { datenstand > /tmp/stand-jetzt; diff /tmp/stand-vorher /tmp/stand-jetzt; }

if [[ $PHASE == von-release ]]; then
  ALT="$(cat "$P/release")"
  schritt "Release $ALT installieren"
  datenbank_anlegen
  cd /root && tar -xzf "$P/teamplaner-$ALT.tar.gz" --no-same-permissions && cd "teamplaner-$ALT"
  ./installieren.sh
  konfig_eintragen
  ./installieren.sh
  zertifikat_anlegen
  nginx_einrichten
  pruefe "Version $ALT aktiv und erreichbar" '[[ $(version) == "$ALT" && $(code /gesund/) == 200 ]]'

  schritt "Daten mit $ALT anlegen"
  demodaten
  anmelden
  pruefe "Anmeldung" 'angemeldet'
  pdf_hochladen
  pruefe "PDF-Anhang hochgeladen" '[[ -n $ANHANG ]] && anhang_unveraendert'
  # Admin, dessen Daten nach der Frist entfernt wurden (kern.0009_bereinigte_admins)
  sql "update kern_konto set rolle='admin', email='entfernt@konto.invalid', password='!probe' where email='lesend@example.test'"
  bereinigt() { sql "select rolle from kern_konto where email='entfernt@konto.invalid'"; }
  pruefe "bereinigtes Admin-Konto angelegt" '[[ $(bereinigt) == admin ]]'
  # Die Migration setzt es nur herab, wenn sie mit dem Update erstmals läuft (Releases vor 1.7.0)
  BEREINIGT_NACHHER="lesend"
  [[ $(sql "select count(*) from django_migrations where app='kern' and name='0009_bereinigte_admins'") == 0 ]] \
    || BEREINIGT_NACHHER="admin"
  datenspalten > /tmp/datenspalten
  datenstand > /tmp/stand-vorher
  pruefe "Datenstand von $(wc -l < /tmp/stand-vorher) Tabellen festgehalten" '[[ $(wc -l < /tmp/stand-vorher) -gt 20 ]]'
  MIGRATIONEN=$(sql "select count(*) from django_migrations")

  schritt "Update von $ALT auf den aktuellen Stand"
  teamplaner update "$P/teamplaner-99.0.0.tar.gz" --ja
  pruefe "Version 99.0.0 aktiv und erreichbar" '[[ $(version) == 99.0.0 && $(code /gesund/) == 200 ]]'
  echo "  neue Migrationen: $(($(sql "select count(*) from django_migrations") - MIGRATIONEN))"
  daten_gleich || { echo "  FEHLER  Daten nach dem Update verändert"; exit 1; }
  echo "  OK      Daten unverändert"
  pruefe "bereinigtes Admin-Konto: $BEREINIGT_NACHHER" '[[ $(bereinigt) == "$BEREINIGT_NACHHER" ]]'
  pruefe "Prüfung ohne Fehler" 'teamplaner pruefen'
  anmelden
  pruefe "Anmeldung nach dem Update" 'angemeldet'
  pruefe "Anhang von vor dem Update lesbar" 'anhang_unveraendert'

  schritt "Eintrag in neuen Tabellen, dann Rücksprung auf $ALT"
  # Nur in Tabellen, die das alte Release nicht kennt (/tmp/datenspalten): der Rücksprung entfernt sie samt
  # Inhalt. Einträge in Tabellen, die es schon gab, bleiben dagegen zu Recht erhalten.
  neue_tabelle() { [[ $(sql "select to_regclass('$1') is not null") == t ]] && ! grep -q "^$1|" /tmp/datenspalten; }
  if neue_tabelle kern_raum; then  # neu in 1.7.0
    sql "with r as (insert into kern_raum (name, sortierung) values ('Proberaum', 1) returning id)
         update projekte_aufgabe set raum_id = r.id from r where projekte_aufgabe.id = (select min(id) from projekte_aufgabe)"
  fi
  if neue_tabelle projekte_projekt_mitglieder_bereiche; then  # neu in 1.8.0
    sql "insert into projekte_projekt_mitglieder_bereiche (projekt_id, bereich_id)
         select (select min(id) from projekte_projekt), (select min(id) from kern_bereich)"
  fi
  teamplaner zurueck --ja | tee /tmp/zurueck.txt
  pruefe "ohne Einspielen der Sicherung" '! grep -q "lassen sich nicht automatisch" /tmp/zurueck.txt'
  pruefe "Version $ALT aktiv und erreichbar" '[[ $(version) == "$ALT" && $(code /gesund/) == 200 ]]'
  pruefe "alle neuen Migrationen zurückgenommen" '[[ $(sql "select count(*) from django_migrations") == "$MIGRATIONEN" ]]'
  datenspalten > /tmp/datenspalten-jetzt
  pruefe "Tabellen und Spalten wie vorher" 'cmp /tmp/datenspalten /tmp/datenspalten-jetzt'
  daten_gleich || { echo "  FEHLER  Daten nach dem Rücksprung verändert"; exit 1; }
  echo "  OK      Daten unverändert"
  anmelden
  pruefe "Anmeldung und Anhang nach dem Rücksprung" 'angemeldet && anhang_unveraendert'

  schritt "Erneutes Update"
  teamplaner update "$P/teamplaner-99.0.0.tar.gz" --ja | tail -n 3
  pruefe "Version 99.0.0 aktiv und erreichbar" '[[ $(version) == 99.0.0 && $(code /gesund/) == 200 ]]'
  daten_gleich || { echo "  FEHLER  Daten nach dem zweiten Update verändert"; exit 1; }
  echo "  OK      Daten unverändert"
  teamplaner verwalten pdf_vorschauen
  anmelden
  pruefe "Vorschau des älteren PDF-Anhangs nachgetragen" 'vorschau_da'
  pruefe "Prüfung ohne Fehler" 'teamplaner pruefen'
  printf '\n%s: ALLES OK\n' "$ART von $ALT"
  exit 0
fi

if [[ $PHASE == nach-neustart ]]; then
  schritt "nach dem Neustart"
  pruefe "Dienste und Timer laufen wieder" 'systemctl is-active teamplaner-web teamplaner-mailer teamplaner-sicherung.timer'
  for _ in $(seq 1 30); do [[ $(code /gesund/) == 200 ]] && break; sleep 2; done
  pruefe "über HTTPS erreichbar" '[[ $(code /gesund/) == 200 ]]'
  exit 0
fi

schritt "1 Datenbank (wie INSTALLATION.md)"
datenbank_anlegen
pruefe "PostgreSQL $(runuser -u postgres -- psql -XAt -c 'show server_version' | cut -d' ' -f1) bereit" 'sql "select 1"'

schritt "2 Tagora installieren (umask 0077, Python $ALT_PYTHON)"
install -m 0755 /usr/bin/python3.12 "$ALT_PYTHON"
export TEAMPLANER_PYTHON=$ALT_PYTHON
cd /root && tar -xzf "$P/teamplaner-0.1.0.tar.gz" --no-same-permissions && cd teamplaner-0.1.0
pruefe "Archiv nur für root lesbar entpackt" '[[ $(stat -c %a requirements.txt) == 600 ]]'
if [[ $ART == ubuntu-apache ]]; then
  # Wie ein vorab eingehängtes Laufwerk: leer bis auf lost+found, gehört root
  mkdir -p "$DAT/lost+found"
  TEAMPLANER_KONFIG=$KONF ./installieren.sh
else
  ./installieren.sh
fi
pruefe "Konfiguration angelegt (root:teamplaner 640)" '[[ $(stat -c "%U:%G %a" "$KONF") == "root:teamplaner 640" ]]'
pruefe "Geheimschlüssel erzeugt" '! grep -q "^DJANGO_SECRET_KEY=wird-bei" "$KONF"'
pruefe "ohne Datenbankpasswort keine Installation" '! ./installieren.sh'
konfig_eintragen
if [[ $ART == ubuntu-apache ]]; then
  pfad_in_konfig TEAMPLANER_PROGRAMM "$PROG"
  pfad_in_konfig TEAMPLANER_DATEN /srv
  pruefe "Systemverzeichnis als Datenpfad abgewiesen" '! ./installieren.sh'
  pfad_in_konfig TEAMPLANER_DATEN "$PROG/daten"
  pruefe "Daten im Programmverzeichnis abgewiesen" '! ./installieren.sh'
  pfad_in_konfig TEAMPLANER_DATEN "$DAT"
  pfad_in_konfig TEAMPLANER_SICHERUNGEN "$SICH"
  # /srv/tp ist mit umask 0077 entstanden (mkdir oben): für den Dienstbenutzer nicht betretbar
  pruefe "nicht betretbares Verzeichnis darüber gemeldet" '{ ./installieren.sh 2>&1 || true; } | grep -q "chmod o+x"'
  chmod 0755 /srv/tp
fi
# ubuntu-apache: zweiter Aufruf ohne TEAMPLANER_KONFIG, der Ort kommt aus dem ersten
./installieren.sh
pruefe "Version 0.1.0 aktiv" '[[ $(version) == 0.1.0 ]]'
if [[ $ART == ubuntu-apache ]]; then
  pruefe "nichts unter den Standardpfaden" '[[ ! -e /opt/teamplaner && ! -e /etc/teamplaner && ! -e /var/lib/teamplaner && ! -e /var/backups/teamplaner ]]'
  pruefe "eingehängtes Datenverzeichnis übernommen (teamplaner 750)" '[[ $(stat -c "%U:%G %a" "$DAT") == "teamplaner:teamplaner 750" ]]'
  pruefe "Verwaltungsbefehl kennt den Ort der Konfiguration" 'grep -qx "KONFIG=$KONF" /usr/local/sbin/teamplaner'
  pruefe "Dienste mit den eigenen Pfaden" '[[ $(systemctl show -p WorkingDirectory --value teamplaner-web) == "$PROG/aktuell" ]] && grep -qx "ReadWritePaths=$SICH" /etc/systemd/system/teamplaner-sicherung.service'
fi
pruefe "Dienste und Timer laufen" 'systemctl is-active teamplaner-web teamplaner-mailer teamplaner-sicherung.timer'
pruefe "Dienste laufen als teamplaner" '[[ $(ps -o user= -p "$(systemctl show -p MainPID --value teamplaner-web)") == teamplaner ]]'
pruefe "Programm für den Dienstbenutzer vollständig lesbar" 'lesbar'
pruefe "Code für den Dienstbenutzer schreibgeschützt" '! runuser -u teamplaner -- touch $PROG/aktuell/x'
pruefe "Python-Umgebung mit $ALT_PYTHON" '[[ $(python_von 0.1.0) == $(readlink -f "$ALT_PYTHON") ]]'
pruefe "erneutes installieren.sh verweist auf update" '{ ./installieren.sh 2>&1 || true; } | grep -q "bereits installiert"'
pruefe "teamplaner ohne sudo wird abgewiesen" '{ runuser -u nobody -- /usr/local/sbin/teamplaner status 2>&1 || true; } | grep -q "sudo"'

schritt "3 Webserver mit Zertifikat"
zertifikat_anlegen
if [[ $ART == ubuntu-nginx ]]; then
  nginx_einrichten
else
  sed -e "s/teamplaner.example.org/$DOMAIN/g" -e "s|/opt/teamplaner/wartung|$PROG/wartung|g" "$PROG"/aktuell/betrieb/linux/apache/teamplaner.conf \
    > /etc/apache2/sites-available/teamplaner.conf
  a2enmod -q ssl proxy proxy_http headers http2 >/dev/null
  a2ensite -q teamplaner >/dev/null
  apachectl configtest
  systemctl reload apache2
fi
pruefe "HTTPS /gesund/ 200" '[[ $(code /gesund/) == 200 ]]'
pruefe "Anmeldeseite" 'https "https://$DOMAIN/anmelden/" | grep -q "Tagora"'
CSS="$(https "https://$DOMAIN/anmelden/" | grep -o '/static/dist/main\.[^"]*\.css' | head -n 1)"
pruefe "Statische Dateien (gehasht) $CSS" '[[ -n $CSS && $(code "$CSS") == 200 ]]'
# Web-App: Service Worker für die ganze Seite, Manifest, Seite ohne Netz (kern.views)
pruefe "Service Worker /sw.js mit Scope /" 'https -D - -o /dev/null "https://$DOMAIN/sw.js" | grep -qi "^service-worker-allowed: /"'
pruefe "Service Worker mit Version" '! https "https://$DOMAIN/sw.js" | grep -q __TAGORA_VERSION__'
MANIFEST="$(https "https://$DOMAIN/anmelden/" | grep -o '/static/manifest\.[^"]*\.json' | head -n 1)"
pruefe "Manifest der Web-App $MANIFEST" '[[ -n $MANIFEST ]] && https "https://$DOMAIN$MANIFEST" | grep -q standalone'
pruefe "Seite ohne Netz /offline/" '[[ $(code /offline/) == 200 ]]'
pruefe "HTTP/2" '[[ $(https --http2 -o /dev/null -w "%{http_version}" "https://$DOMAIN/gesund/") == 2 ]]'
pruefe "http → https" '[[ $(curl -s -o /dev/null -w "%{http_code}" -H "Host: $DOMAIN" http://127.0.0.1/) == 301 ]]'
pruefe "HSTS gesetzt" 'https -I "https://$DOMAIN/anmelden/" | grep -qi "strict-transport-security"'
# Let's Encrypt per Webroot: „#acme “ in der Vorlage entfernen (installation-linux.md, Zertifikat)
mkdir -p /var/www/letsencrypt/.well-known/acme-challenge
echo acme-probe > /var/www/letsencrypt/.well-known/acme-challenge/probe
chmod -R a+rX /var/www/letsencrypt
if [[ $ART == ubuntu-nginx ]]; then
  sed -i 's/^\([[:space:]]*\)#acme /\1/' /etc/nginx/sites-available/teamplaner.conf
  nginx -t 2>&1 | tail -n 1
  systemctl reload nginx
else
  sed -i 's/^\([[:space:]]*\)#acme /\1/' /etc/apache2/sites-available/teamplaner.conf
  apachectl configtest
  systemctl reload apache2
fi
acme() { curl -sLk --resolve "$DOMAIN:80:127.0.0.1" --resolve "$DOMAIN:443:127.0.0.1" "http://$DOMAIN/.well-known/acme-challenge/probe"; }
# reload kehrt zurück, bevor die neuen Worker übernehmen
for _ in $(seq 1 10); do [[ $(acme) == acme-probe ]] && break; sleep 1; done
pruefe "Let's Encrypt: Prüfdatei über die Weiterleitung von Port 80 erreichbar" '[[ $(acme) == acme-probe ]]'
pruefe "übrige Anfragen weiter an die Anwendung" '[[ $(code /gesund/) == 200 ]]'

schritt "4 Konto, Demodaten, Anmeldung, Live-Verbindung"
demodaten
teamplaner konto-anlegen --email probe-admin@example.test --name "Person 91" --bereich Produktion \
  --rolle admin --adresse "https://$DOMAIN" | tail -n 1
runuser -u teamplaner -- sh -c "mkdir -p $DAT/medien/probe && echo hallo > $DAT/medien/probe/datei.txt"
AUFGABEN=$(aufgaben)
pruefe "Demodaten ($AUFGABEN Aufgaben)" '[[ $AUFGABEN -gt 0 ]]'
anmelden
pruefe "Anmeldung über HTTPS (Sitzungscookie Secure)" 'angemeldet'
timeout 6 curl -sk -N --resolve "$DOMAIN:443:127.0.0.1" -b /tmp/jar -D /tmp/sse-kopf -o /tmp/sse "https://$DOMAIN/api/planung/stream" || true
pruefe "Live-Verbindung kommt ungepuffert durch" 'grep -qi "text/event-stream" /tmp/sse-kopf && grep -q "verbunden" /tmp/sse'
pdf_hochladen
pruefe "PDF-Anhang hochgeladen" '[[ -n $ANHANG ]] && anhang_unveraendert'
pruefe "Vorschau der ersten Seite im Dienst erzeugt (systemd-Härtung, Speichergrenze)" 'vorschau_da'

schritt "5 Wartungsseite"
teamplaner stop
pruefe "503 mit Hinweis, solange die Anwendung steht" '[[ $(code /projekte/) == 503 ]] && https "https://$DOMAIN/projekte/" | grep -q "wird gerade aktualisiert"'
teamplaner start
pruefe "sofort wieder erreichbar" '[[ $(code /gesund/) == 200 ]]'

schritt "6 Sicherung, Status, Prüfung"
teamplaner sichern | tail -n 1
pruefe "Sicherung angelegt, nur für teamplaner lesbar" '[[ $(stat -c "%U %a" "$(ls -t $SICH/datenbank_*.dump | head -n 1)") == "teamplaner 600" ]]'
teamplaner status
teamplaner pruefen

schritt "7 Update auf 0.2.0"
mkdir -p /root/kaputt && cp "$P"/teamplaner-0.2.0.tar.gz* /root/kaputt/ && truncate -s -1000 /root/kaputt/teamplaner-0.2.0.tar.gz
pruefe "beschädigtes Archiv abgewiesen" '! teamplaner update /root/kaputt/teamplaner-0.2.0.tar.gz --ja'
teamplaner update "$P/teamplaner-0.2.0.tar.gz" --ja | tee /tmp/update.txt
pruefe "Prüfsumme kontrolliert" 'grep -q "Prüfsumme in Ordnung" /tmp/update.txt'
pruefe "Version 0.2.0 aktiv" '[[ $(version) == 0.2.0 ]]'
pruefe "neue Version für den Dienstbenutzer vollständig lesbar (umask 0077)" 'lesbar'
pruefe "Migration angewendet" '[[ $(spalte_probe) == 1 ]]'
pruefe "Daten erhalten" '[[ $(aufgaben) == "$AUFGABEN" ]]'
pruefe "Sicherung vor dem Update" 'ls $SICH/datenbank_*_vor-update-0.2.0.dump $SICH/anhaenge_*_vor-update-0.2.0.tar.gz'
pruefe "Verwaltungsbefehl aktualisiert" '[[ $(grep -v "^KONFIG=" /usr/local/sbin/teamplaner | sha256sum) == $(grep -v "^KONFIG=" "$PROG/versionen/0.2.0/betrieb/linux/teamplaner" | sha256sum) ]] && grep -qx "KONFIG=$KONF" /usr/local/sbin/teamplaner'
pruefe "erreichbar" '[[ $(code /gesund/) == 200 ]]'

schritt "8 Eintrag nach dem Update, dann Rücksprung"
sql "insert into kern_bereich (name, sortierung, probe) values ('Probebereich', 99, 'neu')"
teamplaner zurueck --ja
pruefe "Version 0.1.0 aktiv" '[[ $(version) == 0.1.0 ]]'
pruefe "Migration zurückgenommen" '[[ $(spalte_probe) == 0 ]]'
pruefe "Eintrag von nach dem Update erhalten" '[[ $(probebereich) == 1 ]]'
pruefe "übrige Daten erhalten" '[[ $(aufgaben) == "$AUFGABEN" ]]'
pruefe "erreichbar" '[[ $(code /gesund/) == 200 ]]'

schritt "9 Defektes Update (0.3.0) – automatischer Rücksprung"
set +e
teamplaner update "$P/teamplaner-0.3.0.tar.gz" --ja > /tmp/defekt.txt 2>&1
export RC=$?
set -e
cat /tmp/defekt.txt
pruefe "Update meldet Fehler" '[[ $RC != 0 ]] && grep -q "Update auf 0.3.0 fehlgeschlagen" /tmp/defekt.txt'
pruefe "Version 0.1.0 aktiv" '[[ $(version) == 0.1.0 ]]'
pruefe "Datenbank ohne Reste der defekten Version" '[[ $(spalte_probe) == 0 ]]'
pruefe "Daten wie vor dem Update" '[[ $(probebereich) == 1 && $(aufgaben) == "$AUFGABEN" ]]'
pruefe "Protokoll nennt die Ursache" 'grep -q "Absichtlich defekte Migration" $DAT/stand/update-0.3.0-*.log'
pruefe "Protokollschutz nach Wiederherstellung aktiv" '! sql "delete from kern_protokolleintrag"'
pruefe "erreichbar" '[[ $(code /gesund/) == 200 ]]'

schritt "10 Wiederherstellung einer älteren Sicherung inkl. Anhänge"
rm -rf "$DAT/medien/probe"
teamplaner wiederherstellen --ja "$SICH"/datenbank_*_vor-update-0.2.0.dump \
  "$SICH"/anhaenge_*_vor-update-0.2.0.tar.gz
pruefe "Anhang wieder da" '[[ $(cat $DAT/medien/probe/datei.txt) == hallo ]]'
pruefe "Datenstand von vor dem ersten Update" '[[ $(probebereich) == 0 && $(aufgaben) == "$AUFGABEN" ]]'
pruefe "erreichbar" '[[ $(code /gesund/) == 200 ]]'

schritt "11 Sonderfälle"
pruefe "gleiche Version: nichts zu tun" 'teamplaner update "$P/teamplaner-0.1.0.tar.gz" --ja | grep -q "bereits installiert"'
pruefe "kein Rücksprung ohne Update" '! teamplaner zurueck --ja'
pruefe "Prüfung ohne Fehler" 'teamplaner pruefen'

schritt "12 Upgrade der Distribution: Python $ALT_PYTHON → $NEU_PYTHON, neu-aufbauen"
teamplaner update "$P/teamplaner-0.2.0.tar.gz" --ja >/dev/null
pruefe "0.2.0 und vorherige 0.1.0 mit $ALT_PYTHON" '[[ $(version) == 0.2.0 && $(python_von 0.2.0) == $(readlink -f "$ALT_PYTHON") && $(python_von 0.1.0) == $(readlink -f "$ALT_PYTHON") ]]'
mv "$PROG/versionen/0.2.0/wheelhaus" /root/wheelhaus
pruefe "ohne passende Pakete bleibt die bisherige Umgebung, Tagora läuft weiter" \
  '! teamplaner neu-aufbauen --ja && [[ $(code /gesund/) == 200 && $(python_von 0.2.0) == $(readlink -f "$ALT_PYTHON") ]]'
mv /root/wheelhaus "$PROG/versionen/0.2.0/wheelhaus"
# Das Upgrade entfernt die alte Python-Version
rm "$ALT_PYTHON"
unset TEAMPLANER_PYTHON
pruefe "danach startet Tagora nicht mehr" '! teamplaner neustart'
pruefe "status verweist auf neu-aufbauen" 'teamplaner status | grep "nicht lauffähig.*neu-aufbauen"'
pruefe "pruefen meldet die Umgebung" '{ teamplaner pruefen || true; } | grep "FEHLER.*neu-aufbauen"'
pruefe "update derselben Version verweist auf neu-aufbauen" 'teamplaner update "$P/teamplaner-0.2.0.tar.gz" --ja | grep "neu-aufbauen"'
pruefe "zurueck verweigert, solange die Umgebung nicht lauffähig ist" '! teamplaner zurueck --ja && [[ $(version) == 0.2.0 ]]'
teamplaner neu-aufbauen --ja
pruefe "0.2.0 läuft mit $NEU_PYTHON" '[[ $(version) == 0.2.0 && $(python_von 0.2.0) == $(readlink -f "$NEU_PYTHON") && $(code /gesund/) == 200 ]]'
pruefe "vorherige 0.1.0 ebenfalls neu gebaut" '[[ $(python_von 0.1.0) == $(readlink -f "$NEU_PYTHON") ]]'
pruefe "keine alten Umgebungen übrig" '[[ ! -e $PROG/versionen/0.2.0/venv.alt && ! -e $PROG/versionen/0.1.0/venv.alt ]]'
pruefe "für den Dienstbenutzer vollständig lesbar" 'lesbar'
pruefe "Daten erhalten" '[[ $(aufgaben) == "$AUFGABEN" ]]'
teamplaner zurueck --ja
pruefe "Rücksprung auf 0.1.0 mit neu gebauter Umgebung" '[[ $(version) == 0.1.0 && $(spalte_probe) == 0 && $(code /gesund/) == 200 ]]'
pruefe "Prüfung ohne Fehler" 'teamplaner pruefen'

printf '\n%s: ALLES OK\n' "$ART"
