(function(){
"use strict";

/* ---- Chặn phóng to web hoàn toàn (pinch, double-tap, Ctrl/Cmd + wheel/key) ---- */
function preventZoom(){
  document.addEventListener("gesturestart", function(e){ e.preventDefault(); }, { passive: false });
  document.addEventListener("gesturechange", function(e){ e.preventDefault(); }, { passive: false });
  document.addEventListener("gestureend", function(e){ e.preventDefault(); }, { passive: false });

  document.addEventListener("touchmove", function(e){
    if (e.touches && e.touches.length > 1) e.preventDefault();
  }, { passive: false });

  var lastTouchEnd = 0;
  document.addEventListener("touchend", function(e){
    var now = Date.now();
    if (now - lastTouchEnd <= 300) {
      var tag = e.target && e.target.tagName ? e.target.tagName.toLowerCase() : "";
      if (tag !== "input" && tag !== "textarea" && tag !== "select") {
        e.preventDefault();
      }
    }
    lastTouchEnd = now;
  }, { passive: false });

  window.addEventListener("wheel", function(e){
    if (e.ctrlKey || e.metaKey) e.preventDefault();
  }, { passive: false });

  window.addEventListener("keydown", function(e){
    if ((e.ctrlKey || e.metaKey) && (e.key === "+" || e.key === "-" || e.key === "=" || e.key === "0" || e.code === "NumpadAdd" || e.code === "NumpadSubtract")) {
      e.preventDefault();
    }
  }, { passive: false });
}
preventZoom();

/* ---- Mobile dock panel switcher ---- */
var dock=document.getElementById("mobileDock");if(!dock)return;
function setPanel(name){
  document.body.setAttribute("data-mobile-panel",name);
  dock.querySelectorAll("[data-mobile]").forEach(function(b){b.classList.toggle("active",b.getAttribute("data-mobile")===name)});
  if(name==="files"){var r=document.getElementById("btnRefresh");if(r)r.click()}
}
dock.addEventListener("click",function(e){var b=e.target.closest("[data-mobile]");if(b)setPanel(b.getAttribute("data-mobile"))});
var tree=document.getElementById("tree");
if(tree)tree.addEventListener("click",function(e){
  var row=e.target.closest(".tree-row");
  if(row && row.dataset.type==="file")setTimeout(function(){setPanel("code")},100);
});
window.addEventListener("resize",function(){if(innerWidth>760)document.body.removeAttribute("data-mobile-panel");else if(!document.body.getAttribute("data-mobile-panel"))setPanel("code")});
if(innerWidth<=760)setPanel("code");
})();
