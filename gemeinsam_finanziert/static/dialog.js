// Minimaler Controller für das native <dialog> + das (?)-Hilfesystem: hier gibt
// es nur EINEN Dialog (das geteilte (?)-Hilfefenster #app-hilfe, base.html), keine benannten
// Dialoge/Wizards der vollen App — daher fehlen die `data-dialog-open`/HX-Trigger-Pfade bewusst.
//
// Das native <dialog>.showModal() liefert Fokus-Falle, ESC-Schließen, `aria-modal` und den
// Backdrop von Haus aus (kein CDN, kein Polyfill — KONZEPT §17). Dieses Skript fügt nur hinzu, was
// das Element NICHT von selbst kann: das (?)-Fenster füllen + öffnen und der Backdrop-Klick zum
// Schließen. Das × sitzt in <form method="dialog"> und schließt schon OHNE JS; ohne dieses Skript
// bleibt das (?)-System also bedienbar, nur das Öffnen per Klick entfällt (Progressive Enhancement).
//
//   .hilfe[data-hilfe-titel]  (+ <template.hilfe__inhalt> daneben) → füllt #app-hilfe und öffnet.
//   data-dialog-close          an einem Knopf  → schließt den umgebenden Dialog (JS-Pfad neben dem Formular).
(function () {
  "use strict";

  function dialogVon(el) {
    return el && el.closest ? el.closest("dialog") : null;
  }

  // --- (?)-Hilfe: geteiltes Fenster füllen + öffnen --------------------------------------
  document.addEventListener("click", function (e) {
    var knopf = e.target.closest && e.target.closest(".hilfe");
    if (!knopf) return;
    e.preventDefault();
    var dlg = document.getElementById("app-hilfe");
    var koerper = document.getElementById("app-hilfe-koerper");
    var titelEl = document.getElementById("app-hilfe-titel");
    if (!dlg || !koerper) return;
    var quelle = knopf.parentNode && knopf.parentNode.querySelector(".hilfe__inhalt");
    if (titelEl) titelEl.textContent = knopf.getAttribute("data-hilfe-titel") || "Hilfe";
    koerper.replaceChildren();
    if (quelle && quelle.content) koerper.appendChild(quelle.content.cloneNode(true));
    if (typeof dlg.showModal === "function" && !dlg.open) dlg.showModal();
  });

  // --- Schließen: × / [data-dialog-close] ------------------------------------------------
  // (ESC schließt das native <dialog> ohnehin selbst; das × schließt schon via
  // <form method="dialog">.) Dieser Pfad deckt JS-getriebene Fälle ab.
  document.addEventListener("click", function (e) {
    var zu = e.target.closest && e.target.closest("[data-dialog-close]");
    if (!zu) return;
    var dlg = dialogVon(zu);
    if (dlg && dlg.open) dlg.close();
  });

  // --- Backdrop-Klick schließt -----------------------------------------------------------
  // Ein Klick auf den Backdrop trifft das <dialog>-Element selbst (target === dialog), nicht den
  // inneren .dialog__rahmen — daran erkennen wir „außerhalb geklickt".
  document.addEventListener("click", function (e) {
    var dlg = e.target;
    if (dlg && dlg.tagName === "DIALOG" && dlg.open) dlg.close();
  });
})();
