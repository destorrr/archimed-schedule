/* Apply a preset to the current form, never save automatically. */
(function(){
"use strict";
document.querySelectorAll(".theme-picker").forEach(function(picker){
    var themes=JSON.parse(picker.getAttribute("data-themes")),form=picker.closest("form");
    picker.querySelectorAll("[data-theme]").forEach(function(button){
        button.addEventListener("click",function(){
            var theme=themes[button.getAttribute("data-theme")];
            Object.keys(theme).forEach(function(key){
                var field=form.elements["style_"+key],override=form.elements["override_"+key];
                if(field){field.value=theme[key];field.dispatchEvent(new Event("change",{bubbles:true}));}
                if(override)override.checked=true;
            });
        });
    });
});
}());
