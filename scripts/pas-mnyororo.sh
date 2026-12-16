#!/usr/bin/env bash
# PAS - Mnyororo wa Fedha (Termux). Matumizi: bash scripts/pas-mnyororo.sh [folda-ya-repo]
# Ni salama kuendesha tena. Haipush; inacommit tu.
set -u
REPO="${1:-$HOME/PAS-website-upgrade}"
cd "$REPO" 2>/dev/null || { echo "Folda haipo: $REPO"; exit 1; }
git rev-parse --is-inside-work-tree >/dev/null 2>&1 || { echo "Hii si repo ya git"; exit 1; }

mkdir -p "$HOME/PAS-backups"
BK="$HOME/PAS-backups/PAS-mnyororo-$(date +%Y%m%d-%H%M).tgz"
tar czf "$BK" . 2>/dev/null && echo "== Backup: $BK"

# Pata folda ya app.html (au app/ au mzizi)
APP="$(find . -maxdepth 2 -name app.html -not -path './.git/*' | head -1)"
if [ -n "$APP" ]; then DIR="$(dirname "$APP")"; elif [ -d app ]; then DIR="app"; else DIR="."; fi
PAGE="$DIR/mnyororo-wa-fedha.html"
echo "== Ukurasa utaandikwa: $PAGE"

