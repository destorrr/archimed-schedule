(function(){
"use strict";
var form=document.getElementById("display-editor"),frame=document.getElementById("editor-preview"),status=document.getElementById("preview-status"),timer,seq=0;
var wizard=form.dataset.wizard==="true",steps=["basic","schedule","appearance"],step=0;
function tab(key){
    if(wizard){step=steps.indexOf(key);document.getElementById("wizard-back").hidden=step===0;document.getElementById("wizard-next").hidden=step===2;document.getElementById("wizard-save").hidden=step!==2;}
    form.querySelectorAll("[data-editor-panel]").forEach(function(p){p.hidden=p.dataset.editorPanel!==key;});
    document.querySelectorAll("[data-editor-tab]").forEach(function(b){var on=b.dataset.editorTab===key;b.setAttribute("aria-pressed",String(on));b.classList.toggle("btn-primary",on);b.classList.toggle("btn-outline-secondary",!on);});
}
document.querySelectorAll("[data-editor-tab]").forEach(function(b){b.addEventListener("click",function(){if(!wizard||steps.indexOf(b.dataset.editorTab)<=step)tab(b.dataset.editorTab);});});
form.addEventListener("invalid",function(e){var p=e.target.closest("[data-editor-panel]");if(p)tab(p.dataset.editorPanel);},true);
function refresh(){
    var id=++seq;clearTimeout(timer);
    timer=setTimeout(async function(){
        try{
            var response=await fetch(form.action.replace(/\/form$/,"/preview-draft"),{method:"POST",body:new FormData(form),credentials:"same-origin"});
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
        var checkedRooms=Array.from(form.querySelectorAll('[name="rooms"]:checked')).map(function(x){return x.value;});
        var allowedRooms=Array.from(form.querySelectorAll('[data-building]')).filter(function(x){return selected.indexOf(x.dataset.building)!==-1;}).map(function(x){return x.querySelector("input").value;});
        if(checkedRooms.length)allowedRooms=allowedRooms.filter(function(x){return checkedRooms.indexOf(x)!==-1;});
        items.forEach(function(item){
            var doctorHidden=item.dataset.doctorRooms!==undefined&&!item.dataset.doctorRooms.split(",").some(function(id){return allowedRooms.indexOf(id)!==-1;});
            item.hidden=!!(doctorHidden||(item.dataset.building&&selected.indexOf(item.dataset.building)===-1)||item.textContent.toLocaleLowerCase("ru").indexOf(q)===-1);
        });
        list.querySelector("[data-choice-count]").textContent="Отмечено: "+items.filter(function(i){return i.querySelector("input").checked;}).length;
    }
    search.addEventListener("input",update);form.addEventListener("change",update);
    ["all","clear"].forEach(function(action){list.querySelector("[data-choice-"+action+"]").addEventListener("click",function(){items.forEach(function(i){if(!i.hidden)i.querySelector("input").checked=action==="all";});form.dispatchEvent(new Event("change"));});});
    update();
});
form.querySelectorAll('[name="buildings"]').forEach(function(b){b.addEventListener("change",function(){if(!b.checked)form.querySelectorAll('[data-building="'+b.value+'"] input').forEach(function(r){r.checked=false;});form.dispatchEvent(new Event("change"));});});
var templates=JSON.parse(form.dataset.templateStyles);
function inherit(){
    var style=templates[form.elements.template_id.value]||templates[""];
    Object.keys(style).forEach(function(key){
        var field=form.elements["style_"+key],override=form.elements["override_"+key];
        if(field&&override&&!override.checked){if(field.type==="checkbox")field.checked=style[key];else field.value=style[key];}
    });
}
form.elements.template_id.addEventListener("change",inherit);
form.querySelectorAll('[name^="override_"]').forEach(function(e){e.addEventListener("change",inherit);});
form.querySelectorAll('[name^="style_"]').forEach(function(e){e.addEventListener("input",function(){var override=form.elements["override_"+e.name.slice(6)];if(override)override.checked=true;});});
document.getElementById("derive-palette").addEventListener("click",function(){
    var hex=form.elements.style_header_color.value;
    function tint(ratio){return "#"+[1,3,5].map(function(i){return Math.round(parseInt(hex.slice(i,i+2),16)*(1-ratio)+255*ratio).toString(16).padStart(2,"0");}).join("");}
    var colors={background:"#ffffff",foreground:"#172033",stripe_color:tint(.92),accent:tint(.8),accent_heading:hex,header_color:hex};
    Object.keys(colors).forEach(function(key){form.elements["style_"+key].value=colors[key];form.elements["override_"+key].checked=true;});
    refresh();
});
form.elements.draft_logo.addEventListener("change",function(){if(this.files.length)form.elements.remove_logo.checked=false;});
form.elements.remove_logo.addEventListener("change",function(){if(this.checked)form.elements.draft_logo.value="";});
if(wizard){
    function validStep(){
        var panels=form.querySelectorAll('[data-editor-panel="'+steps[step]+'"]');
        for(var panel of panels){for(var input of panel.querySelectorAll("input,select")){if(!input.reportValidity())return false;}}
        if(step===1&&!form.querySelector('[name="days"]:checked')){status.textContent="Выберите хотя бы один день.";return false;}
        return true;
    }
    document.getElementById("wizard-next").addEventListener("click",function(){if(validStep()&&step<2)tab(steps[step+1]);});
    document.getElementById("wizard-back").addEventListener("click",function(){if(step>0)tab(steps[step-1]);});
    form.addEventListener("submit",function(event){if(step!==2){event.preventDefault();if(validStep())tab(steps[step+1]);}});
}
tab("basic");refresh();
}());
