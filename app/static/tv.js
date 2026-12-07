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
function render(){
    root.textContent="";clock=null;
    if(!current.enabled){root.style.background="#ffffff";root.style.color="#172033";root.style.fontSize="2.5vw";node("h1",root,"Информационное табло временно недоступно");if(current.unavailable)node("p",root,"Нет связи с сервером. Сохранённое расписание отсутствует.");return;}
    var s=current.style,d=current.data,i,j,r,tr,cell,table,head,header=node("header",root);
    root.style.background=s.background;root.style.color=s.foreground;root.style.fontSize=(s.font_size/19.2)+"vw";
    if(current.logo_url){var img=node("img",header);img.className="logo";img.src=current.logo_url;img.alt="Логотип";}
    node("h1",header,s.heading);
    if(s.show_clock){clock=node("div",root,clinicClock());clock.className="meta";}
    if(s.show_updated&&d.updated){var u=new Date(d.updated);var local=new Date(u.getTime()+7*3600000);node("div",root,"Обновлено: "+pad(local.getUTCDate())+"."+pad(local.getUTCMonth()+1)+" "+pad(local.getUTCHours())+":"+pad(local.getUTCMinutes())).className="meta";}
    if(disconnected){node("div",root,"Нет связи с сервером. Последние полученные данные за "+current.date+".").id="offline";}
    if(d.status==="pending")node("p",root,"Расписание ещё не загружено");
    if(d.status==="partial")node("p",root,"Часть дат не покрыта последней загрузкой");
    if(d.rows.length){
        table=node("table",root);head=node("tr",node("thead",table));node("th",head,"Кабинет");node("th",head,"Врач");
        for(j=0;j<d.days.length;j++){cell=node("th",head,d.days[j].label);if(s.highlight_today&&d.days[j].today)cell.style.background=s.accent;}
        var body=node("tbody",table), pages=Math.ceil(d.rows.length/s.rows);
        page=page%pages;
        for(i=page*s.rows;i<Math.min((page+1)*s.rows,d.rows.length);i++){
            r=d.rows[i];tr=node("tr",body);cell=node("td",tr);node("div",cell,r.building);node("strong",cell,r.room);
            cell=node("td",tr);node("strong",cell,r.doctor);node("br",cell);node("small",cell,r.specialty+" "+r.degree);
            for(j=0;j<r.cells.length;j++){cell=node("td",tr,d.days[j].covered?(r.cells[j].join(", ")||"—"):"Нет данных");if(s.highlight_today&&d.days[j].today)cell.style.background=s.accent;}
        }
        node("div",root,"Страница "+(page+1)+" / "+pages).className="meta";
    }else if(d.status==="empty"){node("p",root,s.empty_message);node("p",root,s.empty_detail);}
    node("footer",root,s.footer);
}
function rotate(){clearTimeout(timer);if(current.enabled){timer=setTimeout(function(){page++;render();rotate();},current.style.seconds*1000);}}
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
render();rotate();setInterval(function(){if(clock)clock.textContent=clinicClock();},1000);if(!preview)poll();
}());