cat > "$PAGE" <<'HTMLEOF'
<!DOCTYPE html>
<html lang="sw">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Mnyororo wa Fedha - PAS (Demo)</title>
<style>
:root{--bg:#f5f6f8;--card:#fff;--ink:#1d2433;--mut:#667085;--line:#e4e7ec;--red:#c0262d;--redbg:#fdecec;--amb:#b45309;--ambbg:#fff4e0;--grn:#14783d;--grnbg:#e6f6ec;--brand:#0b5d3b}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
.demo{position:sticky;top:0;z-index:50;background:#b45309;color:#fff;text-align:center;padding:6px 10px;font-weight:600;font-size:13px}
header{padding:16px 14px 6px;max-width:980px;margin:auto}
h1{margin:0;font-size:22px;color:var(--brand)}
.sub{color:var(--mut);font-size:13px;margin-top:2px}
main{max-width:980px;margin:auto;padding:8px 14px 60px}
.sum{display:grid;grid-template-columns:repeat(2,1fr);gap:8px;margin:10px 0}
@media(min-width:700px){.sum{grid-template-columns:repeat(5,1fr)}}
.sum div{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px}
.sum b{display:block;font-size:17px}
.sum span{font-size:12px;color:var(--mut)}
.sum .r b{color:var(--red)}
.bar{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0}
button,.btn{border:1px solid var(--line);background:#fff;color:var(--ink);padding:9px 12px;border-radius:9px;font:600 13px inherit;cursor:pointer}
button.p{background:var(--brand);color:#fff;border-color:var(--brand)}
select,input,textarea{font:inherit;padding:8px;border:1px solid var(--line);border-radius:8px;width:100%}
.filters{display:flex;gap:6px;flex-wrap:wrap;margin:6px 0}
.filters button.on{background:var(--ink);color:#fff}
.note{background:#eef4ff;border:1px solid #cfdcff;border-radius:10px;padding:10px;font-size:13px;margin:10px 0}
.cards{display:grid;gap:10px}
@media(min-width:700px){.cards{grid-template-columns:1fr 1fr}}
.card{background:var(--card);border:1px solid var(--line);border-left:6px solid var(--grn);border-radius:12px;padding:12px;cursor:pointer}
.card.red{border-left-color:var(--red)}.card.amber{border-left-color:var(--amb)}
.card h3{margin:0 0 2px;font-size:16px}
.meta{font-size:12px;color:var(--mut)}
.pill{display:inline-block;border-radius:99px;padding:2px 9px;font-size:12px;font-weight:700;margin:4px 4px 0 0}
.pill.red{background:var(--redbg);color:var(--red)}.pill.amber{background:var(--ambbg);color:var(--amb)}.pill.green{background:var(--grnbg);color:var(--grn)}.pill.gray{background:#eef0f3;color:#475467}
.kv{display:grid;grid-template-columns:1fr 1fr;gap:4px 10px;margin-top:8px;font-size:13px}
.kv span{color:var(--mut)}
.step{margin:10px 0}.step .l{display:flex;justify-content:space-between;font-size:13px}
.track{height:10px;background:#eceff3;border-radius:6px;overflow:hidden}.fill{height:100%;background:var(--brand)}
.fill.w{background:#2563eb}.fill.v{background:#7c3aed}
dialog{border:none;border-radius:14px;max-width:560px;width:calc(100% - 20px);padding:16px}
dialog::backdrop{background:rgba(0,0,0,.45)}
.al{border-radius:8px;padding:8px 10px;margin:6px 0;font-size:13px}
.al.red{background:var(--redbg);color:#7a1217}.al.amber{background:var(--ambbg);color:#7a3d03}
.err{color:var(--red);font-size:13px;white-space:pre-wrap}
</style>
</head>
<body>
<div class="demo">DEMO YA MAJARIBIO - si mfumo rasmi wa serikali. Data zenye alama "Mfano" ni za kubuni.</div>
<header>
  <h1>Mnyororo wa Fedha</h1>
  <div class="sub">Kila shilingi ina njia: Bajeti &rarr; Kutolewa &rarr; Ahadi (LPO) &rarr; Malipo &rarr; Mpokeaji &rarr; Uthibitisho wa kazi &rarr; Mrejesho wa wananchi</div>
</header>
<main>
  <div class="sum" id="sum"></div>

  <div class="bar">
    <button class="p" id="btnImport">Ingiza CSV</button>
    <button id="btnTpl">Pakua kiolezo cha CSV</button>
    <button id="btnExp">Hamisha tahadhari (CSV)</button>
    <button id="btnReset">Rudisha data ya mfano</button>
    <input type="file" id="file" accept=".csv,text/csv" hidden>
  </div>
  <div class="err" id="errs"></div>

  <div class="note">
    <b>Tahadhari inaonyesha, mkaguzi anaamua.</b> Mfumo hauzuii malipo wenyewe; unaonyesha mahali fedha zimepita kazi iliyothibitishwa.
    Data ya CSV inatoka kwa taasisi; PAS haithibitishi usahihi wake. Inapaswa kulinganishwa na mifumo rasmi (GePG, NeST).
  </div>

  <div class="filters" id="filters"></div>
  <div class="cards" id="cards"></div>
</main>

<dialog id="dlg"></dialog>

<script>
(function(){
"use strict";
var KEY="pas_mnyororo_v1";
var TZS=function(n){return "TZS "+Number(n||0).toLocaleString("en-US");};
function esc(s){return String(s==null?"":s).replace(/[&<>"']/g,function(c){return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c];});}

var SAMPLE=[
 {mstari:"M-001",taasisi:"Wizara ya Maji (Mfano)",mradi:"Mradi wa Maji, Kijiji cha Mfano A",bajeti:450e6,kutolewa:450e6,tarehe:"2026-03-10",ahadi:450e6,malipo:430e6,mpokeaji:"Kampuni ya Mfano Ujenzi Ltd",akaunti:"0150-XXXX-01",rejea:"BNK-REF-001",ripoti:100,uth:40,huru:false,malalamiko:7},
 {mstari:"M-002",taasisi:"Wizara ya Afya (Mfano)",mradi:"Zahanati ya Mfano B",bajeti:120e6,kutolewa:60e6,tarehe:"2026-04-02",ahadi:100e6,malipo:55e6,mpokeaji:"Mfano Medical Works",akaunti:"0150-XXXX-02",rejea:"BNK-REF-002",ripoti:50,uth:50,huru:true,malalamiko:0},
 {mstari:"M-003",taasisi:"Wakala wa Barabara (Mfano)",mradi:"Barabara ya Mfano C",bajeti:800e6,kutolewa:300e6,tarehe:"2026-02-15",ahadi:800e6,malipo:350e6,mpokeaji:"Mfano Roads Co.",akaunti:"0150-XXXX-03",rejea:"BNK-REF-003",ripoti:35,uth:30,huru:true,malalamiko:1},
 {mstari:"M-004",taasisi:"Wizara ya Elimu (Mfano)",mradi:"Shule ya Msingi ya Mfano D",bajeti:90e6,kutolewa:90e6,tarehe:"2026-05-20",ahadi:95e6,malipo:40e6,mpokeaji:"Mfano Builders",akaunti:"0150-XXXX-04",rejea:"",ripoti:45,uth:45,huru:true,malalamiko:1},
 {mstari:"M-005",taasisi:"Wizara ya Ujenzi (Mfano)",mradi:"Daraja la Mfano E",bajeti:250e6,kutolewa:250e6,tarehe:"2026-01-12",ahadi:250e6,malipo:245e6,mpokeaji:"Mfano Bridges Ltd",akaunti:"0150-XXXX-05",rejea:"BNK-REF-005",ripoti:100,uth:98,huru:true,malalamiko:0},
 {mstari:"M-006",taasisi:"Halmashauri ya Mfano",mradi:"Soko la Mfano F",bajeti:60e6,kutolewa:0,tarehe:"",ahadi:0,malipo:0,mpokeaji:"",akaunti:"",rejea:"",ripoti:0,uth:0,huru:false,malalamiko:0}
].map(function(r){r.chanzo="Mfano (DEMO)";r.hoja=null;return r;});

function load(){try{var s=localStorage.getItem(KEY);if(s){var a=JSON.parse(s);if(Array.isArray(a))return a;}}catch(e){}return JSON.parse(JSON.stringify(SAMPLE));}
function save(){try{localStorage.setItem(KEY,JSON.stringify(rows));}catch(e){}}
var rows=load(), filter="all";

/* ---------- Sheria za tahadhari ---------- */
function evalRow(r){
  var a=[], pay=r.malipo, base=r.ahadi>0?r.ahadi:r.bajeti;
  var payPct=base>0?pay/base*100:0;
  if(pay>r.kutolewa) a.push({l:"red",m:"Malipo ("+TZS(pay)+") yamezidi fedha zilizotolewa Hazina ("+TZS(r.kutolewa)+")."});
  if(r.ahadi>0&&pay>r.ahadi) a.push({l:"red",m:"Malipo yamezidi ahadi (LPO)."});
  if(pay>0&&payPct-r.uth>15) a.push({l:"red",m:"Malipo ni "+payPct.toFixed(0)+"% ya ahadi, lakini kazi iliyothibitishwa ni "+r.uth+"%."});
  if(r.ripoti-r.uth>=30) a.push({l:"red",m:"Ripoti rasmi inasema "+r.ripoti+"%, uthibitisho wa eneo unasema "+r.uth+"%."});
  if(r.malalamiko>=3&&pay>0) a.push({l:"red",m:"Malalamiko "+r.malalamiko+" ya wananchi kuhusu mradi uliolipwa."});
  if(!r.huru&&payPct>=80) a.push({l:"red",m:"ZUIA malipo ya mwisho hadi mtu huru athibitishe kazi."});
  if(r.ahadi>r.bajeti) a.push({l:"amber",m:"Ahadi (LPO) imezidi bajeti."});
  if(r.kutolewa>r.bajeti) a.push({l:"amber",m:"Kilichotolewa kimezidi bajeti."});
  if(pay>0&&(!r.mpokeaji||!r.akaunti||!r.rejea)) a.push({l:"amber",m:"Mpokeaji, akaunti au rejea ya benki haijakamilika."});
  if(r.kutolewa>0&&!r.tarehe) a.push({l:"amber",m:"Tarehe ya kutolewa Hazina haipo."});
  return a;
}
function level(a){return a.some(function(x){return x.l==="red";})?"red":(a.length?"amber":"green");}
var LBL={red:"Tahadhari nyekundu",amber:"Angalia",green:"Hakuna tahadhari"};

/* ---------- Mchoro ---------- */
function pct(n,d){return d>0?Math.min(100,Math.round(n/d*100)):0;}
function renderSum(){
  var b=0,k=0,m=0,red=0;
  rows.forEach(function(r){b+=r.bajeti;k+=r.kutolewa;m+=r.malipo;if(level(evalRow(r))==="red")red++;});
  document.getElementById("sum").innerHTML=
   "<div><b>"+esc(TZS(b))+"</b><span>Bajeti</span></div>"+
   "<div><b>"+esc(TZS(k))+"</b><span>Kilichotolewa</span></div>"+
   "<div><b>"+esc(TZS(m))+"</b><span>Kilicholipwa</span></div>"+
   "<div><b>"+rows.length+"</b><span>Mistari ya bajeti</span></div>"+
   "<div class='r'><b>"+red+"</b><span>Tahadhari nyekundu</span></div>";
}
function renderFilters(){
  var defs=[["all","Yote"],["red","Nyekundu"],["amber","Angalia"],["green","Sawa"]];
  var el=document.getElementById("filters");
  el.innerHTML=defs.map(function(d){return "<button data-f='"+d[0]+"' class='"+(filter===d[0]?"on":"")+"'>"+d[1]+"</button>";}).join("");
}
function renderCards(){
  var html=rows.map(function(r,i){
    var a=evalRow(r),lv=level(a);
    if(filter!=="all"&&filter!==lv)return "";
    var closed=r.hoja&&r.hoja.hali==="Imefungwa";
    return "<div class='card "+lv+"' data-i='"+i+"'>"+
      "<h3>"+esc(r.mradi)+"</h3><div class='meta'>"+esc(r.taasisi)+" &middot; "+esc(r.mstari||"")+"</div>"+
      "<span class='pill "+lv+"'>"+LBL[lv]+(a.length?" ("+a.length+")":"")+"</span>"+
      (closed?"<span class='pill gray'>Imefungwa na mkaguzi</span>":"")+
      "<span class='pill gray'>"+esc(r.chanzo)+"</span>"+
      "<div class='kv'><span>Bajeti</span><b>"+esc(TZS(r.bajeti))+"</b>"+
      "<span>Kutolewa</span><b>"+esc(TZS(r.kutolewa))+"</b>"+
      "<span>Malipo</span><b>"+esc(TZS(r.malipo))+"</b>"+
      "<span>Kazi iliyothibitishwa</span><b>"+r.uth+"%"+(r.huru?"":" (si huru)")+"</b>"+
      "<span>Malalamiko</span><b>"+r.malalamiko+"</b></div></div>";
  }).join("");
  document.getElementById("cards").innerHTML=html||"<div class='meta'>Hakuna mistari kwenye kichujio hiki.</div>";
}
function step(label,val,w,cls){
  return "<div class='step'><div class='l'><span>"+label+"</span><b>"+val+"</b></div><div class='track'><div class='fill "+(cls||"")+"' style='width:"+w+"%'></div></div></div>";
}
function openDetail(i){
  var r=rows[i],a=evalRow(r),lv=level(a),dlg=document.getElementById("dlg");
  var h="<h2 style='margin:0'>"+esc(r.mradi)+"</h2><div class='meta'>"+esc(r.taasisi)+" &middot; "+esc(r.mstari||"")+" &middot; "+esc(r.chanzo)+"</div>";
  h+="<span class='pill "+lv+"'>"+LBL[lv]+"</span>";
  h+=step("Bajeti",esc(TZS(r.bajeti)),100)+
     step("Kutolewa Hazina"+(r.tarehe?" ("+esc(r.tarehe)+")":""),esc(TZS(r.kutolewa)),pct(r.kutolewa,r.bajeti))+
     step("Ahadi (LPO)",esc(TZS(r.ahadi)),pct(r.ahadi,r.bajeti),"w")+
     step("Malipo",esc(TZS(r.malipo)),pct(r.malipo,r.bajeti),"w")+
     step("Kazi iliyothibitishwa"+(r.huru?" (huru)":" (si huru)"),r.uth+"%",r.uth,"v")+
     step("Ripoti rasmi ya taasisi",r.ripoti+"%",r.ripoti,"v");
  h+="<div class='kv'><span>Mpokeaji</span><b>"+esc(r.mpokeaji||"-")+"</b><span>Akaunti</span><b>"+esc(r.akaunti||"-")+"</b><span>Rejea ya benki</span><b>"+esc(r.rejea||"-")+"</b><span>Malalamiko ya wananchi</span><b>"+r.malalamiko+"</b></div>";
  h+="<h3 style='margin:14px 0 4px'>Tahadhari</h3>";
  h+=a.length?a.map(function(x){return "<div class='al "+x.l+"'>"+esc(x.m)+"</div>";}).join(""):"<div class='meta'>Hakuna.</div>";
  var hj=r.hoja||{hali:"Wazi",maelezo:""};
  h+="<h3 style='margin:14px 0 4px'>Uamuzi wa mkaguzi</h3>"+
     "<select id='hali'><option"+(hj.hali==="Wazi"?" selected":"")+">Wazi</option><option"+(hj.hali==="Imefungwa"?" selected":"")+">Imefungwa</option></select>"+
     "<textarea id='maelezo' rows='3' placeholder='Maelezo ya mkaguzi (sababu ya uamuzi)' style='margin-top:6px'>"+esc(hj.maelezo)+"</textarea>"+
     (hj.tarehe?"<div class='meta'>Imehifadhiwa: "+esc(hj.tarehe)+"</div>":"")+
     "<div class='bar'><button class='p' id='sv'>Hifadhi</button><button id='cl'>Funga</button></div>";
  dlg.innerHTML=h;
  dlg.querySelector("#sv").onclick=function(){
    rows[i].hoja={hali:dlg.querySelector("#hali").value,maelezo:dlg.querySelector("#maelezo").value,tarehe:new Date().toISOString().slice(0,16).replace("T"," ")};
    save();dlg.close();renderAll();
  };
  dlg.querySelector("#cl").onclick=function(){dlg.close();};
  if(dlg.showModal)dlg.showModal();else dlg.setAttribute("open","");
}
function renderAll(){renderSum();renderFilters();renderCards();}

/* ---------- CSV ---------- */
var COLS=["mstari","taasisi","mradi","bajeti","kutolewa","tarehe_kutolewa","ahadi_lpo","malipo","mpokeaji","akaunti","rejea_benki","ripoti_rasmi_asilimia","uthibitisho_asilimia","uthibitisho_huru","malalamiko"];
function parseCSV(t){
  t=t.replace(/^﻿/,"");
  var first=t.split(/\r?\n/)[0]||"";
  var d=(first.split(";").length>first.split(",").length)?";":",";
  var out=[],row=[],f="",q=false;
  for(var i=0;i<t.length;i++){
    var c=t[i];
    if(q){if(c==='"'){if(t[i+1]==='"'){f+='"';i++;}else q=false;}else f+=c;}
    else if(c==='"')q=true;
    else if(c===d){row.push(f);f="";}
    else if(c==="\n"||c==="\r"){if(c==="\r"&&t[i+1]==="\n")i++;row.push(f);f="";if(row.some(function(x){return x.trim()!=="";}))out.push(row);row=[];}
    else f+=c;
  }
  row.push(f);if(row.some(function(x){return x.trim()!=="";}))out.push(row);
  return out;
}
function toNum(v){var s=String(v==null?"":v).replace(/[,\s]/g,"");if(s==="")return 0;var n=Number(s);return isFinite(n)?n:NaN;}
function importCSV(text,fname){
  var errs=[],t=parseCSV(text);
  if(t.length<2){return {errs:["Faili halina mistari ya data."],n:0};}
  var h=t[0].map(function(x){return x.trim().toLowerCase();});
  ["taasisi","mradi","bajeti"].forEach(function(c){if(h.indexOf(c)<0)errs.push("Safu inayohitajika haipo: "+c);});
  if(errs.length)return {errs:errs,n:0};
  var ix=function(c){return h.indexOf(c);},n=0,stamp=fname+" ("+new Date().toISOString().slice(0,10)+")";
  for(var i=1;i<t.length;i++){
    var x=t[i],g=function(c){var k=ix(c);return k<0?"":(x[k]||"").trim();},bad=[];
    var num=function(c){var v=toNum(g(c));if(isNaN(v)||v<0){bad.push(c);return 0;}return v;};
    var r={mstari:g("mstari"),taasisi:g("taasisi"),mradi:g("mradi"),bajeti:num("bajeti"),kutolewa:num("kutolewa"),tarehe:g("tarehe_kutolewa"),
      ahadi:num("ahadi_lpo"),malipo:num("malipo"),mpokeaji:g("mpokeaji"),akaunti:g("akaunti"),rejea:g("rejea_benki"),
      ripoti:Math.min(100,num("ripoti_rasmi_asilimia")),uth:Math.min(100,num("uthibitisho_asilimia")),
      huru:/^(ndiyo|yes|1|true|ndio)$/i.test(g("uthibitisho_huru")),malalamiko:Math.round(num("malalamiko")),
      chanzo:"CSV: "+stamp,hoja:null};
    if(!r.taasisi||!r.mradi)bad.push("taasisi/mradi");
    if(bad.length){errs.push("Mstari "+(i+1)+" umerukwa (safu zenye tatizo: "+bad.join(", ")+")");continue;}
    if(!r.mstari)r.mstari="CSV-"+Date.now().toString(36)+"-"+i;
    var ex=-1;rows.forEach(function(o,k){if(o.mstari===r.mstari)ex=k;});
    if(ex>=0){r.hoja=rows[ex].hoja;rows[ex]=r;}else rows.push(r);
    n++;
  }
  save();return {errs:errs,n:n};
}
function csvCell(v){var s=String(v==null?"":v);if(/^[=+\-@\t\r]/.test(s))s="'"+s;return /[",\n;]/.test(s)?'"'+s.replace(/"/g,'""')+'"':s;}
function download(name,text){
  var a=document.createElement("a");a.href=URL.createObjectURL(new Blob(["﻿"+text],{type:"text/csv;charset=utf-8"}));
  a.download=name;document.body.appendChild(a);a.click();setTimeout(function(){URL.revokeObjectURL(a.href);a.remove();},500);
}

/* ---------- Matukio ---------- */
document.getElementById("filters").addEventListener("click",function(e){var f=e.target.getAttribute("data-f");if(f){filter=f;renderAll();}});
document.getElementById("cards").addEventListener("click",function(e){var c=e.target.closest(".card");if(c)openDetail(+c.getAttribute("data-i"));});
document.getElementById("btnImport").onclick=function(){document.getElementById("file").click();};
document.getElementById("file").addEventListener("change",function(e){
  var f=e.target.files[0];if(!f)return;
  var rd=new FileReader();
  rd.onload=function(){var res=importCSV(String(rd.result),f.name);
    document.getElementById("errs").textContent=(res.n?"Nimeingiza mistari "+res.n+".\n":"")+res.errs.join("\n");renderAll();};
  rd.readAsText(f);e.target.value="";
});
document.getElementById("btnTpl").onclick=function(){
  download("mnyororo-kiolezo.csv",COLS.join(",")+"\nM-100,Taasisi ya Mfano,Mradi wa Mfano,100000000,50000000,2026-06-01,90000000,40000000,Mpokeaji wa Mfano,0150-XXXX,BNK-REF-100,45,40,hapana,2\n");
};
document.getElementById("btnExp").onclick=function(){
  var L=["mstari,mradi,taasisi,kiwango,tahadhari,uamuzi_wa_mkaguzi"];
  rows.forEach(function(r){var a=evalRow(r);if(!a.length)return;
    L.push([r.mstari,r.mradi,r.taasisi,level(evalRow(r)),a.map(function(x){return x.m;}).join(" | "),r.hoja?r.hoja.hali+": "+r.hoja.maelezo:"Wazi"].map(csvCell).join(","));});
  download("mnyororo-tahadhari.csv",L.join("\n")+"\n");
};
document.getElementById("btnReset").onclick=function(){
  if(!confirm("Kurudisha data ya mfano na kufuta data yote iliyoingizwa?"))return;
  rows=JSON.parse(JSON.stringify(SAMPLE));save();document.getElementById("errs").textContent="";renderAll();
};
renderAll();
window.__PAS_MNYORORO={evalRow:evalRow,level:level,parseCSV:parseCSV};
})();
</script>
</body>
</html>
HTMLEOF

mkdir -p docs/templates
cat > docs/templates/mnyororo-kiolezo.csv <<'EOF'
mstari,taasisi,mradi,bajeti,kutolewa,tarehe_kutolewa,ahadi_lpo,malipo,mpokeaji,akaunti,rejea_benki,ripoti_rasmi_asilimia,uthibitisho_asilimia,uthibitisho_huru,malalamiko
M-100,Taasisi ya Mfano,Mradi wa Mfano,100000000,50000000,2026-06-01,90000000,40000000,Mpokeaji wa Mfano,0150-XXXX,BNK-REF-100,45,40,hapana,2
EOF

cat > docs/MNYORORO_WA_FEDHA.md <<'EOF'
# Mnyororo wa Fedha (demo)

Ukurasa: `mnyororo-wa-fedha.html` (kando ya `app.html`). **Demo ya majaribio, si mfumo rasmi.** Data ya mfano imewekwa alama "Mfano (DEMO)".

## Njia ya fedha kwa kila mstari wa bajeti
Bajeti -> Kutolewa Hazina (tarehe, kiasi) -> Ahadi (LPO) -> Malipo -> Mpokeaji (akaunti, rejea ya benki) -> Uthibitisho wa kazi -> Mrejesho wa wananchi.

## Sheria za tahadhari
**Nyekundu**
- Malipo yamezidi fedha zilizotolewa Hazina.
- Malipo yamezidi ahadi (LPO).
- Malipo (% ya ahadi) yamezidi kazi iliyothibitishwa kwa zaidi ya pointi 15.
- Ripoti rasmi inatofautiana na uthibitisho wa eneo kwa pointi 30 au zaidi.
- Malalamiko 3 au zaidi kuhusu mradi uliolipwa.
- Malipo yamefika 80% au zaidi bila uthibitisho huru ("ZUIA malipo ya mwisho").

**Njano (angalia)**
- Ahadi au kilichotolewa kimezidi bajeti.
- Mpokeaji, akaunti au rejea ya benki haijakamilika.
- Tarehe ya kutolewa Hazina haipo.

Mfumo unaonyesha, **mkaguzi anaamua** (Wazi/Imefungwa pamoja na maelezo). Hauzuii malipo wenyewe.

## Uingizaji wa CSV
Tumia `docs/templates/mnyororo-kiolezo.csv`. Safu zinazohitajika: `taasisi`, `mradi`, `bajeti`. Zingine ni hiari (namba tupu = 0).
`uthibitisho_huru`: ndiyo/hapana. Mstari wenye `mstari` uleule husasishwa. Mistari mibaya inarukwa na kuorodheshwa.
Data ya CSV inatoka kwa taasisi: PAS haithibitishi usahihi wake. Ilinganishwe na GePG na NeST.

## Hatua zinazofuata
- [ ] Kuunganisha `malalamiko` na mfumo halisi wa malalamiko wa PAS kwa kitambulisho cha mradi.
- [ ] Kusoma data moja kwa moja kutoka GePG/NeST badala ya CSV.
- [ ] Kuhamisha hifadhi kutoka `localStorage` hadi backend (PostgreSQL) yenye kumbukumbu ya ukaguzi (hash-chain).
EOF

# Kiungo kwenye kurasa zilizopo (hakivunji kilichopo)
python3 - "$DIR" <<'PY'
import os, sys, glob, re
d = sys.argv[1]
page = os.path.join(d, "mnyororo-wa-fedha.html")
targets = [t for t in (glob.glob(os.path.join(d, "app.html")) + glob.glob("index.html")) if os.path.isfile(t)]
for t in sorted(set(targets)):
    s = open(t, encoding="utf-8").read()
    if "PAS-MNYORORO-LINK" in s:
        continue
    rel = os.path.relpath(page, os.path.dirname(t) or ".").replace(os.sep, "/")
    link = ('<!-- PAS-MNYORORO-LINK --><a href="%s" style="position:fixed;right:12px;bottom:12px;z-index:9998;'
            'background:#0b5d3b;color:#fff;padding:10px 14px;border-radius:999px;font:600 13px system-ui,sans-serif;'
            'text-decoration:none;box-shadow:0 2px 8px rgba(0,0,0,.3)">Mnyororo wa Fedha</a>') % rel
    new, k = re.subn(r"</body>", link + "</body>", s, count=1, flags=re.I)
    if k:
        open(t, "w", encoding="utf-8").write(new)
        print("== Kiungo kimeongezwa:", t, "->", rel)
PY

# README
if [ -f README.md ] && ! grep -q "MNYORORO-README" README.md; then
cat >> README.md <<'EOF'

<!-- MNYORORO-README -->
## Mnyororo wa Fedha (demo)
Ukurasa unaofuatilia njia ya fedha kuanzia bajeti hadi mrejesho wa wananchi, na kutoa tahadhari pale malipo yanapozidi kazi iliyothibitishwa. Maelezo: `docs/MNYORORO_WA_FEDHA.md`.
EOF
fi

echo "== Hakiki: git status; kisha ongeza faili kwa jina (git add <faili>) na commit mwenyewe."
git commit -q -m "Ukurasa wa Mnyororo wa Fedha: tahadhari, uingizaji wa CSV, uamuzi wa mkaguzi" && echo "== Commit imefanyika." || echo "== Hakuna cha ku-commit."
echo
echo "Fungua: http://127.0.0.1:8000/${PAGE#./}"
echo "Ukiridhika: git push"
