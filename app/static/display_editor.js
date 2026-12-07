(function(){
"use strict";
var form=document.getElementById("display-editor"),frame=document.getElementById("editor-preview"),status=document.getElementById("preview-status"),timer,seq=0;
function tab(key){
    form.querySelectorAll("[data-editor-panel]").forEach(function(p){p.hidden=p.dataset.editorPanel!==key;});
    document.querySelectorAll("[data-editor-tab]").forEach(function(b){var on=b.dataset.editorTab===key;b.setAttribute("aria-pressed",String(on));b.classList.toggle("btn-primary",on);b.classList.toggle("btn-outline-secondary",!on);});
}
document.querySelectorAll("[data-editor-tab]").forEach(function(b){b.addEventListener("click",function(){tab(b.dataset.editorTab);});});
form.addEventListener("invalid",function(e){var p=e.target.closest("[data-editor-panel]");if(p)tab(p.dataset.editorPanel);},true);
function refresh(){
    var id=++seq;clearTimeout(timer);
    timer=setTimeout(async function(){
        try{
            var response=await fetch(form.action.replace(/\/form$/,"/preview-draft"),{method:"POST",body:new URLSearchParams(new FormData(form)),credentials:"same-origin"});
            if(id!==seq)return;
            if(!response.ok){status.textContent="Предпросмотр: проверьте настройки.";return;}
            var payload=await response.json();if(id!==seq)return;
            frame.contentWindow.postMessage({type:"schedule-draft",payload:payload},location.origin);status.textContent="Предпросмотр несохранённых настроек";
        }catch(e){if(id===seq)status.textContent="Предпросмотр недоступен";}
    },250);
}
form.addEventListener("input",refresh);form.addEventListener("change",refresh);form.addEventListener("click",function(e){if(e.target.closest("[data-theme],[data-move],#row-order-reset"))refresh();});
frame.addEventListener("load",refresh);
function scale(){frame.style.transform="scale("+frame.parentElement.clientWidth/1920+")";}
window.addEventListener("resize",scale);scale();
form.querySelectorAll("[data-choice-list]").forEach(function(list){
    var search=list.querySelector("[data-choice-search]"),items=Array.from(list.querySelectorAll("[data-choice-item]"));
    function update(){
        var q=search.value.toLocaleLowerCase("ru"),selected=Array.from(form.querySelectorAll('[name="buildings"]:checked')).map(function(x){return x.value;});
        items.forEach(function(item){item.hidden=!!((item.dataset.building&&selected.indexOf(item.dataset.building)===-1)||item.textContent.toLocaleLowerCase("ru").indexOf(q)===-1);});
        list.querySelector("[data-choice-count]").textContent="Отмечено: "+items.filter(function(i){return i.querySelector("input").checked;}).length;
    }
    search.addEventListener("input",update);form.addEventListener("change",update);
    ["all","clear"].forEach(function(action){list.querySelector("[data-choice-"+action+"]").addEventListener("click",function(){items.forEach(function(i){if(!i.hidden)i.querySelector("input").checked=action==="all";});update();refresh();});});
    update();
});
form.querySelectorAll('[name="buildings"]').forEach(function(b){b.addEventListener("change",function(){if(!b.checked)form.querySelectorAll('[data-building="'+b.value+'"] input').forEach(function(r){r.checked=false;});form.dispatchEvent(new Event("change"));});});
tab("basic");
}());
