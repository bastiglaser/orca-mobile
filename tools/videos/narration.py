"""Sprechtexte der Anfänger-Videos (Stimme „Thorsten“). Jeder Eintrag = ein Satz oder zwei kurze Sätze = ein Schritt im Video.
Schlüssel: <video>.<nr>. Tipp: kurze Sätze, keine Sonderzeichen (die Stimme liest sie sonst vor)."""

N = {
    # ---------------------------------------------------------------- 1 Einrichten
    "v1.01": "Willkommen bei Orca Mobile! In dieser ersten Folge richtest du alles ein, in wenigen Minuten.",
    "v1.02": "Orca Mobile besteht aus zwei Teilen: einem Add-on in Home Assistant, das die Arbeit macht, und der Oberfläche auf deinem Handy.",
    "v1.03": "Los geht es in Home Assistant. Öffne Einstellungen, dann Apps, dann den App-Store.",
    "v1.04": "Tippe oben rechts auf die drei Punkte und wähle Repositorys.",
    "v1.05": "Dort fügst du die Adresse von Orca Mobile hinzu. Du findest sie in der Beschreibung auf GitHub.",
    "v1.06": "Danach suchst du Orca Server im Store, tippst auf Installieren und anschließend auf Starten. Der erste Start dauert ein paar Minuten.",
    "v1.07": "Geöffnet wird Orca Mobile in der Seitenleiste von Home Assistant, oder du nimmst die Android App. Dort gibst du die Adresse deines Servers ein, mit Port acht sieben sechs fünf.",
    "v1.08": "Beim ersten Start begrüßt dich der Assistent. Er richtet deinen Drucker in drei Schritten ein.",
    "v1.09": "Schritt eins: Wähle den Hersteller. Hier nehmen wir Elegoo.",
    "v1.10": "Schritt zwei: Wähle dein Modell und die Düsengröße. Alle Profile kommen direkt aus Orca Slicer.",
    "v1.11": "Schritt drei: die Verbindung. Gib dem Drucker einen Namen und trage seine Adresse ein.",
    "v1.12": "Bei Elegoo kannst du auch im Netzwerk suchen lassen. Mit Verbindung testen prüfst du, ob alles passt.",
    "v1.13": "Ein Tipp noch zur Sicherheit: Orca Mobile druckt niemals von allein. Vor jedem Start bestätigst du, dass die Platte leer ist.",
    "v1.14": "Dafür räumst du einmal die Platte leer und tippst bei den Aufträgen auf: Aktuelles Bild als leere Platte speichern.",
    "v1.15": "Das war es schon! In der nächsten Folge machst du deinen ersten Druck.",
    # ---------------------------------------------------------------- 2 Erster Druck
    "v2.01": "Willkommen zurück! Heute machst du deinen ersten Druck, vom Modell bis zum Start.",
    "v2.02": "Du brauchst eine Modelldatei, zum Beispiel eine STL-Datei von Printables oder Thingiverse.",
    "v2.03": "Tippe auf das Plus und wähle Datei laden. Dann suchst du dein Modell aus.",
    "v2.04": "Das Modell erscheint auf der Platte. Mit einem Finger verschiebst du es, mit zwei Fingern drehst und zoomst du die Ansicht.",
    "v2.05": "Mit dem Raster-Symbol ordnet die App alles automatisch an. Bei mehreren Teilen ist das besonders praktisch.",
    "v2.06": "Unten wählst du die Qualität. Profil nimmt deine Einstellungen. Max Qualität druckt fein, Max Speed schnell, Stabil macht feste Teile.",
    "v2.07": "Bei Überhängen kannst du Stützen einschalten. Baum, überall ist für die meisten Teile eine gute Wahl.",
    "v2.08": "Unter Filamente wählst du dein Material. Beim Elegoo mit Canvas holst du die Farben mit einem Tipp direkt vom Drucker.",
    "v2.09": "Jetzt tippst du ganz unten auf Platte slicen. Orca Slicer berechnet den Druck, das dauert meist nur Sekunden.",
    "v2.10": "Danach öffnet sich die Vorschau. Oben siehst du Druckzeit und Filamentverbrauch.",
    "v2.11": "Mit dem Schieberegler schaust du dir jede Schicht an. So erkennst du Probleme, bevor sie Material kosten.",
    "v2.12": "Passt alles? Dann tippst du auf Drucken.",
    "v2.13": "Jetzt kommt die Sicherheitsprüfung: Du siehst das Kamerabild vom Drucker. Ist die Platte leer?",
    "v2.14": "Dann setzt du den Haken bei Platte ist leer und tippst auf Weiter. Ohne den Haken startet nichts.",
    "v2.15": "Der Druck startet. Wie du ihn überwachst, zeigt dir die nächste Folge.",
    # ---------------------------------------------------------------- 3 Überwachen
    "v3.01": "Dein Druck läuft! In dieser Folge siehst du, wie du ihn überwachst und was du tun kannst, wenn etwas schiefgeht.",
    "v3.02": "Alles Wichtige findest du unter Gerät. Oben stehen Zustand, Fortschritt und die Restzeit.",
    "v3.03": "Darunter siehst du die Temperaturen von Düse und Druckbett, jeweils mit Zielwert.",
    "v3.04": "Mit Kamera an siehst du live, was der Drucker gerade tut. Mit dem Symbol rechts geht das Bild auf Vollbild.",
    "v3.05": "Musst du kurz unterbrechen? Mit Pause hält der Druck an, mit Weiter geht es genau da weiter.",
    "v3.06": "Läuft etwas schief, zum Beispiel ein Spaghetti-Knäuel, tippst du auf Stopp. Zur Sicherheit fragt die App noch einmal nach.",
    "v3.07": "Das Licht im Drucker schaltest du mit dem Glühbirnen-Symbol ein und aus.",
    "v3.08": "Unter Drucker-Details findest du noch mehr: Geschwindigkeit, Lüfter und die Temperaturen zum Ändern.",
    "v3.09": "Home Assistant meldet sich übrigens von allein, wenn der Druck fertig ist. So musst du nicht danebenstehen.",
    "v3.10": "Unter Aufträge siehst du die Warteschlange und alle geslicten Dateien.",
    "v3.11": "Möchtest du mehrere Teile nacheinander drucken? Lege sie mit Warteschlange ab.",
    "v3.12": "Den nächsten Druck startest du erst, wenn du die Platte geprüft hast. So bleibt es sicher.",
    "v3.13": "Das war die Überwachung. In der letzten Folge geht es um Hilfe, wenn ein Druck nicht so aussieht, wie du willst.",
    # ---------------------------------------------------------------- 4 Hilfe & Tipps
    "v4.01": "Der Druck ist nicht so geworden, wie du wolltest? Keine Sorge! In dieser Folge zeige ich dir, wo du Hilfe findest.",
    "v4.02": "Im Bereich Vorbereiten findest du unter der Schnellwahl die Tipps. Tippe darauf.",
    "v4.03": "Dort steht Problem und passende Einstellung nebeneinander. Zum Beispiel: Fäden zwischen den Teilen, oder rauer Überhang.",
    "v4.04": "Die Schnellwahl hilft bei der Qualität. Probiere Max Qualität für feine Details oder Stabil für Teile, die etwas aushalten müssen.",
    "v4.05": "Willst du genauer einstellen, gehst du in die Einstellungen. Oben wählst du Prozess, Filament oder Drucker.",
    "v4.06": "Im Modus Einfach siehst du nur die wichtigsten Optionen. Das ist für den Anfang genau richtig.",
    "v4.07": "Und mit der Suche findest du jede Option direkt. Gib zum Beispiel Naht ein.",
    "v4.08": "Neues Filament? Dann lohnt sich einmal die Kalibrierung. Tippe auf das Reagenzglas.",
    "v4.09": "Die App erzeugt ein Testmodell, zum Beispiel einen Temperatur-Turm. Du druckst es und wählst den besten Wert aus.",
    "v4.10": "Mit einem Tipp übernimmst du den Wert ins Filamentprofil. Beim nächsten Druck gilt er automatisch.",
    "v4.11": "Eine ausführliche Anleitung, Antworten auf häufige Fragen und die Seite Wo finde ich, findest du im Ordner docs auf GitHub.",
    "v4.12": "Kommst du nicht weiter, schreibe uns dort ein Issue. Es geht gleich weiter: mit mehreren Platten und Farben, dem Drucker von Hand steuern und Filament trocknen, und mit Steckdose und Feuchte.",
    # ---------------------------------------------------------------- 5 Platten und Farben
    "v5.01": "Willkommen zu Folge fünf! Heute geht es um mehrere Platten und um Farben.",
    "v5.02": "Passt nicht alles auf eine Platte, legst du oben links mit dem Plus eine neue Platte an.",
    "v5.03": "Mit einem Tipp auf eine Kachel wechselst du zwischen den Platten. Jede Platte wird einzeln gesliced und gedruckt.",
    "v5.04": "Ein Teil verschiebst du im Objektfenster unter Auf Platte auf eine andere Platte. Das Anordnen schiebt zu viele Teile von allein auf die nächste Platte.",
    "v5.05": "Hast du den Elegoo Canvas, druckst du bis zu vier Farben. Unter Filamente tippst du auf Filament und legst einen zweiten Platz an.",
    "v5.06": "Jeder Platz hat eine Farbe und ein Filamentprofil. Die Nummern entsprechen den Kanälen am Canvas, lege die Spulen in dieser Reihenfolge ein.",
    "v5.07": "Tippe ein Teil an, dann wählst du im Objektfenster, mit welchem Platz es gedruckt wird.",
    "v5.08": "Noch mehr Farbe: Mit Malen färbst du einzelne Bereiche des Modells.",
    "v5.09": "Oben wählst du den Platz, dann Pinsel oder Füllen. Mit dem Radierer machst du Fehler rückgängig.",
    "v5.10": "Mit Fertig speicherst du die Bemalung. Beim Slicen berechnet Orca die Farbwechsel und die Spülmenge für dich.",
    "v5.11": "Das war es zu Platten und Farben. In der nächsten Folge steuerst du den Drucker von Hand.",
    # ---------------------------------------------------------------- 6 Drucker steuern und trocknen
    "v6.01": "Folge sechs: Du schiebst den Kopf von Hand und trocknest Filament auf dem Druckbett.",
    "v6.02": "Beides findest du unter Gerät, wenn gerade kein Druck läuft.",
    "v6.03": "Mit Kamera an siehst du den Drucker. Unten rechts im Kamerabild öffnet das Steuerkreuz die Kopfsteuerung.",
    "v6.04": "Wähle die Schrittweite: null Komma eins, eins oder zehn Millimeter.",
    "v6.05": "Mit den Pfeilen bewegst du den Kopf, zum Beispiel um ein fertiges Teil von der Platte zu schieben. Aus Sicherheitsgründen geht das nur ohne Druck und langsam.",
    "v6.06": "Darunter klappst du Temperatur und Vorheizen auf. Dort setzt du Düse und Bett von Hand.",
    "v6.07": "Neu ist das Trocknen. Wähle Material, Temperatur und Zeit, zum Beispiel PETG mit fünfundsechzig Grad für sechs Stunden.",
    "v6.08": "Lege die Spule aufs Bett, deck sie mit einer Box ab und tippe auf Trocknen. Nur das Bett heizt, die Düse bleibt kalt.",
    "v6.09": "Am Ende schaltet sich das Bett ab, und Home Assistant meldet: Filament trocken. Mit Alles aus brichst du jederzeit ab.",
    "v6.10": "Weiter geht es mit Steckdose, Stromverbrauch und Filament-Feuchte.",
    # ---------------------------------------------------------------- 7 Steckdose, Energie, Feuchte
    "v7.01": "Folge sieben: Mit Home Assistant wird dein Drucker noch schlauer. Du brauchst nur eine schaltbare Steckdose.",
    "v7.02": "Unter Gerät klappst du Energie und Steckdose auf und tippst auf Einrichten.",
    "v7.03": "Du wählst die Steckdose, den Leistungssensor und den Energiezähler. Alles ist optional, und mit dem Strompreis rechnet die App sogar Kosten aus.",
    "v7.04": "Nach dem Speichern siehst du die Leistung, den Verlauf der letzten Stunden und den Verbrauch pro Druck.",
    "v7.05": "Auf Wunsch schaltet Orca den Drucker nach dem Druck von allein stromlos. Erst nach einer Wartezeit und wenn die Düse abgekühlt ist.",
    "v7.06": "Orca schaltet den Drucker nie aus, solange er druckt oder pausiert.",
    "v7.07": "Auch die Luftfeuchte deiner Filamentboxen zeigt die App an. Dafür wählst du Feuchtesensoren aus Home Assistant.",
    "v7.08": "Grün heißt trocken. Gelb und Rot warnen dich, bevor feuchtes Filament dein Druckbild verdirbt.",
    "v7.09": "Das waren die Einsteiger-Folgen. Für die Vertiefung gibt es zwei weitere Videos: alle Einstellungen erklärt und Orca CAD erklärt.",
}


# Aussprache für die Stimme, wo sie vom Untertitel abweicht (Schlüssel -> gesprochener Text)
SPOKEN = {
    "v2.02": "Du brauchst eine Modelldatei, zum Beispiel eine S T L Datei von Printables oder Thingiverse.",
}


def video_keys(prefix):
    return [k for k in N if k.startswith(prefix + ".")]
