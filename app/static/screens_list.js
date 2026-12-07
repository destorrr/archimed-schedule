(function(){
"use strict";
var list=document.getElementById("screens-list"),search=document.getElementById("screen-search"),org=document.getElementById("screen-org"),table=document.getElementById("screen-table"),cards=document.getElementById("screen-cards"),mode="table";
function refresh(){
    var query=search.value.trim().toLocaleLowerCase("ru"),selected=org?org.value:"",visible=0;
    list.querySelectorAll("[data-screen-row]").forEach(function(row){
        row.hidden=!!((selected&&row.dataset.org!==selected)||row.dataset.search.toLocaleLowerCase("ru").indexOf(query)===-1);
        if(!row.hidden&&row.closest(mode==="table"?"#screen-table":"#screen-cards"))visible++;
    });
    table.hidden=mode!=="table";cards.hidden=mode!=="cards";
    document.getElementById("screen-count").textContent="Показано: "+visible;
    document.getElementById("screen-empty").hidden=visible!==0;
    list.querySelectorAll("[data-screen-view]").forEach(function(button){
        var active=button.dataset.screenView===mode;
        button.setAttribute("aria-pressed",String(active));button.classList.toggle("btn-primary",active);button.classList.toggle("btn-outline-secondary",!active);
    });
}
search.addEventListener("input",refresh);if(org)org.addEventListener("change",refresh);
list.querySelectorAll("[data-screen-view]").forEach(function(button){button.addEventListener("click",function(){mode=button.dataset.screenView;refresh();});});
var create=document.querySelector("[data-create-screen]");
if(create)create.addEventListener("submit",function(event){
    var value=create.elements.target_org.value;
    if(!/^\d+$/.test(value)){event.preventDefault();return;}
    event.preventDefault();window.location.assign("/admin/organizations/"+value+"/displays/new");
});
refresh();
}());
