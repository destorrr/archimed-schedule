/* Small shared admin helpers; no new dependencies. */
(function(){
"use strict";
document.querySelectorAll("[data-dialog]").forEach(function(button){
    button.addEventListener("click",function(){
        var dialog=document.getElementById(button.dataset.dialog);
        if(dialog&&!dialog.open)dialog.showModal();
    });
});
document.querySelectorAll(".admin-dialog").forEach(function(dialog){
    dialog.querySelectorAll("[data-close-dialog]").forEach(function(button){
        button.addEventListener("click",function(){dialog.close();});
    });
    dialog.addEventListener("close",function(){
        dialog.querySelectorAll("form").forEach(function(form){form.reset();});
        dialog.querySelectorAll("[data-role-form]").forEach(function(form){form.elements.role.dispatchEvent(new Event("change"));});
    });
});
document.querySelectorAll("[data-filter-table]").forEach(function(panel){
    var input=panel.querySelector("[data-table-search]"),rows=panel.querySelectorAll("[data-search-row]"),count=panel.querySelector("[data-table-count]"),empty=panel.querySelector("[data-empty-row]");
    function filter(){
        var query=input.value.trim().toLocaleLowerCase("ru"),visible=0;
        rows.forEach(function(row){row.hidden=row.textContent.toLocaleLowerCase("ru").indexOf(query)===-1;if(!row.hidden)visible++;});
        count.textContent="Показано: "+visible+" из "+rows.length;
        empty.hidden=visible!==0;
    }
    input.addEventListener("input",filter);filter();
});
document.querySelectorAll("[data-role-form]").forEach(function(form){
    var role=form.elements.role,org=form.elements.organization_id,label=form.querySelector("[data-org-field]");
    function update(){var admin=role.value==="admin";label.hidden=admin;org.required=!admin;org.disabled=admin;if(admin)org.value="";}
    role.addEventListener("change",update);update();
});
}());
