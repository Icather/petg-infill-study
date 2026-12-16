const options=(id,obj)=>fill(id,Object.entries(obj).map(([k,v])=>'<option value="'+k+'">'+v+'</option>').join(""));
const tr=(a,cls="")=>'<tr class="'+cls+'">'+a.map(x=>"<td>"+x+"</td>").join("")+"</tr>";
const measuredPP=x=>Math.abs(x)<0.001&&x!==0?(x>0?"<0.001":"−<0.001"):x.toFixed(3);
const iCells=new Map(data.rows.map(r=>[r[1]+"_"+r[2]+"_"+r[0],r]));
function interval(){
  const d=+val("idensity"),w=+val("iw"),rule=+val("irule"),need=by("iroof").checked;
  if(!Number.isInteger(d)||d<1||d>99){
    set("iSummary","请输入 1 至 99 之间的整数。"); by("iTable").tBodies[0].innerHTML="";return
  }
  const k=w+"_"+d, row=i=>iCells.get(k+"_"+i);
  const chosen=r=>r[rule]&&(!need||r[5]);
  const tests=ext.boxes[k].slice().sort((a,b)=>Number(chosen(b))-Number(chosen(a))||b[rule]-a[rule]||row(a[0])[3]-row(b[0])[3]);
  const hits=tests.filter(chosen).map(r=>data.names[r[0]]);
  const forms=Object.keys(ext.boxes).filter(k=>+k.split("_")[0]===w&&ext.boxes[k].some(chosen));
  set("iSummary",hits.length? w+" 圈、"+d+"% 时满足条件的图案有 "+hits.length+" 种，按 12 mm 梁估时依次为"+hits.join("、")+"。":
     w+" 圈、"+d+"% 没有同时满足这些条件的图案。"+(forms.length?"该墙数下最接近的有解密度为 "+forms.map(s=>+s.split("_")[1]).sort((a,b)=>Math.abs(d-a)-Math.abs(d-b))[0]+"%。":"该墙数下 99 个密度均无解。"));
  const endpoint=i=>[data.names[i],duration(row(i)[3]),duration(row(i)[5])];
  by("iTable").tBodies[0].innerHTML=[Q,P].map(i=>tr([...endpoint(i),"—","—","—","—","端点"],"endPoint")).join("")+
    tests.map(r=>tr([...endpoint(r[0]),r[1],measuredPP(r[2]),measuredPP(r[3]),r[4]+" / 36",chosen(r)?"满足":r[rule]?"封顶未过":"未满足"],chosen(r)?"pass":"")).join("");
}
options("iw",Object.fromEntries(Array.from({length:8},(_,i)=>[i+1,i+1+" 圈"])));
choose("iw",6);
for(const k of ["iw","irule","iroof","idensity"])by(k).addEventListener("input",interval);
by("iReset").onclick=()=>{choose("iw",6);choose("irule",6);choose("idensity",25);by("iroof").checked=true;interval()};
interval();

options("ig",ext.labels);options("iv",ext.views);
options("itest",{p99:"正主应力 Q99",p999:"正主应力 Q99.9",ptail:"主拉最高 1 mm³",z99:"层向 Q99",z999:"层向 Q99.9",ztail:"层向最高 1 mm³",vm:"等效应力",across:"横向惩罚"});
const straight=data.patterns.indexOf("zig-zag");
function specimen(){
  const k=val("ig")+"_"+val("ih")+"_"+val("iv")+"_";
  const modes=Object.fromEntries(Object.entries(ext.tests).filter(([key])=>Object.hasOwn(ext.specimen,k+key)));
  const old=val("im");options("im",modes); if(Object.hasOwn(modes,old))choose("im",old);
  const group=ext.specimen[k+val("im")],col=5+ext.checks.indexOf(val("itest"));
  const reference=i=>group.find(r=>r[0]===i&&r[1]===6&&r[2]===100);
  const y=reference(P)[col],c=reference(C),z=reference(straight);
  const rows=group.filter(r=>val("igroup")==="control"?r[1]===6&&r[2]===100&&[C,P,straight].includes(r[0]):val("igroup")==="all"||r[col]+1e-12>=y)
    .sort((a,b)=>a[3]-b[3]||a[4]-b[4]||a[0]-b[0]);
  const d=c[col]/z[col]-1;
  set("sSummary",ext.labels[val("ig")]+" · "+val("ih")+" mm · "+optName("im")+"。6 圈满填时，同心的本项指标"+(d===0?"与直线相同":("比直线"+(d>0?"高 ":"低 ")+pct(Math.abs(d),2)))+
    "，估时"+(c[3]===z[3]?"相同":(c[3]>z[3]?"多 ":"少 ")+Math.abs(c[3]-z[3])+" 秒")+"。当前显示 "+rows.length+" 组。");
  by("sTable").tBodies[0].innerHTML=rows.map(r=>tr([data.names[r[0]],r[1],r[2]+"%",duration(r[3]),fmt(r[4],2),pct(r[col],2),pct(r[col]/y,2)],r===c?"pass":r===reference(P)?"endPoint":"")).join("");
  for(const h of [6,12])by("shape"+h).hidden=h!==+val("ih")
}
for(const k of ["ig","ih","im","iv","itest","igroup"])by(k).addEventListener("change",specimen);
specimen();
