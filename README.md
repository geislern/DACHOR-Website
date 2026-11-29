# DACHOR-darmstadt.de

## Beschreibung

Dieses Django Projekt steckt hinter der Website auf DACHOR-Darmstadt.de und bildet den Webauftritt des DA!CHOR. Das
Repository enthält ein Django Projekt mit einer einzelnen App, die die öffentliche Website bereitstellt.

## Setup

Das Setup entspricht weitgehend allen weiteren Django Projekten.

### Requirements

Um die Anwendung deployen zu können, entweder zur weiteren Entwicklung, oder als Produktivsystem, werden zwei Arten von
Abhängigkeiten/Requirements benötigt. System Requirements sind abhängig vom Betriebssystem, und müssen aus
entsprechender Quelle im Vorhinein installiert werden.

Python Requirements werden im Laufe des Setups in einer virtuellen Umgebung, und somit für alle Maschinen auf die
gleiche Weise installiert. Dieses Projekt verwendet dafür ````pip````.

#### System Requirements

Dieses Projekt verwendet ````Python 3.13```` und ````Django 5````. Um den Instruktionen für Entwicklung und Setup zu
folgen werden außerdem ````Virtualenv```` und die entsprechenden Python-Dev-Tools benötigt.

Um die Anwendung produktiv zu deployen, wird außerdem benötigt:

* C compiler (gcc)
* uwsgi
* uwsgi Python3 Plugin
* falls Apache verwendet wird: das mod proxy uwsgi Plugin

#### Python Requirements

Die Python Requirements inklusive der kompatiblen Versionsnummern werden in der Datei ````requirements.txt````
verwaltet. Mit ````pip```` werden sie mit dem Befehl ````pip install -r requirements```` installiert.

### Entwicklungssetup

* erstelle ein neues Verzeichnis, das in Zukunft die Projektdateien enthalten soll, z.B. ````mkdir DACHOR-website````
* wechsle in das neue Verzeichnis ````cd DACHOR-website````
* klone dieses git ````git clone $URL . ````

**Automatisches Setup**

Das automatische Setup erfolgt durch das Aufrufen des entsprechenden Bash-Scripts aus dem Projektverzeichnis,
z.B. ````./Utils/setup.sh````.

**Manuelles Setup**

Sollte aus irgendeinem Grund ein manuelles Setup nötig sein, können die Schritte aus dem Setup Script manuell (ggf.
selektiv) ausgeführt werden. Dies empfiehlt sich nur bei entsprechenden Vorkenntnissen.

**Entwicklungsserver**

Um die Anwendung zu Entwicklungszwecken laufen zu lassen bringt Django einen entsprechenden Webserver mit. *Dieser darf
niemals zum Produktiveinsatz verwendet werden!*

Er wird gestartet durch ````python manage.py runserver```` aus dem Projektordner. Sofern wie im automatischen Setup ein
Virtualenv verwendet wird, muss dieses aktiviert sein, über ````source venv/bin/activate````.

Der Entwicklungsserver kann dann im Browser über ````http://127.0.0.1:8000/```` aufgerufen werden.

### Produktions-Setup

Diese Anwendung kann mit einem Web-Server wie jede andere Django-Anwendung auch deployed werden. Dabei muss ein secret
key verwendet werden, der nicht in einem Repository o.ä. liegt, und der DEBUG Modus in der ````settings.py````
deaktiviert werden.

**Geburtstagserinnerung**

Der Befehl ````./manage.py notify_birthdays```` schickt den Admins (````ADMIN_MAILS````) eine Mail, wenn ein aktiver
Benutzer am nächsten Tag Geburtstag hat. Er sollte genau einmal täglich laufen, z.B. per Cronjob:

````
0 8 * * * cd /pfad/zum/projekt && DJANGO_SETTINGS_MODULE=dachor.settings_production venv/bin/python manage.py notify_birthdays
````

Der Befehl speichert nichts: Läuft er an einem Tag nicht, wird dieser Tag nicht nachgeholt, und ein zweiter Lauf am
selben Tag verschickt die Mail erneut. Schlägt der Versand fehl oder ist ````ADMIN_MAILS```` leer, endet der Befehl mit
einem Fehler. Auch ohne Mail sind die anstehenden Geburtstage in der Benutzerliste im Admin-Bereich zu finden (Filter
"Nach Geburtstag"), ebenso noch nicht freigeschaltete Benutzer (Filter "Nach Aktiv").

### Updates

Um ein existierendes Setup auf den aktuellen Stand zu bringen, kann das Update Script verwendet werden:
````./Utils/update.sh```` bzw. bei einem Produktivserver ````./Utils/update.sh --prod````.
