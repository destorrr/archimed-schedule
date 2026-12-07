/* ES5 + XMLHttpRequest, no CDN, WebSocket, fetch or modern syntax. */
(function(){
"use strict";
var root=document.getElementById("board"), slug=root.getAttribute("data-slug"),
    current=JSON.parse(document.getElementById("initial").textContent), page=0, timer=null,
    clock=null, disconnected=false;
var preview=root.getAttribute("data-preview")==="true";
var cacheKey="archimed-schedule:v1:"+slug;
function usable(value){
    return value&&value.enabled===true&&typeof value.version==="string"&&value.style&&
        value.style.rows>=1&&value.style.rows<=30&&value.style.seconds>=3&&value.style.seconds<=300&&
        value.data&&Array.isArray(value.data.rows)&&Array.isArray(value.data.days)&&
        (value.data.status==="ready"||value.data.status==="empty"||value.data.status==="partial")&&
        value.data.rows.every(function(row){return row&&Array.isArray(row.cells)&&row.cells.length===value.data.days.length&&row.cells.every(function(cell){return Array.isArray(cell);});});
}
function recover(){
    try{
        var saved=JSON.parse(localStorage.getItem(cacheKey));
        if(usable(saved))return saved;
    }catch(e){}
    return null;
}
function remember(value){
    try{
        if(usable(value))localStorage.setItem(cacheKey,JSON.stringify(value));
        else localStorage.removeItem(cacheKey);
    }catch(e){}
}
function node(tag,parent,value){var e=document.createElement(tag);if(value!==undefined)e.textContent=value;parent.appendChild(e);return e;}
function pad(n){return n<10?"0"+n:String(n);}
function clinicClock(){var d=new Date(Date.now()+7*3600000);return pad(d.getUTCDate())+"."+pad(d.getUTCMonth()+1)+"."+d.getUTCFullYear()+" "+pad(d.getUTCHours())+":"+pad(d.getUTCMinutes());}
function contrast(hex){
    var n=parseInt(hex.slice(1),16),r=(n>>16)&255,g=(n>>8)&255,b=n&255;
    function linear(v){v=v/255;return v<=0.04045?v/12.92:Math.pow((v+0.055)/1.055,2.4);}
    return 0.2126*linear(r)+0.7152*linear(g)+0.0722*linear(b)>0.179?"#172033":"#ffffff";
}
function render(){
    root.textContent="";clock=null;
    if(!current.enabled){root.style.background="#ffffff";root.style.color="#172033";root.style.fontSize="2.5vw";node("h1",root,"Информационное табло временно недоступно");if(current.unavailable)node("p",root,"Нет связи с сервером. Сохранённое расписание отсутствует.");return;}
    var s=current.style,d=current.data,i,j,header=node("header",root),daily=d.days.length===1;
    root.style.background=s.background;root.style.color=s.foreground;
    root.style.fontSize=(s.font_size/19.2)+"vw";
    var headerColor=s.header_color||"#164b63";
    header.style.background=headerColor;header.style.color=contrast(headerColor);
    var title=node("div",header);title.className="board-title";
    if(current.logo_url){var img=node("img",title);img.className="logo";img.src=current.logo_url;img.alt="Логотип";}
    var heading=node("div",title);node("h1",heading,s.heading);
    if(d.days.length)node("div",heading,d.days[0].label+(daily?"":" — "+d.days[d.days.length-1].label)).className="period";
    if(s.show_clock){clock=node("div",header,clinicClock());clock.className="clock";}
    if(disconnected){node("div",root,"Нет связи с сервером. Последние полученные данные за "+current.date+".").id="offline";}
    if(d.status==="pending")node("p",root,"Расписание ещё не загружено").className="notice";
    if(d.status==="partial")node("p",root,"Часть дат не покрыта последней загрузкой").className="notice";
    var content=node("div",root);content.className="board-content";
    var footer=node("footer",root),updated=node("span",footer),message=node("span",footer,s.footer),counter=node("span",footer);
    footer.style.background=headerColor;footer.style.color=contrast(headerColor);
    message.className="footer-message";counter.className="page-number";
    if(s.show_updated&&d.updated){var u=new Date(d.updated);var local=new Date(u.getTime()+7*3600000);updated.textContent="Обновлено: "+pad(local.getUTCDate())+"."+pad(local.getUTCMonth()+1)+" "+pad(local.getUTCHours())+":"+pad(local.getUTCMinutes());}
    if(!d.rows.length){if(d.status==="empty"){node("p",content,s.empty_message);node("p",content,s.empty_detail);}return;}
    var table=node("table",content);table.className=daily?"daily":"weekly";
    var head=node("tr",node("thead",table));node("th",head,"Кабинет");node("th",head,"Врач / специальность");
    for(j=0;j<d.days.length;j++){
        var day=d.days[j],th=node("th",head,daily?"Время приёма":day.label);
        if(!daily&&day.weekday)node("small",th,day.weekday).className="weekday";
        if(!daily&&s.highlight_today&&day.today){th.className="today-head";th.style.background=s.accent_heading||"#21698c";th.style.color=contrast(s.accent_heading||"#21698c");}
    }
    var body=node("tbody",table);
    function makeRow(r){
        var tr=node("tr",body),cell=node("td",tr),k,n;
        node("strong",cell,r.room).className="room-number";node("small",cell,r.building);
        cell=node("td",tr);node("strong",cell,r.doctor);node("small",cell,[r.specialty,r.degree].filter(Boolean).join(" · "));
        for(k=0;k<r.cells.length;k++){
            cell=node("td",tr);cell.className="time-cell";
            if(!daily&&s.highlight_today&&d.days[k].today){cell.style.background=s.accent;cell.style.color=contrast(s.accent);}
            var times=d.days[k].covered?(r.cells[k].length?r.cells[k]:["—"]):["Нет данных"];
            for(n=0;n<times.length;n++)node("div",cell,times[n]).className="interval";
        }
        return tr;
    }
    // Measure real rows at the final column widths, then pack complete rows.
    var rows=[],heights=[],groups=[],group=[],used=0,limit;
    for(i=0;i<d.rows.length;i++)rows.push(makeRow(d.rows[i]));
    var available=content.getBoundingClientRect().height;
    if(available<=0)available=Math.max(1,window.innerHeight-header.offsetHeight-footer.offsetHeight-60);
    limit=Math.max(1,available-head.getBoundingClientRect().height-2);
    for(i=0;i<rows.length;i++)heights.push(rows[i].getBoundingClientRect().height);
    for(i=0;i<rows.length;i++){
        if(group.length&&(group.length>=s.rows||used+heights[i]>limit)){groups.push(group);group=[];used=0;}
        group.push(i);used+=heights[i];
    }
    if(group.length)groups.push(group);
    page=page%groups.length;
    body.textContent="";
    for(i=0;i<groups[page].length;i++){
        var row=rows[groups[page][i]];
        if(i%2===0&&s.stripe_color)row.style.background=s.stripe_color;
        body.appendChild(row);
    }
    // An unusually tall single row can require a smaller font to remain intact.
    if(table.getBoundingClientRect().height>available&&groups[page].length===1){
        var ratio=available/table.getBoundingClientRect().height;
        table.style.fontSize=Math.max(0.1,ratio*0.95)+"em";
    }
    counter.textContent="Страница "+(page+1)+" / "+groups.length;
    if(groups.length>1){
        var progress=node("div",footer);progress.className="page-progress";
        var bar=node("div",progress);bar.style.animationDuration=s.seconds+"s";
    }
}
function rotate(){clearTimeout(timer);if(current.enabled){timer=setTimeout(function(){page++;render();var content=root.querySelector(".board-content");if(content)content.className+=" page-enter";rotate();},current.style.seconds*1000);}}
function request(method,path,done){
    var xhr=new XMLHttpRequest(), finished=false;
    function finish(ok){if(finished)return;finished=true;done(ok,xhr);}
    xhr.open(method,path,true);xhr.timeout=10000;
    xhr.onreadystatechange=function(){if(xhr.readyState===4)finish(xhr.status>=200&&xhr.status<300);};
    xhr.onerror=xhr.ontimeout=function(){finish(false);};xhr.send(null);
}
function poll(){
    request("GET","/api/displays/"+encodeURIComponent(slug)+"/snapshot",function(ok,xhr){
        var next;
        if(ok){try{next=JSON.parse(xhr.responseText);}catch(e){ok=false;}}
        if(xhr.status===404||xhr.status===403||xhr.status===401){next={enabled:false,version:"missing"};ok=true;}
        if(ok&&next&&typeof next.version==="string"){
            var changed=current.version!==next.version, wasOffline=disconnected;
            var reset=!current.enabled||!next.enabled||current.date!==next.date||(current.enabled&&next.enabled&&current.style.rows!==next.style.rows);
            disconnected=false;
            remember(next);
            if(changed){var speedChanged=current.enabled&&next.enabled&&current.style.seconds!==next.style.seconds;current=next;if(reset)page=0;render();if(reset||speedChanged)rotate();}
            else if(wasOffline)render();
        }else if(!disconnected){disconnected=true;render();}
        request("POST","/api/displays/"+encodeURIComponent(slug)+"/heartbeat",function(){});
        setTimeout(poll,15000);
    });
}
if(!preview&&current.unavailable===true){
    disconnected=true;
    var cached=recover();
    if(cached)current=cached;
}else if(!preview)remember(current);
if(preview&&root.getAttribute("data-embedded")==="true"){
    window.addEventListener("message",function(event){
        if(event.origin!==window.location.origin||event.source!==window.parent||!event.data||event.data.type!=="schedule-draft")return;
        var next=event.data.payload;
        if(!next||!next.enabled||!next.style||!next.data)return;
        current=next;page=0;render();rotate();
    });
}
window.addEventListener("resize",function(){page=0;render();rotate();});
render();rotate();
// Older TV browsers use Arial; remeasure after a supported webfont finishes loading.
if(document.fonts&&document.fonts.ready){document.fonts.ready.then(function(){page=0;render();rotate();});}
setInterval(function(){if(clock)clock.textContent=clinicClock();},1000);if(!preview)poll();
}());