// „Kopieren"-Verbesserung der Weitergabe-Links (Admin-Seite).
//
// Reine Progressive Enhancement (KONZEPT §17): ohne JS bleibt das read-only-Textfeld antippbar
// (`onfocus`-Select markiert den Link, am Handy bequem kopierbar). Diese Knöpfe erscheinen NUR,
// wenn JS + die Clipboard-API verfügbar sind, und geben eine kurze „kopiert"-Rückmeldung —
// niemand sieht einen toten Knopf, falls die Verbesserung nicht greift.
//
// ALLE Paare verdrahten (nicht nur das erste): die Admin-Seite zeigt z. B. den frisch geminteten
// persönlichen Link UND den öffentlichen Überblick-Link nebeneinander. Feld und Knopf stehen
// als Paar im selben `.link-weitergabe`-Block → Zuordnung über das gemeinsame Elternelement.
(function () {
  if (!navigator.clipboard) return;
  document.querySelectorAll("[data-kopieren]").forEach(function (knopf) {
    var feld = knopf.parentElement
      ? knopf.parentElement.querySelector("[data-kopierlink]")
      : null;
    if (!feld) return;

    knopf.hidden = false;
    knopf.addEventListener("click", function () {
      navigator.clipboard.writeText(feld.value).then(function () {
        var beschriftung = knopf.textContent;
        knopf.textContent = document.documentElement.lang === "en" ? "Copied ✓" : "Kopiert ✓";
        setTimeout(function () {
          knopf.textContent = beschriftung;
        }, 2000);
      }).catch(function () {
        feld.focus();
        feld.select();
        knopf.textContent = document.documentElement.lang === "en" ? "Copy manually" : "Manuell kopieren";
      });
    });
  });
})();
