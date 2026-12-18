(function(){
"use strict";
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